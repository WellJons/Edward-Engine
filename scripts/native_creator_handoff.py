"""Independent native roster stage/restore qualification, no live publication."""
import argparse
import contextlib
import io
import json
from pathlib import Path
from integrations.adventure_talemate_creator import stage
from integrations.adventure_checkpoint import restore
from scripts.native_session_rehearsal import factory,close
from examples.adventure import roster_manager,world_ledger

def verify(pair,data):
    brief,proposal=data["brief"],data["proposal"]
    before=json.dumps(pair,sort_keys=True)
    kw={"attest":True,"reviewer":"Fixture independently reviewed all creation aspects.","scope":"synthetic"}
    try:stage(pair,brief,proposal,**(kw|{"attest":False}))
    except ValueError:pass
    else:raise AssertionError("Creation without independent review accepted")
    result=stage(pair,brief,proposal,**kw)
    p=result["packet"];name=p["receipt"]["name"]
    assert json.dumps(pair,sort_keys=True)==before
    assert not p["publication_allowed"]
    session=restore(p["world"],factory=lambda:factory([]),scope="synthetic")
    try:
        sim=session[0];npc=sim.ledger.get_npc(name)
        assert npc.tier==world_ledger.NpcTier.COLD and sim.roster.get_live_entity(name) is None
        assert npc.goal=="Save enough to reopen a family workshop."
        assert npc.secret=="Hides a private debt." and len(npc.sub_minds)>=3
        live=sim.roster.rehydrate_from_cold(name,target_tier=world_ledger.NpcTier.HOT)
        own=str(roster_manager.extract_entity_memories(live))
        assert "Hides a private debt." in own and "Learned rope repair from a relative." in own
        assert "A knot is cheaper than a funeral." in own
        assert "REMOTE_PRIVATE_SESSION_478" not in own
        assert "Hides a private debt." not in str(roster_manager.extract_entity_memories(sim.player_entity))
        assert "Hides a private debt." not in str(roster_manager.extract_entity_memories(sim.roster.get_live_entity("Tarin")))
        assert name not in p["world"]["packet"]["physical"]["profiles"]
    finally:close(session)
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
    print("Private reviewed native roster candidate restored; no publication.")
if __name__=="__main__":main()
