"""Install the original engines in separate environments; no story/DB access."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / "external-engines.lock.json").read_text(encoding="utf-8"))["engines"]


def run(*args, cwd=ROOT, capture=False):
    return subprocess.run(
        [str(x) for x in args], cwd=cwd, check=True, text=True,
        stdout=subprocess.PIPE if capture else None,
    ).stdout


def check():
    for name, cfg in LOCK.items():
        path = ROOT / cfg["path"]
        if not (path / ".git").exists():
            raise SystemExit(f"{name}: submodule not initialized")
        head = run("git", "rev-parse", "HEAD", cwd=path, capture=True).strip()
        tracked = run("git", "ls-tree", "HEAD", cfg["path"], capture=True).split()
        if len(tracked) < 3 or tracked[:3] != ["160000", "commit", cfg["commit"]]:
            raise SystemExit(f"{name}: manifest does not match Git submodule")
        if head != cfg["commit"]:
            raise SystemExit(f"{name}: unexpected commit {head}")
        if run("git", "status", "--porcelain", "--untracked-files=no", cwd=path, capture=True).strip():
            raise SystemExit(f"{name}: tracked upstream files modified")
        print(f"{name} {cfg['version']}: {head} verified")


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
    run(py, "-m", "pip", "install", "-e", str(ROOT / "vendor/concordia") + "[ollama]")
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["fetch", "check", "install-concordia",
                                            "install-talemate", "launch-talemate"])
    command = parser.parse_args().command
    {"fetch": fetch, "check": check, "install-concordia": install_concordia,
     "install-talemate": install_talemate, "launch-talemate": launch_talemate}[command]()


if __name__ == "__main__":
    main()
