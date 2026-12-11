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
    b=sub.add_parser("backup"); b.add_argument("--out",type=Path,required=True)
    r=sub.add_parser("reply")
    r.add_argument("--request",required=True); r.add_argument("--file",type=Path,required=True)
    a=p.parse_args()
    if a.data.resolve().is_relative_to(Path(__file__).resolve().parents[1]): p.error("Data must be outside repository")
    s=Store(a.data/"chat.sqlite3")
    if a.command=="pending": print(json.dumps(s.page("chronicles")["active"],ensure_ascii=False))
    elif a.command=="backup":
        if a.out.resolve().is_relative_to(Path(__file__).resolve().parents[1]): p.error("Backup must be outside repository")
        print(s.backup(a.out))
    else:
        s.director_reply(a.request,a.file.read_text(encoding="utf-8-sig"))
        print("Draft recorded; no canonical write.")
if __name__=="__main__": main()
