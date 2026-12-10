"""Cross-engine progression rehearsal using separate installed runtimes."""
import argparse
import contextlib
import json
import sys
from pathlib import Path
from core.turns import digest
from integrations.adventure_talemate_progression import prepare,apply_reviewed
from scripts.native_session_rehearsal import initial,close,snapshot,factory
from scripts.native_turn import read,write_new


def generate():
    session=initial([])
    try:
        sim,res,routes,notices,macro=session
        actor="Tarin"
        p=routes.physical
        attempt=p.attempt(id="integration-test-watch-practice",actor=actor,ability="watch",
            target=None,controller="world",action="Practice observing the landing.",
            evidence="fixture:reviewed practice")
        sim.ledger.advance_clock(60)
        world=snapshot(session)
        source=next(a for a in world["packet"]["physical"]["attempts"] if a["id"]==attempt.id)
        request=prepare(world,actor=actor,basis="practice",source_id=attempt.id,
            source_hash=digest(source),scope="synthetic")
        return world,request
    finally:
        close(session)


def verify(world,request,proposal):
    from integrations.adventure_checkpoint import restore
    b=request["packet"]
    x=proposal["packet"]["proposals"][0]
    assert x["ability"]=="night_watch"
    profile={"status":"established","source":"native-progression:"+b["source_hash"]+":"+proposal["hash"],
        "limits":x["limits"],"cost":{},"requires_body":["eyes"]}
    kw=dict(uid=x["uid"],id="integration-test-night-watch",profile=profile,
        evidence="fixture:reviewed practice and limitation",scope="synthetic",factory=lambda:factory([]))
    try:
        apply_reviewed(world,request,proposal,**(kw|{"profile":profile|{"source":"invented"}}))
    except ValueError:
        pass
    else:
        raise AssertionError("Ungrounded physical profile accepted")
    result=apply_reviewed(world,request,proposal,**kw)["packet"]
    assert result["status"]=="candidate_needs_director_review"
    assert result["publication_allowed"] is False
    old=world["packet"]
    new=result["world"]["packet"]
    assert old["minute"]==new["minute"]
    assert old["physical"]["injuries"]==new["physical"]["injuries"]
    assert old["physical"]["deaths"]==new["physical"]["deaths"]
    assert old["physical"]["profiles"][old["player"]]==new["physical"]["profiles"][old["player"]]
    assert "night_watch" not in old["physical"]["profiles"]["Tarin"]["abilities"]
    session=restore(result["world"],factory=lambda:factory([]),scope="synthetic")
    try:
        assert session[2].physical.eligibility("Tarin","night_watch","world")["status"]=="eligible"
        assert session[2].physical.eligibility(session[0].ledger.player_name,"night_watch","player")["status"]=="rejected"
    finally:
        close(session)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    g=sub.add_parser("generate")
    for f in ("world","request"): g.add_argument("--"+f,required=True)
    a=sub.add_parser("verify")
    for f in ("world","request","proposal"): a.add_argument("--"+f,required=True)
    args=parser.parse_args()
    with contextlib.redirect_stdout(sys.stderr):
        if args.command=="generate":
            world,request=generate()
            write_new(args.world,world)
            write_new(args.request,request)
        else:
            verify(read(args.world),read(args.request),read(args.proposal))
    print("Native progression diagnostic completed; no live publication.")


if __name__=="__main__":
    main()
