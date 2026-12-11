"""Install the original engines in separate environments; no story/DB access."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / "external-engines.lock.json").read_text(encoding="utf-8"))["engines"]
ADVENTURE_PATCHES = tuple(ROOT / "patches" / (name + ".patch") for name in (
    "concordia-directed-observations", "concordia-guarded-turns",
    "concordia-location-observations", "concordia-scheduled-journeys",
    "concordia-terminal-npc", "concordia-offscreen-storylets",
    "concordia-reviewed-resume",
))


def run(*args, cwd=ROOT, capture=False):
    return subprocess.run(
        [str(x) for x in args], cwd=cwd, check=True, text=True,
        stdout=subprocess.PIPE if capture else None,
    ).stdout


def _git(path, *args, env=None, capture=False, check=True):
    return subprocess.run(["git", *map(str,args)], cwd=path, env=env,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None, check=check, text=True)


def _apply_patch(path, patch, *flags, env=None):
    """Read unified diff as bytes; Windows checkout may have converted LF to CRLF."""
    payload = Path(patch).read_bytes().replace(b"\r\n", b"\n")
    return subprocess.run(["git", "apply", *flags, "--unidiff-zero", "-"], cwd=path,
                          env=env, input=payload, check=True)


def _identity(name, cfg):
    path = ROOT / cfg["path"]
    if not (path / ".git").exists():
        raise SystemExit(f"{name}: submodule not initialized")
    head = run("git", "rev-parse", "HEAD", cwd=path, capture=True).strip()
    tracked = run("git", "ls-tree", "HEAD", cfg["path"], capture=True).split()
    if len(tracked) < 3 or tracked[:3] != ["160000", "commit", cfg["commit"]]:
        raise SystemExit(f"{name}: manifest does not match Git submodule")
    if head != cfg["commit"]:
        raise SystemExit(f"{name}: unexpected commit {head}")
    if _git(path, "diff", "--cached", "--quiet", "HEAD", check=False).returncode:
        raise SystemExit(f"{name}: staged changes are not allowed")
    return path


def _pristine(path):
    return _git(path, "diff", "--quiet", "HEAD", check=False).returncode == 0


def _profile_matches(path, patches=ADVENTURE_PATCHES):
    """Build the exact expected tracked tree in a disposable Git index.

    No checkout, reset or mutation of the real index/worktree. Reject even
    a single extra tracked edit. Git normalizes checkout line endings.
    """
    with tempfile.TemporaryDirectory(prefix="edward-profile-") as directory:
        env = os.environ.copy()
        env["GIT_INDEX_FILE"] = str(Path(directory) / "index")
        _git(path, "read-tree", "HEAD", env=env)
        for patch in patches:
            _apply_patch(path, patch, "--cached", env=env)
        return _git(path, "diff", "--quiet", env=env, check=False).returncode == 0


def _prepare(path, patches=ADVENTURE_PATCHES):
    if _profile_matches(path, patches):
        return False
    pending = patches
    if not _pristine(path):
        # Upgrade only the exact previously qualified profile; never accept
        # arbitrary local edits as part of the migration.
        if patches == ADVENTURE_PATCHES and _profile_matches(path,patches[:-1]):
            pending = patches[-1:]
        else:
            raise SystemExit("Concordia has unexpected edits; refusing to overwrite them")
    applied = []
    try:
        for patch in pending:
            _apply_patch(path, patch, "--check")
            _apply_patch(path, patch)
            applied.append(patch)
        if not _profile_matches(path, patches):
            raise RuntimeError("Prepared profile does not match expected tree")
    except BaseException:
        # Reverse only patches applied by this invocation; never reset
        # or discard arbitrary user files. Abort if reversal is unsafe.
        for patch in reversed(applied):
            _apply_patch(path, patch, "--check", "--reverse")
            _apply_patch(path, patch, "--reverse")
        raise
    return True


def check(*, require_adventure=False):
    for name, cfg in LOCK.items():
        path = _identity(name, cfg)
        pristine = _pristine(path)
        if name == "concordia" and (require_adventure or not pristine):
            if not _profile_matches(path):
                raise SystemExit("Concordia: tracked files differ from verified Adventure profile")
            profile = "Adventure profile"
        elif not pristine:
            raise SystemExit(f"{name}: tracked upstream files modified")
        else:
            profile = "pristine"
        print(f"{name} {cfg['version']}: {cfg['commit']} verified ({profile})")


def prepare_adventure():
    path = _identity("concordia", LOCK["concordia"])
    if not _pristine(_identity("talemate", LOCK["talemate"])):
        raise SystemExit("Talemate has unexpected tracked edits")
    changed = _prepare(path)
    check(require_adventure=True)
    print("Adventure profile applied" if changed else "Adventure profile already exact")


def check_adventure():
    check(require_adventure=True)

def fetch():
    run("git", "submodule", "update", "--init", "--recursive")
    check()


def concordia_python():
    return ROOT / ".venv-concordia" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def install_concordia():
    check()
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Run installation using Python 3.12")
    py = concordia_python()
    if not py.exists():
        run(sys.executable, "-m", "venv", ROOT / ".venv-concordia")
    run(py, "-m", "pip", "install", "-e", str(ROOT / "vendor/concordia") + "[ollama]", "PyYAML")
    run(py, "-m", "pip", "check")
    run(py, "-c", "from concordia.prefabs.entity.basic import Entity; print('Concordia imported')")


def uv_path():
    uv = shutil.which("uv")
    if not uv:
        raise SystemExit("Install uv using https://docs.astral.sh/uv/getting-started/installation/")
    return uv


def install_talemate():
    check()
    path = ROOT / "vendor/talemate"
    if not (path / "uv.lock").is_file():
        raise SystemExit("Pinned Talemate lockfile missing")
    run(uv_path(), "sync", "--locked", "--python", "3.12", cwd=path)
    run(uv_path(), "run", "--locked", "--no-sync", "python", "-c",
        "import talemate; print(talemate.__version__)", cwd=path)


def launch_talemate():
    check()
    # Backend only, bound to localhost. Follow upstream install/start docs for UI.
    path = ROOT / "vendor/talemate"
    run(uv_path(), "run", "--locked", "--no-sync", "python",
        "src/talemate/server/run.py", "runserver", "--host", "127.0.0.1",
        "--port", "8765", cwd=path)


def talemate_python():
    return ROOT / "vendor/talemate/.venv" / (
        "Scripts/python.exe" if os.name == "nt" else "bin/python")


def _local_requirements():
    # Fail before touching the checkout or installing packages.
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Local setup requires Python 3.12")
    if not shutil.which("git"):
        raise SystemExit("Git is required; a ZIP checkout is insufficient")
    if not (ROOT / ".git").exists():
        raise SystemExit("Use a Git clone of Edward Engine, not a ZIP release")
    uv_path()


def preflight_local(*, concordia=None, talemate=None):
    """Check exact original sources and BOTH existing Python environments.

    No installation, model calls, session changes or canonical access.
    The import checks are necessary, not a full native or model smoke test.
    """
    check_adventure()
    concordia = Path(concordia).absolute() if concordia is not None else concordia_python()
    talemate = Path(talemate).absolute() if talemate is not None else talemate_python()
    probes = (
        (concordia, "import sys; assert sys.version_info[:2] == (3, 12); import ollama; from examples.adventure.adventure_prefab import AdventureSimulation; print('Concordia Adventure + Ollama imported')"),
        (talemate, "import sys; assert sys.version_info[:2] == (3, 12); from talemate.tale_mate import Scene; print('Talemate Scene imported')"),
    )
    # Also supports the documented direct invocation: python scripts/external_engines.py.
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from scripts.native_session import worker_env
    for py, probe in probes:
        if not py.is_file():
            raise SystemExit(f"Missing environment: {py}; run setup-local")
        pythonpath = os.pathsep.join(map(str, (ROOT, ROOT / "vendor/concordia"))) if py == concordia else str(ROOT)
        subprocess.run([str(py), "-c", probe], cwd=ROOT, env=worker_env(pythonpath),
                       check=True, timeout=120)
    print("Original engine sources and isolated environments verified. No model or canon qualified.")


def setup_local():
    """Explicit installation only; reuse the pinned engine installers."""
    _local_requirements()
    fetch()
    prepare_adventure()
    install_concordia()
    install_talemate()
    preflight_local()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["fetch", "check", "install-concordia",
                                            "install-talemate", "launch-talemate",
                                            "prepare-adventure", "check-adventure", "setup-local", "preflight-local"])
    command = parser.parse_args().command
    {"fetch": fetch, "check": check, "install-concordia": install_concordia,
     "install-talemate": install_talemate, "launch-talemate": launch_talemate,
     "prepare-adventure": prepare_adventure, "check-adventure": check_adventure,
     "setup-local": setup_local, "preflight-local": preflight_local}[command]()


if __name__ == "__main__":
    main()
