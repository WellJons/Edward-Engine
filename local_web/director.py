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
    sub.add_parser("world-status")
    w=sub.add_parser("world-install");w.add_argument("--file",required=True,type=Path);w.add_argument("--expected",required=True,help="Current public reference digest, or none for first import")
    b=sub.add_parser("backup"); b.add_argument("--out",type=Path,required=True)
    r=sub.add_parser("reply")
    r.add_argument("--request",required=True); r.add_argument("--file",type=Path,required=True)
    a=p.parse_args()
    if a.data.resolve().is_relative_to(Path(__file__).resolve().parents[1]): p.error("Data must be outside repository")
    s=Store(a.data/"chat.sqlite3")
    if a.command=="pending": print(json.dumps(s.page("chronicles")["active"],ensure_ascii=False))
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
