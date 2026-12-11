"""Independent actual Adventure resume after native NPC-only archive episodes."""
import argparse
import contextlib
import io
import json
from pathlib import Path
from integrations.adventure_talemate_checkpoint import validate_session,native_journal,match_journal_extension
from integrations.adventure_turn_review import validate_candidate,approve
from integrations.adventure_talemate_scene import source_entries
from scripts.native_turn import propose
from core.turns import digest

def verify(pair):
    old=validate_session(pair)
    original=json.dumps(pair,sort_keys=True,allow_nan=False)
    assert len(old["turns"])==4
    assert sum(t["packet"]["action"] is not None for t in old["turns"])==2
    assert old["turns"][-1]["packet"]["boundary"]=="player_decision"
    action="Inspect the ferry gate."
    candidate=propose(action,base=pair)
    p=validate_candidate(candidate,pair)
    assert p["revision"]==5
    w,log=native_journal(p["world"])
    _,previous=native_journal(old["world"])
    added=match_journal_extension(previous,log)
    assert [e["text"] for e in added if e["kind"]=="player_action"]==[action]
    assert w["minute"]>old["world"]["packet"]["minute"]
    approval=approve(candidate,base=pair,reviewed_hashes={e["entry"]["id"]:e["hash"] for e in p["entries"]},
        world_hash=p["world"]["sha256"],evidence="Fixture-only native next player turn.",scope="synthetic")
    t=approval["packet"]["turn"]
    assert t["packet"]["revision"]==5 and t["packet"]["action"]["text"]==action
    assert json.dumps(pair,sort_keys=True,allow_nan=False)==original
    return {"scope":"synthetic","story_revision":5,"human_actions":3,"canonical":False,
            "candidate":candidate,"approval":approval}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    pair=json.loads(a.input.read_text(encoding="utf-8"))
    with contextlib.redirect_stdout(io.StringIO()):
        result=verify(pair)
    from local_web.review_console import write_private
    write_private(a.out,result)
    print(json.dumps({k:result[k] for k in ("scope","story_revision","human_actions","canonical")}))
if __name__=="__main__":main()
