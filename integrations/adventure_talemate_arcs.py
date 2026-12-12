"""Native Talemate Plan/Beat as director-private conditional opportunities.

Do not invoke plan_expand_beats (which writes prose and marks beats done).
The original Plan and tension chunking provide planning state only.
Actual approved Adventure consequences can fulfill or invalidate a beat.
Semantic review remains a trusted caller responsibility, not hash proof.
"""
from __future__ import annotations

import copy
import math
from core.turns import digest
from core.direction import MODES
from integrations.adventure_narrative_context import checked_context

def _seal(p):
    p=copy.deepcopy(p)
    return {"packet":p,"hash":digest(p)}

def _text(x,n):
    return isinstance(x,str) and 0<len(x.strip())<=n

def _sources(c):
    return {e["id"]:e for t in [*c["prior"],c["turn"]]
            for e in t["packet"]["consequences"]}

def _specs(c,specs):
    if not isinstance(specs,list) or not 1<=len(specs)<=24:
        raise ValueError("Bounded conditional arc opportunities required")
    sources=_sources(c)
    for s in specs:
        if (not isinstance(s,dict) or set(s)!={"mode","type","tension","pacing","anchors",
            "opportunity","condition","alternative"} or s["mode"] not in MODES
            or s["type"] not in ("narration","dialogue","action","transition","reveal")
            or s["pacing"] not in ("slow","moderate","fast")
            or type(s["tension"]) not in (int,float) or not math.isfinite(s["tension"])
            or not 0<=s["tension"]<=1 or not isinstance(s["anchors"],list)
            or not 1<=len(s["anchors"])<=8
            or any(type(i) is not int or i not in sources for i in s["anchors"])
            or len(set(s["anchors"]))!=len(s["anchors"])
            or any(not _text(s[k],1200) for k in ("opportunity","condition","alternative"))):
            raise ValueError("Arc needs grounded anchors and conditional alternatives")
    return specs

def _chunks(plan,max_chunk_size):
    from talemate.agents.director.plan.expand import compute_chunks,compute_arc_info
    pending=[t for t in plan.tasks if t.status=="pending"]
    if not pending:
        return []
    chunks=compute_chunks(pending,max_chunk_size)
    # No claim of closure just because a planned tension curve falls.
    return [{"ids":[t.id for t in chunk],"arc":info.model_dump(mode="json")}
            for chunk,info in zip(chunks,compute_arc_info(chunks,pending,close_arc=False))]

def _append(plan,c,specs):
    from talemate.agents.director.plan.schema import Beat
    sources=_sources(c)
    for s in _specs(c,specs):
        anchors=[{"id":i,"hash":digest(sources[i])} for i in s["anchors"]]
        identity=digest({"run":c["turn"]["packet"]["run_id"],"spec":s,"anchors":anchors})[:24]
        if plan.get_task(identity) or identity in plan.meta.get("retired_ids",[]):
            raise ValueError("Duplicate arc opportunity; do not restart an old beat")
        plan.insert_task(Beat(id=identity,description=s["opportunity"],
            type=s["type"],pacing=s["pacing"],tension=s["tension"]))
        plan.meta["conditions"][identity]={"mode":s["mode"],"condition":s["condition"],
            "alternative":s["alternative"],"anchors":anchors}

def _make_room(plan,incoming):
    """Retain the active plan and most recent terminal tasks.

    Previous immutable arc receipts preserve complete old tasks and evidence.
    Only terminal tasks may leave the working plan; their identities remain
    reserved so a previously settled opportunity cannot be restarted.
    No extra inference, clock or scheduler is introduced.
    """
    overflow=len(plan.tasks)+incoming-64
    if overflow<=0:
        return
    terminal=[t for t in plan.tasks if t.status in ("completed","skipped")]
    if len(terminal)<overflow:
        raise ValueError("Private plan budget exceeded by unresolved opportunities")
    retired=plan.meta.setdefault("retired_ids",[])
    remove={t.id for t in terminal[:overflow]}
    retired.extend(t.id for t in terminal[:overflow])
    # Use the original native Plan task collection, not a second plan.
    plan.tasks=[t for t in plan.tasks if t.id not in remove]
    for ident in remove:
        plan.meta["conditions"].pop(ident)
        plan.meta["resolutions"].pop(ident)


def prepare(context,*,specs,reviewer,max_chunk_size=5,scope):
    from talemate.agents.director.plan.schema import Plan,PlanStatus
    c=checked_context(context)
    if scope!="synthetic" or not _text(reviewer,2000) or type(max_chunk_size) is not int or not 3<=max_chunk_size<=12:
        raise ValueError("Explicit private synthetic direction review required")
    ident=digest({"context":context["hash"],"specs":specs})[:24]
    plan=Plan(id=ident,instructions="Conditional opportunities, not a script or future facts.",
        status=PlanStatus.planning,meta={"conditions":{},"resolutions":{}})
    _append(plan,c,specs)
    return _seal({"scope":scope,"context":context["hash"],"plan":plan.model_dump(mode="json"),
        "chunks":_chunks(plan,max_chunk_size),"max_chunk_size":max_chunk_size,
        "reviewer":reviewer,"world_changed":False,"publication_allowed":False})

def revise(previous_context,context,previous,*,outcomes,new_specs,reviewer,scope):
    """Advance the private plan only after actual next approved source.

    A completed beat means a reviewed opportunity was fulfilled, not that
    a planned narrative became fact. An invalidated opportunity is skipped.
    Unresolved opportunities remain pending. A real user choice or NPC
    action may invalidate the plan. No automatic execution or completion.
    """
    from talemate.agents.director.plan.schema import Plan,PlanStatus,Beat
    old=checked_context(previous_context)
    now=checked_context(context)
    if (scope!="synthetic" or not _text(reviewer,2000)
        or now["prior"]!=[*old["prior"],old["turn"]]):
        raise ValueError("Expected immediate approved successor context")
    p=previous["packet"]
    if (digest(p)!=previous.get("hash") or p.get("scope")!=scope
        or p.get("context")!=previous_context["hash"] or p.get("world_changed") is not False
        or p.get("publication_allowed") is not False):
        raise ValueError("Stale or changed private plan")
    plan=Plan.model_validate(copy.deepcopy(p["plan"]))
    if not all(isinstance(t,Beat) for t in plan.tasks) or len({t.id for t in plan.tasks})!=len(plan.tasks):
        raise ValueError("Expected original native beat plan")
    sources=_sources(old)
    for t in plan.tasks:
        condition=plan.meta["conditions"][t.id]
        if any(a["id"] not in sources or digest(sources[a["id"]])!=a["hash"]
            for a in condition["anchors"]):
            raise ValueError("Changed prior causal anchor")
    actual={e["id"]:e for e in now["turn"]["packet"]["consequences"]}
    if not isinstance(outcomes,list) or len(outcomes)>len(plan.tasks):
        raise ValueError("Invalid reviewed arc resolutions")
    seen=set()
    for r in outcomes:
        if (not isinstance(r,dict) or set(r)!={"id","status","source_id","source_hash","reason"}
            or r["id"] in seen or r["status"] not in ("completed","skipped")
            or type(r["source_id"]) is not int or r["source_id"] not in actual
            or digest(actual[r["source_id"]])!=r["source_hash"] or not _text(r["reason"],2000)):
            raise ValueError("Arc resolution requires exact newly approved consequence")
        task=plan.get_task(r["id"])
        if task is None or task.status!="pending":
            raise ValueError("Only a pending opportunity can resolve")
        seen.add(task.id)
        if r["status"]=="completed":
            plan.complete_task(task.id)
        else:
            task.status="skipped"
        plan.meta["resolutions"][task.id]=copy.deepcopy(r)
    if new_specs:
        _specs(now,new_specs)
        _make_room(plan,len(new_specs))
        _append(plan,now,new_specs)
    elif new_specs!=[]:
        raise ValueError("Expected new opportunity list")
    plan.status=PlanStatus.completed if plan.all_tasks_done else PlanStatus.planning
    return _seal({"scope":scope,"context":context["hash"],"plan":plan.model_dump(mode="json"),
        "chunks":_chunks(plan,p["max_chunk_size"]),"max_chunk_size":p["max_chunk_size"],
        "reviewer":reviewer,"world_changed":False,"publication_allowed":False})

def store_private(scene,receipt,*,scope):
    """Use original Talemate plan store, on detached private director scene."""
    from talemate.tale_mate import Scene
    from talemate.agents.director.plan.schema import Plan
    from talemate.agents.director.plan.util import save_plan,get_plan
    p=receipt["packet"]
    if (scope!="synthetic" or p.get("scope")!=scope or digest(p)!=receipt.get("hash")
        or p.get("publication_allowed") is not False or not isinstance(scene,Scene)
        or scene.history or scene.shared_context or scene.agent_settings_link or scene.character_data):
        raise ValueError("Expected private detached director plan storage")
    plan=Plan.model_validate(copy.deepcopy(p["plan"]))
    save_plan(scene,plan)
    if get_plan(scene,plan.id).model_dump(mode="json")!=p["plan"]:
        raise ValueError("Native plan store changed")
    return plan.id
