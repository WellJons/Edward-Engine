"""Round-trip actual Talemate Character Creator result into native Adventure roster.

The generator runs in the independent Talemate Python environment. Only
sealed JSON packets cross to Concordia; no shared Python scene, model, or
player input. All demonstration actors and reports are noncanonical.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import io
import json
from pathlib import Path
from core.turns import digest
from integrations.adventure_talemate_scene import _entry
from integrations.adventure_talemate_debut import prepare, stage
from integrations.adventure_checkpoint import restore
from scripts.native_session_rehearsal import initial, factory, snapshot, close
from scripts.native_turn import write_new


def generate():
    session=initial([])
    try:
        sim=session[0]
        world=sim.ledger
        # A reviewed synthetic scene describes a new traveler arriving;
        # it is not generated canon or evidence of any real-world arrival.
        entry=world.append_narrative_entry(kind="npc_resolution",
            actor="Tarin", location_id=world.player_location_id,
            text="A young courier enters the river station with a torn glove, "
                 "looks for a missing letter and asks the gatekeeper about "
                 "a vanished river patrol. Tarin watches her arrive.")
        world.append_narrative_entry(kind="diagnostic_private",
            actor="Mera", text="PRIVATE_UNRELATED_NPC_SECRET_592")
        base=snapshot(session)
        brief=prepare(base,source_id=entry["id"],source_hash=digest(_entry(entry)),
            reviewer="Fixture reviewer verified one actual native arrival event.",
            scope="synthetic")
        return {"world":base,"brief":brief}
    finally:
        close(session)


def verify(data,proposal):
    base=data["world"]; brief=data["brief"]
    before=copy.deepcopy(base)
    result=stage(base,brief,proposal,tier="hot",reviewer=
        "Independent reviewer confirmed source, identity and feasible goal",
        scope="synthetic")
    p=result["packet"]
    assert p["status"]=="candidate_needs_director_review"
    assert p["publication_allowed"] is False
    candidate=p["candidate"]["packet"]
    assert candidate["publication_allowed"] is False
    assert before==base
    changed=candidate["world"]
    previous=restore(base,factory=lambda:factory([]),scope="synthetic")
    next_session=restore(changed,factory=lambda:factory([]),scope="synthetic")
    try:
        new=next_session[0].ledger.get_npc(proposal["packet"]["native"]["name"])
        assert new is not None
        assert new.goal==proposal["packet"]["native"]["attributes"]["goal"]
        assert new.role_summary==proposal["packet"]["native"]["description"]
        assert new.traits==proposal["packet"]["native"]["dialogue_instructions"]
        assert new.formative_memories
        assert len(new.sub_minds)>=3
        assert previous[0].ledger.get_npc(new.name) is None
        from integrations.adventure_turn_review import _native_ledger
        old_state=_native_ledger(base["packet"])
        new_state=_native_ledger(changed["packet"])
        for attr in ("player_location_id","player_inventory","player_status"):
            assert old_state[attr]==new_state[attr]
        for name in old_state["npcs"]:
            for key in ("name", "role_summary", "goal", "traits", "relationships",
                        "formative_memories", "secret", "wound", "faction"):
                assert old_state["npcs"][name][key]==new_state["npcs"][name][key]
        # Native RosterManager may rebalance tier/hibernation states when the
        # new resident arrives. Those lifecycle updates are not new identity.
        assert "PRIVATE_UNRELATED_NPC_SECRET_592" not in repr(new)
        # Repeated use of the same original offer cannot create a double.
        try:
            stage(changed,brief,proposal,tier="hot",
                reviewer="Duplicate source should fail",scope="synthetic")
        except ValueError:
            pass
        else:
            raise AssertionError("Replayed generated character was re-registered")
    finally:
        close(next_session)
        close(previous)
    return {"scope":"synthetic","status":"native_character_rehydrated",
            "character":p["candidate"]["packet"]["receipt"]["name"],
            "candidate_world":changed["sha256"],
            "original_world_unchanged":before==base,
            "publication_allowed":False}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",required=True)
    parser.add_argument("--input")
    parser.add_argument("--proposal")
    a=parser.parse_args()
    with contextlib.redirect_stdout(io.StringIO()):
        if a.input and a.proposal:
            result=verify(json.loads(Path(a.input).read_text(encoding="utf-8")),
                          json.loads(Path(a.proposal).read_text(encoding="utf-8")))
        elif not a.input and not a.proposal:
            result=generate()
        else:
            parser.error("--input and --proposal must be supplied together")
    write_new(a.out,result)
    print("Native Talemate / Adventure debut handoff fixture produced.")


if __name__=="__main__":
    main()
