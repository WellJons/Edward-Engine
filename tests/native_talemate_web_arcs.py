"""Original Talemate private arc reviews tied to actual web publications."""
import copy
import os
from pathlib import Path
import uuid
import pytest
from core.turns import digest
from local_web.store import Store,Conflict
from local_web import native_arc_catalog as arcs
from local_web.archive_audit import audit,verified_backup
from talemate.agents.director.plan.util import get_plan

def test_arc_ledger_native_replay_and_backup(persistence_scene_factory,tmp_path):
    original=Store(Path(os.environ["EDWARD_CONTINUATION_DB"])).native_history()
    assert len(original)==2
    path=tmp_path/"arcs.sqlite3";store=Store(path);store.enable_native()
    def publish(bundle):
        req=str(uuid.uuid4())
        store.send("chronicles",req,bundle["candidate"]["packet"]["action"])
        return store.native_publish(req,bundle)
    first,second=original
    assert publish(first)["revision"]==1
    package=arcs.export(store)
    anchor=first["pair"]["packet"]["turns"][-1]["packet"]["consequences"][0]["id"]
    def spec(mode,typ,tension,opportunity,condition,alternative,anchors=None):
        return {"mode":mode,"type":typ,"tension":tension,"pacing":"moderate",
            "anchors":anchors or [anchor],"opportunity":opportunity,
            "condition":condition,"alternative":alternative}
    specs=[spec("investigation","narration",.3,"Inspect the ferry fittings.","Only if the traveler chooses to investigate.","Keep the crossing unresolved."),
           spec("conflict","action",.8,"A chain defect might interrupt the crossing.","Only if an actual defect is found.","Discard if the chain is intact."),
           spec("relationship","dialogue",.5,"A worker may ask for help later.","Only if a worker actually seeks help.","Do not invent a request.")]
    kw={"specs":specs,"outcomes":[],"reviewer":"fixture director","attest":True}
    with pytest.raises(ValueError):arcs.accept(store,package,scene=persistence_scene_factory(),**(kw|{"attest":False}))
    r=arcs.accept(store,package,scene=persistence_scene_factory(),**kw)
    assert store.native_base()==first["pair"]
    assert arcs.replay(store,scene_factory=persistence_scene_factory)==1
    from integrations.adventure_narrative_context import export_context
    ctx=export_context(second["candidate"],second["approval"],base=first["pair"])
    guidance=arcs.guidance(store,ctx,expected_head=first["pair"]["sha256"])
    assert guidance["status"]=="conditional_only" and guidance["total_pending"]==3
    assert guidance["record_hash"]==r["hash"]
    assert guidance["pending"][1]["condition"]=="Only if an actual defect is found."
    with pytest.raises(Conflict):arcs.guidance(store,ctx,expected_head="stale")
    with pytest.raises(Conflict):arcs.accept(store,package,scene=persistence_scene_factory(),**kw)
    assert publish(second)["revision"]==2
    store=Store(path)
    package=arcs.export(store)
    assert package["packet"]["previous_receipt"]==r["receipt"]
    event=second["pair"]["packet"]["turns"][-1]["packet"]["consequences"][0]
    assert "chain is intact" in event["text"]
    ids=[t["id"] for t in r["receipt"]["packet"]["plan"]["tasks"]]
    outcomes=[{"id":ids[0],"status":"completed","source_id":event["id"],"source_hash":digest(event),
        "reason":"The approved inspection actually occurred."},
        {"id":ids[1],"status":"skipped","source_id":event["id"],"source_hash":digest(event),
        "reason":"The approved source establishes an intact chain."}]
    kw={"specs":[],"outcomes":outcomes,"reviewer":"fixture director","attest":True}
    bad=copy.deepcopy(outcomes);bad[0]["source_hash"]="invented"
    with pytest.raises(ValueError):arcs.accept(store,package,scene=persistence_scene_factory(),**(kw|{"outcomes":bad}))
    public=store.page("chronicles",include_world=True)
    scene=persistence_scene_factory()
    r2=arcs.accept(store,package,scene=scene,**kw)
    p=r2["receipt"]["packet"]["plan"]
    assert [t["status"] for t in p["tasks"]]==["completed","skipped","pending"]
    assert get_plan(scene,p["id"]).model_dump(mode="json")==p
    assert store.page("chronicles",include_world=True)==public and store.native_base()==second["pair"]
    assert arcs.replay(store,scene_factory=persistence_scene_factory)==2
    assert audit(path)["storage"]["reviewed_arc_records"]==2
    backup=tmp_path/"arc-backup.sqlite3"
    assert verified_backup(path,backup)["storage"]["reviewed_arc_records"]==2
    assert arcs.replay(Store(backup),scene_factory=persistence_scene_factory)==2
    with Store(backup).db() as db:db.execute("UPDATE native_arc_reviews SET record_hash='changed' WHERE revision=2")
    with pytest.raises(ValueError):audit(backup)
    assert audit(path)["storage"]["reviewed_arc_records"]==2
