"""Original native conditional Plan/Beat state on actual approved turns."""
import copy
import json
import os
from pathlib import Path
import pytest
from core.turns import digest
from integrations.adventure_talemate_arcs import prepare,revise,store_private
from talemate.agents.director.plan.util import get_plan

def seal(p):
    return {"packet":p,"hash":digest(p)}

def test_native_arc_changes_when_actual_world_invalidates_a_planned_beat(scene):
    data=json.loads(Path(os.environ["EDWARD_ARC_INPUT"]).read_text(encoding="utf-8"))
    first,second=data["turns"]
    old=seal({"scope":"synthetic","turn":first,"prior":[]})
    now=seal({"scope":"synthetic","turn":second,"prior":[first]})
    anchor=first["packet"]["consequences"][0]["id"]
    def spec(mode,typ,tension,opportunity,condition,alternative,anchors=None):
        return {"mode":mode,"type":typ,"tension":tension,"pacing":"moderate",
            "anchors":anchors or [anchor],"opportunity":opportunity,
            "condition":condition,"alternative":alternative}
    specs=[
        spec("investigation","narration",.3,"Inspect the ferry fittings.","Only if the traveler chooses to investigate.","Keep the crossing unresolved."),
        spec("conflict","action",.8,"A chain defect might interrupt the crossing.","Only if an actual defect is found.","Discard if the chain is intact."),
        spec("relationship","dialogue",.5,"A worker may ask for help later.","Only if a worker actually seeks help.","Do not invent a request."),
    ]
    private=prepare(old,specs=specs,reviewer="fixture:conditional direction",scope="synthetic")
    p=private["packet"]
    assert not p["publication_allowed"] and not p["world_changed"]
    assert [t["status"] for t in p["plan"]["tasks"]]==["pending"]*3
    assert all(not c["arc"]["close_arc"] for c in p["chunks"])
    assert not scene.history and not scene.character_data
    pid=store_private(scene,private,scope="synthetic")
    assert get_plan(scene,pid).model_dump(mode="json")==p["plan"]
    actual=second["packet"]["consequences"][0]
    assert "chain is intact" in actual["text"]
    ids=[t["id"] for t in p["plan"]["tasks"]]
    outcomes=[{"id":ids[0],"status":"completed","source_id":actual["id"],"source_hash":digest(actual),
        "reason":"The approved inspection actually occurred."},
        {"id":ids[1],"status":"skipped","source_id":actual["id"],"source_hash":digest(actual),
        "reason":"The approved source establishes an intact chain."}]
    next_specs=[spec("daily_life","dialogue",.2,"A normal crossing may proceed.",
        "Only if travel is actually chosen and possible.","Remain at the station.",[actual["id"]])]
    kw=dict(outcomes=outcomes,new_specs=next_specs,reviewer="fixture:reviewed exact outcome",scope="synthetic")
    with pytest.raises(ValueError):
        revise(old,now,private,**(kw|{"outcomes":[outcomes[0]|{"source_hash":"invented"}]}))
    with pytest.raises(ValueError):
        prepare(old,specs=[specs[0]|{"anchors":[actual["id"]]}],reviewer="fixture",scope="synthetic")
    before=copy.deepcopy(private)
    revised=revise(old,now,private,**kw)
    assert private==before
    q=revised["packet"]
    assert [t["status"] for t in q["plan"]["tasks"]]==["completed","skipped","pending","pending"]
    assert q["plan"]["status"]=="planning"
    assert all(not c["arc"]["close_arc"] for c in q["chunks"])
    assert not q["publication_allowed"]
    assert store_private(scene,revised,scope="synthetic")==pid
    assert get_plan(scene,pid).model_dump(mode="json")==q["plan"]
    assert not scene.history and not scene.character_data
    with pytest.raises(ValueError):
        revise(old,now,revised,**kw)


def test_long_arc_plan_retires_only_settled_beats_and_keeps_identity(scene):
    from integrations.adventure_talemate_arcs import _make_room,_append
    from talemate.agents.director.plan.schema import Plan
    data=json.loads(Path(os.environ["EDWARD_ARC_INPUT"]).read_text(encoding="utf-8"))
    first,second=data["turns"]
    old=seal({"scope":"synthetic","turn":first,"prior":[]})
    now=seal({"scope":"synthetic","turn":second,"prior":[first]})
    anchor=first["packet"]["consequences"][0]["id"]
    def spec(i):
        return {"mode":"investigation","type":"narration","tension":.3,"pacing":"moderate",
            "anchors":[anchor],"opportunity":f"Opportunity {i}",
            "condition":"Only if established","alternative":"Remain unresolved"}
    receipt=prepare(old,specs=[spec(i) for i in range(24)],reviewer="fixture",scope="synthetic")
    plan=Plan.model_validate(copy.deepcopy(receipt["packet"]["plan"]))
    _append(plan,old["packet"],[spec(i) for i in range(24,48)])
    _append(plan,old["packet"],[spec(i) for i in range(48,64)])
    # Full live plan must not drop an unresolved opportunity.
    with pytest.raises(ValueError):_make_room(plan,2)
    assert len(plan.tasks)==64
    first_id,second_id=[t.id for t in plan.tasks[:2]]
    plan.complete_task(first_id)
    plan.get_task(second_id).status="skipped"
    for ident in (first_id,second_id):
        plan.meta["resolutions"][ident]={"fixture":"retained in prior receipt"}
    pending=[t.id for t in plan.tasks if t.status=="pending"]
    _make_room(plan,2)
    assert plan.meta["retired_ids"]==[first_id,second_id]
    assert [t.id for t in plan.tasks]==pending
    assert first_id not in plan.meta["conditions"]
    assert second_id not in plan.meta["resolutions"]
    with pytest.raises(ValueError):_append(plan,now["packet"],[spec(0)])
    _append(plan,now["packet"],[spec(64),spec(65)])
    assert len(plan.tasks)==64
    assert all(t.status=="pending" for t in plan.tasks)
    assert receipt["packet"]["plan"]["tasks"][0]["id"]==first_id
    assert Plan.model_validate(plan.model_dump(mode="json")).meta["retired_ids"]==[first_id,second_id]
