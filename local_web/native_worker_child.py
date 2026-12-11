"""Single disposable native Adventure proposal process, no canonical writes."""
import argparse
import json
from pathlib import Path
from scripts.native_turn import propose,write_new

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",required=True,type=Path);p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    request=json.loads(a.input.read_text(encoding="utf-8"))
    if set(request)!={"action","base","model","embedding_model"}:raise ValueError("Invalid local proposal input")
    result=propose(request["action"],base=request["base"],model_name=request["model"],embedding_model=request["embedding_model"])
    write_new(a.out,result)

if __name__=="__main__":main()
