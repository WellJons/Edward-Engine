"""Windows user-bound Notion token storage; no plaintext file or Git secret."""
import getpass
import os
from pathlib import Path
import subprocess
import tempfile

def _dpapi(value,*,decrypt=False):
    # Windows PowerShell SecureString uses current-user DPAPI by default.
    # Secret enters through stdin, never argv; errors cannot echo its value.
    if os.name!="nt":raise OSError("Windows credential storage unavailable")
    script=("$ErrorActionPreference='Stop'; $s=[Console]::In.ReadToEnd(); "+
        ("$v=ConvertTo-SecureString $s; [Console]::Write([Net.NetworkCredential]::new('', $v).Password)"
         if decrypt else
         "$v=ConvertTo-SecureString $s -AsPlainText -Force; [Console]::Write((ConvertFrom-SecureString $v))"))
    result=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",script],
        input=value,encoding="utf-8",capture_output=True,timeout=20,check=False)
    if result.returncode or not result.stdout.strip():
        raise OSError("Windows credential encryption/decryption failed")
    return result.stdout.strip()

def notion_token(data,*,reset=False):
    """Environment override first, else Windows user-bound persistent secret."""
    supplied=os.environ.get("EDWARD_NOTION_TOKEN","").strip()
    if supplied and not reset:return supplied
    path=Path(data).resolve()/"notion-token.dpapi"
    if os.name=="nt" and path.is_file() and not reset:
        try:return _dpapi(path.read_text(encoding="ascii"),decrypt=True)
        except (OSError,ValueError,subprocess.SubprocessError):
            print("Saved Notion token cannot be unlocked; enter it again.",flush=True)
    token=getpass.getpass("Notion integration token (local, saved for future launches on Windows): ").strip()
    if not token:raise ValueError("Notion token required for automatic live recall")
    if os.name=="nt":
        try:
            encrypted=_dpapi(token)
            path.parent.mkdir(parents=True,exist_ok=True)
            fd,tmp=tempfile.mkstemp(prefix=".notion-token-",dir=path.parent)
            try:
                with os.fdopen(fd,"w",encoding="ascii") as stream:
                    stream.write(encrypted);stream.flush();os.fsync(stream.fileno())
                os.replace(tmp,path)
            finally:
                Path(tmp).unlink(missing_ok=True)
            print("Notion token saved using Windows user-bound encryption.",flush=True)
        except (OSError,ValueError,subprocess.SubprocessError):
            print("Could not save encrypted token; using it for this launch only.",flush=True)
    return token
