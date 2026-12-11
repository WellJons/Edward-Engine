"""Local operator interface for draft replies; never modifies canon."""
import argparse
import json
from pathlib import Path
from local_web.store import Store
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,default=Path.home()/".edward-local")
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("pending")
    sub.add_parser("native-enable")
    sub.add_parser("native-status")
    n=sub.add_parser("native-base");n.add_argument("--out",required=True,type=Path)
    n=sub.add_parser("native-publish");n.add_argument("--request",required=True);n.add_argument("--file",required=True,type=Path)
    n=sub.add_parser("native-astra-draft");n.add_argument("--request",required=True)
    for key in ("candidate","approval","bridge","out"):n.add_argument("--"+key,required=True,type=Path)
    sub.add_parser("world-status")
    w=sub.add_parser("world-install");w.add_argument("--file",required=True,type=Path);w.add_argument("--expected",required=True,help="Current public reference digest, or none for first import")
    b=sub.add_parser("backup"); b.add_argument("--out",type=Path,required=True)
    r=sub.add_parser("reply")
    r.add_argument("--request",required=True); r.add_argument("--file",type=Path,required=True)
    a=p.parse_args()
    if a.data.resolve().is_relative_to(Path(__file__).resolve().parents[1]): p.error("Data must be outside repository")
    s=Store(a.data/"chat.sqlite3")
    if a.command=="pending": print(json.dumps(s.page("chronicles")["active"],ensure_ascii=False))
    elif a.command=="native-enable":
        s.enable_native();print(json.dumps(s.native_status()))
    elif a.command=="native-status":print(json.dumps(s.native_status()))
    elif a.command=="native-base":
        if a.out.resolve().is_relative_to(Path(__file__).resolve().parents[1]):p.error("Use private output outside repository")
        base=s.native_base()
        if base is None:print("No approved native base yet.")
        else:
            import os
            raw=json.dumps(base,ensure_ascii=False,allow_nan=False).encode("utf-8")
            a.out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"wb") as f:f.write(raw)
            print("Private native base exported.")
    elif a.command=="native-astra-draft":
        root=Path(__file__).resolve().parents[1]
        if any(v.resolve().is_relative_to(root) for v in (a.candidate,a.approval,a.bridge,a.out)) or a.out.exists():
            p.error("Use private files/bridge and a new output outside the checkout")
        base=s.native_base()
        pending=s.page("chronicles")["active"]
        if not pending or pending["request_id"]!=a.request or pending["status"]!="queued":p.error("Exact pending native request required")
        candidate,approval=[json.loads(v.read_text(encoding="utf-8-sig")) for v in (a.candidate,a.approval)]
        if candidate["packet"]["action"]!=pending["user_text"]:p.error("Candidate action differs from queued request")
        from local_web.astra_narrator import draft
        from providers.astra.client import ProviderPending
        try:result=draft(candidate,approval,base=base,bridge=a.bridge)
        except ProviderPending:
            print("Astra request pending; repeat the same command to check, not resubmit.")
            return
        import os
        a.out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(result,f,ensure_ascii=False,allow_nan=False)
        print("Private narrative draft saved. Independent review required before publication.")
    elif a.command=="native-publish":
        if a.file.resolve().is_relative_to(Path(__file__).resolve().parents[1]):p.error("Use private reviewed bundle outside repository")
        if a.file.stat().st_size>64*1024*1024:p.error("Bundle too large")
        print(json.dumps(s.native_publish(a.request,json.loads(a.file.read_text(encoding="utf-8-sig")))))
    elif a.command=="world-status":
        world=s.world_reference()
        print(json.dumps({"digest":world["digest"],"revision":world["reference"]["revision"]} if world else None))
    elif a.command=="world-install":
        if a.file.resolve().is_relative_to(Path(__file__).resolve().parents[1]):p.error("Use a reviewed private file outside repository")
        world=s.install_world_reference(json.loads(a.file.read_text(encoding="utf-8-sig")),expected=None if a.expected=="none" else a.expected)
        print(json.dumps({"digest":world["digest"],"revision":world["reference"]["revision"],"canonical":False}))
    elif a.command=="backup":
        if a.out.resolve().is_relative_to(Path(__file__).resolve().parents[1]): p.error("Backup must be outside repository")
        print(s.backup(a.out))
    else:
        s.director_reply(a.request,a.file.read_text(encoding="utf-8-sig"))
        print("Draft recorded; no canonical write.")
if __name__=="__main__": main()
