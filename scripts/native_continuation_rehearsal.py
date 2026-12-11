"""Original native autonomy on the stopped head of an actual web fixture."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import tempfile
import uuid
from core.turns import digest
from local_web.store import Store,Conflict
from local_web import native_continuation as continuation
from integrations.adventure_talemate_checkpoint import native_journal,match_journal_extension
from scripts.native_session_rehearsal import factory


def verify(store,*,notice_out=None,continuation_out=None):
    from examples.adventure.runner import RichLocalMockModel
    class Model(RichLocalMockModel):
        def sample_text(self,prompt,**kwargs):
            if "Take one meaningful next action or speak first" in prompt:
                return "Tarin says, 'We need to repair the landing before evening.'"
            return super().sample_text(prompt,**kwargs)
    def build():
        return factory([],model=Model())
    old=store.native_base()
    public=store.page("chronicles",include_world=True)
    # Exercise the new configured-model route on original native engines
    # using fixture inference only. Never change the published profile.
    import copy
    from unittest.mock import patch
    from integrations.adventure_checkpoint import _digest
    from integrations.adventure_turn_review import validate_candidate,model_profile
    from scripts.native_turn import propose_world
    test_pair=copy.deepcopy(old)
    profile={"mode":"local_ollama","endpoint":"http://127.0.0.1:11434",
        "model":"fixture:latest","model_digest":"a"*64,
        "embedding_model":"fixture-embed:latest","embedding_digest":"b"*64}
    saved=test_pair["packet"]["world"]
    saved["packet"]["diagnostic_model_mode"]=profile["mode"]
    saved["packet"]["diagnostic_model_profile"]=profile
    saved["sha256"]=_digest(saved["packet"])
    test_pair["sha256"]=_digest(test_pair["packet"])
    before=copy.deepcopy(test_pair)
    with patch("integrations.concordia_local.installed_profile",return_value=profile), \
         patch("integrations.concordia_local.factories",return_value=(lambda _:Model(),lambda _:None)):
        local=propose_world(base=test_pair,model_name="fixture",embedding_model="fixture-embed")
    p=validate_candidate(local,test_pair)
    assert p["action"] is None and p["entries"]
    assert model_profile(p["world"]["packet"])==profile
    _,prior_log=native_journal(saved)
    _,new_log=native_journal(p["world"])
    assert not any(e["kind"]=="player_action" for e in match_journal_extension(prior_log,new_log))
    assert test_pair==before and store.native_base()==old
    assert store.page("chronicles",include_world=True)==public

    session=continuation.start(store,boundary="continue_world",reviewer="fixture independent director")
    assert session["packet"]["human_action"] is None
    for boundary in ("continue_world","player_decision"):
        offered=continuation.options(store,session,factory=build)
        choices=offered["packet"]["agenda"]["packet"]["options"]
        choice=next(x["id"] for x in choices if x["kind"]=="local_initiative")
        proposal=continuation.propose(store,session,offered,choice=choice,factory=build)
        p=proposal["packet"]["candidate"]["packet"]
        entries={x["entry"]["id"]:x["hash"] for x in p["entries"]}
        assert entries
        kw={"attest":True,"world_hash":p["world"]["sha256"],"selected":entries,
            "boundary":boundary,"evidence":"Fixture: reviewed actual native NPC initiative and entire candidate."}
        try:continuation.review(store,session,proposal,**(kw|{"attest":False}))
        except ValueError:pass
        else:raise AssertionError("Implicit approval")
        try:continuation.review(store,session,proposal,**(kw|{"world_hash":"wrong"}))
        except ValueError:pass
        else:raise AssertionError("Wrong world accepted")
        session=continuation.review(store,session,proposal,**kw)
        # Re-open original SQLite and re-read the exact saved private artifact.
        session=json.loads(json.dumps(session))
        store=Store(store.path)
        assert store.native_base()==old
    try:continuation.options(store,session,factory=build)
    except Conflict:pass
    else:raise AssertionError("Crossed the player decision boundary")
    chain=session["packet"]["chain"]
    w,log=native_journal(old["packet"]["world"])
    for record in chain:
        new,added=native_journal(record["candidate"]["packet"]["world"])
        suffix=match_journal_extension(log,added)
        assert not any(e["kind"]=="player_action" for e in suffix)
        assert new["minute"]>w["minute"]
        assert record["approval"]["packet"]["boundary"] in ("continue_world","player_decision")
        w,log=new,added
    assert len(chain)==2 and store.page("chronicles",include_world=True)==public
    if continuation_out is not None:
        from local_web.review_console import write_private
        write_private(continuation_out,session)
    # Another detached branch tests real delayed delivery. It is not the
    # already stopped narrative branch and never enters the public archive.
    from local_web import native_notice
    pending_report=native_notice.export(store,actor="Tarin",factory=build)
    assert pending_report["packet"]["reports"]==[]
    try:native_notice.export(store,actor="Mera",factory=build)
    except ValueError:pass
    else:raise AssertionError("Unmapped actor obtained a report")
    delivery=continuation.start(store,boundary="continue_world",reviewer="fixture delivery branch")
    delivered=None
    for _ in range(continuation.MAX_STEPS):
        offer=continuation.options(store,delivery,factory=build)
        choice=next(x["id"] for x in offer["packet"]["agenda"]["packet"]["options"] if x["kind"]=="local_initiative")
        proposal=continuation.propose(store,delivery,offer,choice=choice,factory=build)
        p=proposal["packet"]["candidate"]["packet"]
        delivery=continuation.review(store,delivery,proposal,attest=True,world_hash=p["world"]["sha256"],
            selected={x["entry"]["id"]:x["hash"] for x in p["entries"]},
            boundary="continue_world",evidence="Fixture-only reviewed native delivery branch.")
        delivered=native_notice.export(store,actor="Tarin",session=delivery,factory=build)
        if delivered["packet"]["reports"]:break
    assert delivered and len(delivered["packet"]["reports"])==1
    assert "REMOTE_PRIVATE_SESSION_478" in delivered["packet"]["reports"][0]["packet"]["report"]["claim"]
    assert native_notice.export(store,actor="Tarin",session=delivery,factory=build)==delivered
    assert native_notice.export(store,actor="Tarin",factory=build)==pending_report
    assert store.native_base()==old and store.page("chronicles",include_world=True)==public
    if notice_out is not None:
        from local_web.review_console import write_private
        write_private(notice_out,delivered)
    pending=str(uuid.uuid4())
    store.send("chronicles",pending,"A separate explicit human decision.")
    try:continuation.start(store,boundary="continue_world",reviewer="fixture")
    except Conflict:pass
    else:raise AssertionError("Concurrent human action ignored")
    return continuation.summary(session)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True,type=Path)
    parser.add_argument("--notice-out",type=Path)
    parser.add_argument("--continuation-out",type=Path)
    args=parser.parse_args()
    if not args.db.is_file():parser.error("Existing synthetic fixture required")
    # The CI source itself is kept unchanged; pending action test is run
    # only in a separate disposable verified copy.
    from local_web.archive_audit import verified_backup
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"chat.sqlite3";verified_backup(args.db,path)
        with contextlib.redirect_stdout(io.StringIO()):
            result=verify(Store(path),notice_out=args.notice_out,continuation_out=args.continuation_out)
    print(json.dumps(result,ensure_ascii=False))

if __name__=="__main__":main()
