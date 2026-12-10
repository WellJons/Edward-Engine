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

def generate():
    session=initial([])
    try:
        sim=session[0]
        w=sim.ledger
        # Diagnostic source is deliberately authored at a native journal
        # boundary; not a claim that the fixture model learned by itself.
        actor="Tarin"
        e=w.append_narrative_entry(kind="npc_resolution",actor=actor,
            text="Tarin completes a reviewed exercise and discovers a way to sense nearby vibrations.",
            location_id=w.get_npc(actor).location_id)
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
    result=stage_ability(base,brief,proposal,uid="fixture-sense",
        profile={"status":"established","limits":"Nearby vibration only; no remote knowledge",
                 "cost":{"stamina":1}},
        basis="breakthrough",source_id=brief["packet"]["sources"][0]["id"],
        reviewer="fixture:confirmed cause, costs and limits",scope="synthetic")
    p=result["packet"]
    assert p["status"]=="candidate_needs_director_review" and not p["publication_allowed"]
    assert "vibration sense" not in base["packet"]["physical"]["profiles"]["Tarin"]["abilities"]
    session=restore(p["world"],factory=lambda:factory([]),scope="synthetic")
    try:
        physical=session[2].physical
        assert physical.eligibility("Tarin","vibration sense","world")["reason"]=="insufficient_resources"
        assert not physical.death("Tarin")
        assert p["acquisition"] in physical.snapshot()["advancements"]
    finally:
        close(session)
    return result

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
            parser.error("Both input and proposal required")
    Path(a.out).write_text(json.dumps(result,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print("Private native progression diagnostic produced.")
if __name__=="__main__":
    main()
