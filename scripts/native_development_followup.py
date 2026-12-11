"""Native personal development carried into an actual next world candidate."""
import argparse
import contextlib
import io
import json
from pathlib import Path
from integrations.adventure_personal_followup import followup
from integrations.adventure_turn_review import approve,validate_candidate
from integrations.adventure_narrative_context import export_context
from core.turns import digest

def verify(pair,data):
    kw=dict(uid="fixture-commitment",source_id=data["source_id"],
        reviewer="Fixture independent review of an earned personal commitment.",
        attest=True,scope="synthetic")
    old=json.dumps(pair,sort_keys=True)
    try:followup(pair,data["package"],data["proposal"],**(kw|{"attest":False}))
    except ValueError:pass
    else:raise AssertionError("Implicit development approval")
    result=followup(pair,data["package"],data["proposal"],**kw)
    p=result["packet"];candidate=p["candidate"]
    checked=validate_candidate(candidate,pair)
    assert checked["action"] is None and checked["revision"]==4
    assert checked["entries"]
    approval=approve(candidate,base=pair,reviewed_hashes={e["entry"]["id"]:e["hash"] for e in checked["entries"]},
        world_hash=checked["world"]["sha256"],evidence="Fixture-only separate world review.",
        scope="synthetic",boundary="player_decision")
    context=export_context(candidate,approval,base=pair)
    assert "psychology_review" not in json.dumps(context)
    assert "Fixture independent review of an earned personal commitment." not in json.dumps(context)
    assert json.dumps(pair,sort_keys=True)==old
    # The same original personal proposal must work through the ordinary
    # worker preparation contract, not just the detached rehearsal.
    from integrations.adventure_preparation import stage,verify_native_memory
    from scripts.native_turn import propose_world
    brief=data["package"]["packet"]["brief"]
    decision={k:kw[k] for k in ("uid","source_id","reviewer","attest")}
    preparation=stage(pair,kind="psychology",brief=brief,proposal=data["proposal"],decision=decision)
    next_candidate=propose_world(base=pair,preparation=preparation)
    checked=validate_candidate(next_candidate,pair)
    assert checked["preparation"]==preparation and checked["action"] is None
    verify_native_memory(pair,preparation,checked["world"])
    assert json.dumps(pair,sort_keys=True)==old
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair",required=True,type=Path);parser.add_argument("--input",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    pair=json.loads(args.pair.read_text(encoding="utf-8"));data=json.loads(args.input.read_text(encoding="utf-8"))
    with contextlib.redirect_stdout(io.StringIO()):
        result=verify(pair,data)
    from local_web.review_console import write_private
    write_private(args.out,result)
    print("Native development retained in next reviewed world candidate; no publication.")
if __name__=="__main__":main()
