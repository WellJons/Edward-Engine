"""Generate the actual reviewed native successor perspective fixture."""
import argparse
import contextlib
import sys
from core.turns import digest
from scripts.native_session_rehearsal import initial,snapshot,close
from integrations.adventure_turn_review import prepare_successor
from integrations.adventure_successor import prepare_handoff,review_perspective
from scripts.native_turn import write_new

def generate():
    from examples.adventure.roster_manager import add_memory_direct
    session=initial([])
    try:
        sim=session[0]
        w=sim.ledger
        physical=session[2].physical
        marker="TARIN_REVIEWED_RECOLLECTION_289: I promised to repair the ferry."
        add_memory_direct(sim.player_entity,"FORMER_PLAYER_SECRET_289")
        add_memory_direct(sim.roster.get_live_entity("Tarin"),marker)
        add_memory_direct(sim.roster.get_live_entity("Mera"),"OTHER_ACTOR_SECRET_289")
        physical.record_condition(id="integration-test-successor-illness",actor=w.player_name,
            kind="illness",origin="fixture: terminal illness",description="Fixture condition.",
            blocks=["walk"],prevents_movement=True,evidence="fixture reviewed condition",
            min_recovery_minutes=120)
        physical.record_condition_death(sim,id="integration-test-successor-terminal",
            condition="integration-test-successor-illness",evidence="fixture reviewed terminal outcome",
            scope="synthetic")
        world=snapshot(session)
        selection=prepare_successor(world,successor="Tarin",scope="synthetic")
        handoff=prepare_handoff(world,selection=selection,scope="synthetic")
        perspective=review_perspective(world,handoff,selection=selection,
            reviewed_hashes=[digest(marker)],reviewer="fixture exact personal recollection",scope="synthetic")
        assert "FORMER_PLAYER_SECRET_289" not in str(perspective)
        assert "OTHER_ACTOR_SECRET_289" not in str(perspective)
        return {"world_hash":world["sha256"],"handoff_hash":handoff["hash"],
                "actor":"Tarin","perspective":perspective}
    finally:
        close(session)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True)
    args=parser.parse_args()
    with contextlib.redirect_stdout(sys.stderr):
        result=generate()
    write_new(args.out,result)
    print("Reviewed synthetic successor recollection exported.")

if __name__=="__main__":
    main()
