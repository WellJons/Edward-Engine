"""Reviewed fictional formation aftermath on the original native stock ledger.

This is not a combat predictor, army AI, second inventory or clock.
A trusted director supplies an already resolved fictional consequence,
not a plan of attack. Aggregate personnel exclude individually simulated
characters; their injuries/deaths remain under PhysicalBinding.
"""
from __future__ import annotations

import copy
import re
from core.turns import digest
from integrations.adventure_checkpoint import restore
from integrations.adventure_talemate_checkpoint import native_journal
from integrations.adventure_talemate_scene import _entry

_ID=re.compile(r"[a-z0-9_-]{1,60}")
_STATES=("fit","wounded","missing","dead")
_SUPPLIES=("food","medicine","equipment")


def _seal(p):
    p=copy.deepcopy(p)
    return {"packet":p,"hash":digest(p)}


def stage_aftermath(base,*,source_id,source_hash,formation,faction,losses,spent,
                    reviewer,scope,factory=None):
    """Apply one reviewed aggregate outcome on a disposable native fork.

    All counts must be authored/independently reviewed, not inferred from
    an army's size. No named casualties, automatic recovery, resurrection,
    deployment, territorial conquest or player decision. Source remains
    private; any witness report needs the existing information channels.
    """
    from integrations.adventure_turn_review import model_profile
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    from concordia.contrib.components.game_master.stock_flow_ledger import Recipe
    if (scope!="synthetic" or type(source_id) is not int or source_id<1
        or not isinstance(formation,str) or not _ID.fullmatch(formation)
        or not isinstance(faction,str) or not _ID.fullmatch(faction)
        or not isinstance(reviewer,str) or not 1<=len(reviewer.strip())<=500
        or not isinstance(losses,dict) or set(losses)-{"wounded","missing","dead"}
        or not isinstance(spent,dict) or set(spent)-set(_SUPPLIES)
        or not (losses or spent)
        or any(type(v) is not int or not 1<=v<=10**9 for v in [*losses.values(),*spent.values()])):
        raise ValueError("Explicit reviewed fictional aggregate consequence required")
    p,log=native_journal(base)
    if model_profile(p)!={"mode":"fixture"}:
        raise ValueError("Only fixture world forks are qualified")
    sources=[_entry(e) for e in log if e["id"]==source_id]
    if (len(sources)!=1 or digest(sources[0])!=source_hash
        or sources[0]["kind"] not in ("scene_resolution","npc_resolution","offscreen_resolution")):
        raise ValueError("Exact retained resolved consequence required")
    source=sources[0]
    loc=source["location_id"]
    asset="formation_"+formation
    holder="site:"+loc+":"+asset
    # Global identity prevents double accounting even after a source is
    # relocated or the same reviewed outcome is retried on its descendant.
    key="edward.military.aftermath."+digest({"source":source_id,"formation":formation})
    reason="military-aftermath:"+key.rsplit(".",1)[-1]
    session=restore(copy.deepcopy(base),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim,res,routes,notices,macro=session
        w=sim.ledger
        with w.lock:
            facts=w.to_dict()["world_facts"]
            fac=w.story.factions.get(faction)
            if (source["tick"]!=w.tick or source["clock"]!=w.format_clock()
                or not w.get_location(loc) or loc.startswith("edward_transit_")
                or fac is None or asset not in fac.assets
                or facts.get("edward.military.formation."+formation)!=faction+":"+loc
                or holder not in res.ledger.holders()):
                raise ValueError("Established formation at exact consequence boundary required")
            if key in facts or any(f.reason==reason for f in res.ledger.flows()):
                raise ValueError("Formation consequence already accounted for")
            before={k:res.ledger.stock(holder,"personnel_"+k) for k in _STATES}
            if any(v<0 or int(v)!=v for v in before.values()):
                raise ValueError("Aggregate personnel must be whole individuals")
            inputs={"personnel_fit":sum(losses.values())} if losses else {}
            inputs.update(spent)
            outputs={"personnel_"+k:v for k,v in losses.items()}
            if any(res.ledger.stock(holder,k)<v for k,v in inputs.items()):
                raise ValueError("Reviewed losses or expenditure exceed available formation stock")
            recipe=Recipe("reviewed_formation_aftermath",inputs=inputs,outputs=outputs)
            result=res.apply_resolved({"kind":"produce","holder":holder,"recipe":recipe,
                "batches":1,"evidence":reason})
            after={k:res.ledger.stock(holder,"personnel_"+k) for k in _STATES}
            if result!=1 or sum(before.values())!=sum(after.values()) or not res.ledger.is_conserved():
                raise RuntimeError("Unexpected native stock result; discard fork")
            receipt={"source_id":source_id,"source_hash":source_hash,"formation":formation,
                "faction":faction,"location":loc,"minute":w.clock_minutes,"before":before,
                "after":after,"spent":copy.deepcopy(spent),"reviewer":reviewer,
                "receipt":reason}
            w.set_world_fact(key,digest(receipt))
            # Private journal kind is not a narrator-visible consequence.
            import json
            w.append_narrative_entry(kind="military_review",actor=formation,
                text=json.dumps(receipt,sort_keys=True,ensure_ascii=False),location_id=loc)
        candidate=snapshot(session)
        return _seal({"scope":scope,"base":base["sha256"],"world":candidate,"receipt":receipt,
            "status":"candidate_needs_director_review","publication_allowed":False})
    finally:
        close(session)


def stage_aftermath_report(base,*,receipt_hash,sender,recipient,authorized_sender,
                           minutes,boundary,scope,factory=None):
    """Dispatch a historical reviewed formation record on an existing channel.

    Sender knowledge and authority must be explicitly established by the
    trusted director. Not a global battlefield feed or current troop truth.
    """
    import json
    from integrations.adventure_turn_review import (model_profile,advance_world_step,stage_autonomous)
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    if (scope!="synthetic" or boundary!="continue_world" or sender!=authorized_sender
        or not isinstance(sender,str) or not sender
        or type(minutes) is not int or not 1<=minutes<=1440
        or not isinstance(receipt_hash,str) or not re.fullmatch(r"[a-f0-9]{64}",receipt_hash)):
        raise ValueError("Reviewed sender and world-only time boundary required")
    p,log=native_journal(base)
    if model_profile(p)!={"mode":"fixture"}:
        raise ValueError("Only fixture world forks are qualified")
    records=[json.loads(e["text"]) for e in log if e["kind"]=="military_review"]
    matches=[r for r in records if digest(r)==receipt_hash]
    if len(matches)!=1:
        raise ValueError("Exact retained formation record required")
    r=matches[0]
    key="edward.military.aftermath."+digest({"source":r["source_id"],"formation":r["formation"]})
    dispatch="edward.military.dispatch."+digest({"receipt":receipt_hash,"recipient":recipient})
    session=restore(copy.deepcopy(base),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim,res,_,notice,_=session
        w=sim.ledger
        with w.lock:
            facts=w.to_dict()["world_facts"]
            if facts.get(key)!=receipt_hash or dispatch in facts or not notice.recipient_entity(recipient):
                raise ValueError("Unverified or already dispatched formation report")
            # Verify actual native recipe flows, not a standalone text claim.
            holder="site:"+r["location"]+":formation_"+r["formation"]
            losses={k:r["after"][k]-r["before"][k] for k in _STATES if k!="fit"}
            inputs={k:v for k,v in r["spent"].items()}
            if sum(losses.values()):
                inputs["personnel_fit"]=sum(losses.values())
            outputs={"personnel_"+k:v for k,v in losses.items() if v}
            expected=sorted([("recipe_in",k,v) for k,v in inputs.items()]
                            +[("recipe_out",k,v) for k,v in outputs.items()])
            actual=[f for f in res.ledger.flows() if f.reason==r["receipt"]]
            if (sorted((f.kind,f.resource,f.amount) for f in actual)!=expected
                or any((f.source if f.kind=="recipe_in" else f.target)!=holder for f in actual)):
                raise ValueError("Native formation flow evidence no longer retained")
            claim={"kind":"historical_formation_report","formation":r["formation"],
                "faction":r["faction"],"location":r["location"],"minute":r["minute"],
                "personnel":r["after"],"spent":r["spent"]}
            message=notice.send(sender=sender,recipient=recipient,
                claim=json.dumps(claim,ensure_ascii=False,sort_keys=True),
                evidence="native-formation:"+receipt_hash)
            w.set_world_fact(dispatch,str(message))
        step=advance_world_step(sim,minutes=minutes,scope=scope)
        candidate=stage_autonomous(snapshot(session),base=base,scope=scope)
        return _seal({"scope":scope,"base":base["sha256"],"candidate":candidate,
            "step":step,"dispatch_id":message,"recipient":recipient,
            "status":"candidate_needs_director_review","publication_allowed":False})
    finally:
        close(session)
