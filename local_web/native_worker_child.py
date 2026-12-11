"""Single disposable native Adventure proposal process, no canonical writes."""
import argparse
import json
from pathlib import Path
from scripts.native_turn import propose,propose_world,write_new
from integrations.adventure_turn_review import WorldContinuationRequiresReview

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",required=True,type=Path);p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    request=json.loads(a.input.read_text(encoding="utf-8"))
    if set(request)-{"preparation"}!={"action","base","model","embedding_model"}:raise ValueError("Invalid local proposal input")
    if request["action"] is None:
        try:
            result=propose_world(base=request["base"],preparation=request.get("preparation"),model_name=request["model"],embedding_model=request["embedding_model"])
        except WorldContinuationRequiresReview as exc:
            # Never include private actor names, agenda details or prompts.
            write_new(a.out,{"proposal_blocked":exc.code});return
    else:result=propose(request["action"],base=request["base"],model_name=request["model"],embedding_model=request["embedding_model"],preparation=request.get("preparation"))
    if request.get("preparation") is not None:
        from integrations.adventure_preparation import verify_native_memory
        verify_native_memory(request["base"],request["preparation"],result["packet"]["world"])
    write_new(a.out,result)

if __name__=="__main__":main()
