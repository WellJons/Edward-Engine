"""Actual retained native source for private Talemate progression fixture."""
import argparse
import contextlib
import io
import json
from pathlib import Path
from core.turns import digest
from integrations.adventure_talemate_scene import _entry
from integrations.adventure_talemate_progression import prepare,stage_ability
from scripts.native_session_rehearsal import initial,close,snapshot,factory
from integrations.adventure_checkpoint import restore

def generate(kind="practice"):
    session=initial([])
    try:
        sim=session[0]
        w=sim.ledger
        # Diagnostic source is deliberately authored at a native journal
        # boundary; not a claim that the fixture model learned by itself.
        if kind=="practice":
            actor="Tarin"
            physical=session[2].physical
            attempt=physical.attempt(id="integration-test-progression-practice",actor=actor,
                ability="watch",target=None,controller="world",action="Practice observing the landing.",
                evidence="fixture:reviewed practice")
            w.advance_clock(60)
            e=w.append_narrative_entry(kind="npc_resolution",actor=actor,
                text="Tarin completes a reviewed exercise and discovers a way to sense nearby vibrations.",
                location_id=w.get_npc(actor).location_id)
        elif kind=="transformation":
            actor=w.player_name
            session[2].physical.record_condition(id="integration-test-existing-fever",actor=actor,
                kind="illness",origin="fixture:existing infection",description="Persistent fever.",
                blocks=["walk"],prevents_movement=False,evidence="fixture:reviewed illness",
                min_recovery_minutes=120)
            e=w.append_narrative_entry(kind="scene_resolution",actor=actor,
                text="A reviewed transformation makes a previously impossible mode of flight conceivable.",
                location_id=w.player_location_id)
        else:
            raise ValueError("Unknown progression rehearsal")
        w.append_narrative_entry(kind="diagnostic_private",actor="Mera",
            text="UNRELATED_PRIVATE_PROFILE_976")
        base=snapshot(session)
        brief=prepare(base,actor=actor,reviewed_hashes={e["id"]:digest(_entry(e))},
            reviewer="fixture:reviewed personal consequence",scope="synthetic")
        return {"world":base,"brief":brief}
    finally:
        close(session)

def verify(data,proposal):
    base=data["world"]; brief=data["brief"]
    transformation=brief["packet"]["is_player"]
    actor=brief["packet"]["actor"]
    ability="sky stride" if transformation else "vibration sense"
    kw=dict(uid="fixture-sense",
        profile={"status":"established","limits":"Flight without ordinary lift; no immunity" if transformation else "Nearby vibration only; no remote knowledge",
                 "cost":{} if transformation else {"stamina":1}},
        basis="transformation" if transformation else "practice",
        practice=None if transformation else "integration-test-progression-practice",
        source_id=brief["packet"]["sources"][0]["id"],
        reviewer="fixture:confirmed cause, costs and limits",scope="synthetic")
    for changed in (kw|{"source_id":999999},kw|{"uid":"fixture-confidence"},
                    kw|{"profile":kw["profile"]|{"source":"invented"}}):
        try:
            stage_ability(base,brief,proposal,**changed)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid progression approval accepted")
    result=stage_ability(base,brief,proposal,**kw)
    p=result["packet"]
    assert p["status"]=="candidate_needs_director_review" and not p["publication_allowed"]
    assert ability not in base["packet"]["physical"]["profiles"][actor]["abilities"]
    old=base["packet"]; new=p["world"]["packet"]
    assert old["minute"]==new["minute"]
    for field in ("injuries","deaths","attempts"):
        assert old["physical"][field]==new["physical"][field]
    assert old["resources"]==new["resources"]
    for name in old["physical"]["profiles"]:
        if name!=actor:
            assert old["physical"]["profiles"][name]==new["physical"]["profiles"][name]
    session=restore(p["world"],factory=lambda:factory([]),scope="synthetic")
    try:
        physical=session[2].physical
        if transformation:
            assert physical.eligibility(actor,ability,"player")["status"]=="eligible"
            assert physical.eligibility(actor,"walk","player")["reason"]=="injury_blocks_ability"
            assert physical.injuries(actor)[0].kind=="illness"
            assert physical.eligibility("Tarin",ability,"world")["status"]=="rejected"
        else:
            assert physical.eligibility(actor,ability,"world")["reason"]=="insufficient_resources"
            assert physical.eligibility(session[0].ledger.player_name,ability,"player")["status"]=="rejected"
        assert not physical.death(actor)
        assert p["acquisition"] in physical.snapshot()["advancements"]
    finally:
        close(session)
    return result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",required=True)
    parser.add_argument("--input")
    parser.add_argument("--proposal")
    parser.add_argument("--kind",choices=("practice","transformation"),default="practice")
    a=parser.parse_args()
    with contextlib.redirect_stdout(io.StringIO()):
        if a.input and a.proposal:
            result=verify(json.loads(Path(a.input).read_text(encoding="utf-8")),
                          json.loads(Path(a.proposal).read_text(encoding="utf-8")))
        elif not a.input and not a.proposal:
            result=generate(a.kind)
        else:
            parser.error("Both input and proposal required")
    from scripts.native_turn import write_new
    write_new(a.out,result)
    print("Private native progression diagnostic produced.")
if __name__=="__main__":
    main()
