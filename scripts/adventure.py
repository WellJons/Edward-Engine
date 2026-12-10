"""Launch the original Concordia Adventure engine, not the legacy simulator.

Only a checked-in, explicitly noncanonical fixture or shipped example may
be selected. No DB access. Server binds to localhost; mock runs are diagnostics.
"""
from pathlib import Path
import argparse
import os
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "vendor" / "concordia"
FIXTURE = ROOT / "fixtures" / "adventure" / "frontier_station.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["playtest", "server"])
    parser.add_argument("--bible", choices=["frontier", "glassharbor", "bermondsey"],
                        default="frontier")
    parser.add_argument("--steps", type=int, default=8)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--model", help="Preinstalled local Ollama model; omit for offline mock")
    args = parser.parse_args()
    if not 1 <= args.steps <= 32 or not 1024 <= args.port <= 65535:
        parser.error("Diagnostic budget or port out of range")
    if not (UPSTREAM / "examples" / "adventure" / "run.py").is_file():
        parser.error("Initialize the pinned submodule first")
    if args.model:
        from urllib.parse import urlparse
        endpoint = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
        if "://" not in endpoint:
            endpoint = "http://" + endpoint
        parsed = urlparse(endpoint)
        if parsed.scheme not in ("http", "https") or parsed.hostname not in (
            "localhost", "127.0.0.1", "::1"
        ) or parsed.username or parsed.password:
            parser.error("Only trusted local Ollama is enabled")
    output_root = ROOT / "external-runtime" / "adventure"
    output_root.mkdir(parents=True, exist_ok=True)
    output = tempfile.mkdtemp(prefix="run-", dir=output_root)
    cmd = [sys.executable, "-m", "examples.adventure.run",
           "--mode=" + args.mode, "--bible=" + (
               str(FIXTURE) if args.bible == "frontier" else args.bible),
           "--steps=" + str(args.steps), "--output_dir=" + output,
           "--host=127.0.0.1", "--port=" + str(args.port)]
    if args.model:
        cmd += ["--api_type=ollama", "--model_name=" + args.model]
    else:
        cmd += ["--use_mock"]
    if args.mode == "playtest":
        cmd += ["--bot=DetectiveInvestigator", "--norun_eval", "--require_full_steps"]
    # Never inherit database/Notion credentials from the parent director.
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
               "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "LANG", "LC_ALL",
               "OLLAMA_HOST"}
    env = {k:v for k,v in os.environ.items() if k.upper() in allowed}
    env["PYTHONUTF8"] = "1"
    env["PYTHONHASHSEED"] = "0"
    subprocess.run(cmd, cwd=UPSTREAM, env=env, check=True,
                   timeout=240 if args.mode == "playtest" else None)
    if args.mode == "playtest":
        import json
        with open(Path(output) / "world_ledger.json", encoding="utf-8") as f:
            saved = json.load(f)
        if not saved.get("story") or not saved.get("narrative_log"):
            raise RuntimeError("No native story or narrative events saved")
        print("Native Adventure saved diagnostic world:", output)


if __name__ == "__main__":
    main()
