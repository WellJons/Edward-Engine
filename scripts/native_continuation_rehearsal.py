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


def verify(store):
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
    pending=str(uuid.uuid4())
    store.send("chronicles",pending,"A separate explicit human decision.")
    try:continuation.start(store,boundary="continue_world",reviewer="fixture")
    except Conflict:pass
    else:raise AssertionError("Concurrent human action ignored")
    return continuation.summary(session)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True,type=Path)
    args=parser.parse_args()
    if not args.db.is_file():parser.error("Existing synthetic fixture required")
    # The CI source itself is kept unchanged; pending action test is run
    # only in a separate disposable verified copy.
    from local_web.archive_audit import verified_backup
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"chat.sqlite3";verified_backup(args.db,path)
        with contextlib.redirect_stdout(io.StringIO()):
            result=verify(Store(path))
    print(json.dumps(result,ensure_ascii=False))

if __name__=="__main__":main()
