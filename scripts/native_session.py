"""One-command native session diagnostic (synthetic only, no real model/DB).

Runs the existing Adventure rehearsal, upstream Talemate test harness and
independent Adventure restore in their own Python environments. This is a
qualification command, not the live Chronicle player interface.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

from integrations.adventure_talemate_checkpoint import validate_session
from scripts.external_engines import ROOT,check_adventure,concordia_python

ALLOWED_ENV={"PATH","SYSTEMROOT","WINDIR","COMSPEC","TEMP","TMP","TMPDIR",
             "HOME","USERPROFILE","APPDATA","LOCALAPPDATA","LANG","LC_ALL"}


def worker_env(pythonpath,extra=None):
    env={k:v for k,v in os.environ.items() if k.upper() in ALLOWED_ENV}
    env.update(PYTHONUTF8="1",PYTHONHASHSEED="0",PYTHONPATH=str(pythonpath))
    # Keep a deliberately configured loopback Ollama endpoint consistent
    # between diagnostics and child workers. Never inherit remote URLs,
    # credentials or unrelated environment variables.
    if "OLLAMA_HOST" in os.environ:
        from integrations.concordia_local import local_endpoint
        env["OLLAMA_HOST"]=local_endpoint()
    if extra:
        env.update(extra)
    return env


def talemate_python():
    return ROOT/"vendor"/"talemate"/".venv"/(
        "Scripts/python.exe" if os.name=="nt" else "bin/python")


@contextmanager
def temporary_fixture(source,dest):
    """No overwriting existing files, including untracked user changes."""
    contents=source.read_bytes()
    created=False
    if dest.exists() or dest.is_symlink():
        if dest.is_symlink() or not dest.is_file() or dest.read_bytes()!=contents:
            raise RuntimeError(f"Existing diagnostic fixture differs: {dest.name}")
    else:
        with dest.open("xb") as f:
            f.write(contents)
        created=True
    try:
        yield dest
    finally:
        if created and dest.is_file() and not dest.is_symlink() and dest.read_bytes()==contents:
            dest.unlink()


def verify_junit(path):
    root=ET.parse(path).getroot()
    cases=list(root.iter("testcase"))
    expected={"test_two_native_turns_and_cumulative_restore",
        "test_native_narration_for_each_approved_turn[0]",
        "test_native_narration_for_each_approved_turn[1]",
        "test_native_narrator_retains_preceding_same_scene_without_future_leak"}
    if (len(cases)!=len(expected) or {c.get("name") for c in cases}!=expected or any(
        case.find(kind) is not None
        for case in cases for kind in ("failure","error","skipped"))):
        raise ValueError("Expected four named passing native Talemate session tests")


def run_stage(label,python,args,*,cwd,env,timeout):
    print(label,flush=True)
    start=time.monotonic()
    try:
        subprocess.run([str(python),*map(str,args)],cwd=cwd,env=env,
                       check=True,timeout=timeout)
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"{label} failed; no approved session output") from exc
    return round(time.monotonic()-start,3)


def rehearse(*,concordia,talemate,timeout=300,rollover=False):
    if type(timeout) is not int or not 1<=timeout<=1800:
        raise ValueError("Invalid per-stage diagnostic timeout")
    concordia=Path(concordia).absolute()
    talemate=Path(talemate).absolute()
    if not concordia.is_file() or not talemate.is_file():
        raise FileNotFoundError("Install both isolated engine environments first")
    check_adventure()
    runtime=ROOT/"external-runtime"/"native-session"
    runtime.mkdir(parents=True,exist_ok=True)
    vendor=ROOT/"vendor"/"talemate"
    cenv=worker_env(os.pathsep.join(map(str,(ROOT,ROOT/"vendor"/"concordia"))))
    with tempfile.TemporaryDirectory(prefix="staging-",dir=runtime) as directory:
        stage=Path(directory)
        turns=stage/"turns.json"
        paired=stage/"paired.json"
        junit=stage/"talemate.xml"
        receipt=stage/"receipt.json"
        durations={}
        durations["world"]=run_stage("1/3 Native Adventure rehearsal",concordia,
            ["-m","scripts.native_session_rehearsal","--out",turns]+(["--rollover"] if rollover else []),
            cwd=ROOT,env=cenv,timeout=timeout)
        tenv=worker_env(ROOT,{"EDWARD_NATIVE_SESSION":str(turns),
            "EDWARD_SESSION_OUTPUT":str(paired)})
        with ExitStack() as stack:
            for filename in ("native_talemate_scene.py","native_talemate_session.py"):
                stack.enter_context(temporary_fixture(ROOT/"tests"/filename,
                    vendor/"tests"/"prompts"/("test_edward_"+filename.replace("native_talemate_","native_",1))))
            durations["narration"]=run_stage("2/3 Native Talemate history and narration",talemate,
                ["-m","pytest","-n0","-q","--junitxml",junit,
                 "tests/prompts/test_edward_native_session.py"],
                cwd=vendor,env=tenv,timeout=timeout)
        verify_junit(junit)
        pair=json.loads(paired.read_text(encoding="utf-8"))
        data=validate_session(pair)
        durations["resume"]=run_stage("3/3 Resume in fresh Concordia",concordia,
            ["-m","scripts.native_session_restore","--input",paired,"--receipt",receipt],
            cwd=ROOT,env=cenv,timeout=timeout)
        resumed=json.loads(receipt.read_text(encoding="utf-8"))
        last=data["turns"][-1]["packet"]
        if (resumed.get("paired_sha256")!=pair["sha256"]
            or resumed.get("previous_revision")!=last["revision"]
            or resumed.get("revision")!=last["revision"]+1
            or type(resumed.get("minute")) is not int or resumed["minute"]<=last["minute"]):
            raise ValueError("Independent restore receipt does not match approved session")
        # Save only after all three processes and integrity checks succeeded.
        # The third turn is a qualification, not an archived Talemate turn.
        report={"scope":"synthetic","status":"passed","model":"fixture",
                "paired_revision":last["revision"],"resumed_revision":resumed["revision"],
                "paired_minute":last["minute"],"resumed_minute":resumed["minute"],
                "talemate_tests":4,"journal_rollover":rollover,"seconds":durations,"paired_sha256":pair["sha256"]}
        output=Path(tempfile.mkdtemp(prefix="run-",dir=runtime))
        try:
            (output/"paired.json").write_text(json.dumps(pair,ensure_ascii=False,allow_nan=False),encoding="utf-8")
            (output/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
        except Exception:
            for file in ("paired.json","report.json"):
                (output/file).unlink(missing_ok=True)
            output.rmdir()
            raise
        return output,report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--concordia-python",type=Path,default=concordia_python())
    parser.add_argument("--talemate-python",type=Path,default=talemate_python())
    parser.add_argument("--timeout",type=int,default=300)
    parser.add_argument("--rollover",action="store_true")
    args=parser.parse_args()
    output,report=rehearse(concordia=args.concordia_python,talemate=args.talemate_python,
                           timeout=args.timeout,rollover=args.rollover)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    print("Private diagnostic save:",output)


if __name__=="__main__":
    main()
