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
_MORALE=("steady","strained","shaken","fragmented","rallying")


def formation_report(receipt):
    """Preserve old report shape; include only morale established at the source."""
    claim={"kind":"historical_formation_report","formation":receipt["formation"],
        "faction":receipt["faction"],"location":receipt["location"],"minute":receipt["minute"],
        "personnel":receipt["after"],"spent":receipt["spent"]}
    if "morale_after" in receipt:claim["morale"]=receipt["morale_after"]
    return claim


def _seal(p):
    p=copy.deepcopy(p)
    return {"packet":p,"hash":digest(p)}


def apply_aftermath(world,res,*,source_id,source_hash,formation,faction,losses,spent,
                    reviewer,scope,log=None,morale=None):
    """Apply an established fictional consequence directly to the live fork.

    Same native accounting as the reviewed path. Caller supplies authored
    effects and discards the fork if any unexpected mutation fails.
    """
    from concordia.contrib.components.game_master.stock_flow_ledger import Recipe
    if (scope!="synthetic" or type(source_id) is not int or source_id<1
        or not isinstance(formation,str) or not _ID.fullmatch(formation)
        or not isinstance(faction,str) or not _ID.fullmatch(faction)
        or not isinstance(reviewer,str) or not 1<=len(reviewer.strip())<=500
        or not isinstance(losses,dict) or set(losses)-{"wounded","missing","dead"}
        or not isinstance(spent,dict) or set(spent)-set(_SUPPLIES)
        or not (losses or spent)
        or (morale is not None and morale not in _MORALE)
        or any(type(v) is not int or not 1<=v<=10**9 for v in [*losses.values(),*spent.values()])):
        raise ValueError("Explicit reviewed fictional aggregate consequence required")
    w=world
    if log is None:log=w.get_narrative_log()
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
    with w.lock:
        facts=w.to_dict()["world_facts"]
        fac=w.story.factions.get(faction)
        if (source["tick"]!=w.tick or source["clock"]!=w.format_clock()
            or not w.get_location(loc) or loc.startswith("edward_transit_")
            or fac is None or asset not in fac.assets
            or facts.get("edward.military.formation."+formation)!=faction+":"+loc
            or holder not in res.ledger.holders()):
            raise ValueError("Established formation at exact consequence boundary required")
        if (key in facts or "edward.military.readiness."+key.rsplit(".",1)[-1] in facts
            or any(f.reason==reason for f in res.ledger.flows())):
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
        if morale is not None:
            import json
            state_key="edward.military.condition."+formation
            previous=json.loads(facts[state_key]) if state_key in facts else None
            receipt.update(morale_before=previous["morale"] if previous else None,morale_after=morale)
            w.set_world_fact(state_key,json.dumps({"minute":w.clock_minutes,"morale":morale,
                "receipt_hash":digest(receipt)},sort_keys=True))
        w.set_world_fact(key,digest(receipt))
        # Private journal kind is not a narrator-visible consequence.
        import json
        w.append_narrative_entry(kind="military_review",actor=formation,
            text=json.dumps(receipt,sort_keys=True,ensure_ascii=False),location_id=loc)
    return receipt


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
    p,log=native_journal(base)
    if scope!="synthetic" or model_profile(p)!={"mode":"fixture"}:
        raise ValueError("Only fixture world forks are qualified")
    session=restore(copy.deepcopy(base),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim,res,_,_,_=session
        receipt=apply_aftermath(sim.ledger,res,source_id=source_id,source_hash=source_hash,
            formation=formation,faction=faction,losses=losses,spent=spent,
            reviewer=reviewer,scope=scope,log=log)
        candidate=snapshot(session)
        return _seal({"scope":scope,"base":base["sha256"],"world":candidate,"receipt":receipt,
            "status":"candidate_needs_director_review","publication_allowed":False})
    finally:
        close(session)


def dispatch_formation_report(world,res,notice,*,receipt_hash,sender,recipient,log=None):
    """Send an explicitly authorized historical account on the original channel.

    The caller establishes sender authority; the actual retained receipt
    and ledger flows establish what can be reported. No extra clock step.
    """
    import json
    w=world
    if log is None:log=w.get_narrative_log()
    records=[json.loads(e["text"]) for e in log if e["kind"]=="military_review"]
    matches=[r for r in records if digest(r)==receipt_hash]
    if len(matches)!=1:
        raise ValueError("Exact retained formation record required")
    r=matches[0]
    key="edward.military.aftermath."+digest({"source":r["source_id"],"formation":r["formation"]})
    dispatch="edward.military.dispatch."+digest({"receipt":receipt_hash,"recipient":recipient})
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
        claim=formation_report(r)
        message=notice.send(sender=sender,recipient=recipient,
            claim=json.dumps(claim,ensure_ascii=False,sort_keys=True),
            evidence="native-formation:"+receipt_hash)
        w.set_world_fact(dispatch,str(message))
    return message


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
    session=restore(copy.deepcopy(base),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim,res,_,notice,_=session
        w=sim.ledger
        message=dispatch_formation_report(w,res,notice,receipt_hash=receipt_hash,
            sender=sender,recipient=recipient,log=log)
        step=advance_world_step(sim,minutes=minutes,scope=scope)
        candidate=stage_autonomous(snapshot(session),base=base,scope=scope)
        return _seal({"scope":scope,"base":base["sha256"],"candidate":candidate,
            "step":step,"dispatch_id":message,"recipient":recipient,
            "status":"candidate_needs_director_review","publication_allowed":False})
    finally:
        close(session)


def readiness_shape(value):
    required={"formation","faction","recovered","care_spent","supply_asset","replenished","morale"}
    if not isinstance(value,dict) or set(value)!=required:return False
    def quantities(v,keys):
        return isinstance(v,dict) and not set(v)-set(keys) and all(type(n) is int and 1<=n<=10**9 for n in v.values())
    formation,faction,recovered,care_spent,supply_asset,replenished,morale=(
        value[k] for k in ("formation","faction","recovered","care_spent","supply_asset","replenished","morale"))
    return (all(isinstance(k,str) and _ID.fullmatch(k) for k in (formation,faction))
        and type(recovered) is int and 0<=recovered<=10**9
        and quantities(care_spent,("food","medicine")) and quantities(replenished,_SUPPLIES)
        and bool(recovered)==bool(care_spent)
        and (not recovered or {"food","medicine"}<=set(care_spent))
        and (morale is None or morale in _MORALE)
        and bool(recovered or replenished or morale is not None)
        and ((isinstance(supply_asset,str) and bool(_ID.fullmatch(supply_asset))) if replenished else supply_asset is None))


def readiness_plan(w,res,*,loc,formation,faction,recovered,care_spent,supply_asset,replenished,morale,log,facts):
    """Read the actual existing roster, casualty evidence and local stocks, without mutation."""
    import json
    asset="formation_"+formation
    holder="site:"+loc+":"+asset
    state_key="edward.military.condition."+formation
    fac=w.story.factions.get(faction)
    if (not w.get_location(loc) or loc.startswith("edward_transit_")
        or fac is None or asset not in fac.assets
        or facts.get("edward.military.formation."+formation)!=faction+":"+loc
        or holder not in res.ledger.holders()):
        raise ValueError("Established formation at exact consequence boundary required")
    depot=None
    previous=json.loads(facts[state_key]) if state_key in facts else None
    before={k:res.ledger.stock(holder,"personnel_"+k) for k in _STATES}
    if any(v<0 or int(v)!=v for v in before.values()):
        raise ValueError("Aggregate personnel must be whole individuals")
    if recovered:
        prior=[]
        for e in log:
            if e["kind"]!="military_review":
                continue
            r=json.loads(e["text"])
            if r["formation"]!=formation or r["faction"]!=faction:
                continue
            rk="edward.military.aftermath."+digest({"source":r["source_id"],"formation":formation})
            if facts.get(rk)==digest(r) and r["after"]["wounded"]>r["before"]["wounded"]:
                prior.append(r["minute"])
        if (not prior or max(prior)>=w.clock_minutes
            or (previous and previous["minute"]>=w.clock_minutes)
            or recovered>before["wounded"]):
            raise ValueError("Recovery requires elapsed time and retained casualty evidence")
    if replenished:
        depot="site:"+loc+":"+supply_asset
        if (supply_asset==asset or supply_asset not in fac.assets
            or depot not in res.ledger.holders()
            or any(res.ledger.stock(depot,k)<v for k,v in replenished.items())):
            raise ValueError("Established local faction depot with available supplies required")
    if any(res.ledger.stock(holder,k)+replenished.get(k,0)<v
           for k,v in care_spent.items()):
        raise ValueError("Insufficient supplies for reviewed care")
    return before,previous,depot


def readiness_available(world,value,*,actor,location):
    """An authored recovery choice is offered only to the present formation commander."""
    if not readiness_shape(value):return False
    from integrations.adventure_physical import deceased
    npc=world.get_npc(actor)
    res=getattr(world,"_edward_resource_binding",None)
    if (npc is None or deceased(world,actor) or npc.location_id!=location
        or npc.faction!=value["faction"] or location==world.player_location_id
        or res is None or res._closed):
        return False
    facts=world.to_dict()["world_facts"]
    if facts.get("edward.military.commander."+value["formation"])!=actor:return False
    try:
        readiness_plan(world,res,loc=location,log=world.get_narrative_log(),facts=facts,**value)
    except ValueError:
        return False
    return True


def apply_authored_readiness(world,value,*,source,beat_id):
    return apply_readiness(world,world._edward_resource_binding,source_id=source["id"],
        source_hash=digest(_entry(source)),**value,reviewer="authored native storylet:"+beat_id,scope="synthetic")


def apply_readiness(world,res,*,source_id,source_hash,formation,faction,
                    recovered,care_spent,supply_asset,replenished,morale,reviewer,scope,log=None):
    """Apply the original reviewed recovery and supply accounting to the live fork."""
    import json
    from concordia.contrib.components.game_master.stock_flow_ledger import Recipe
    value={"formation":formation,"faction":faction,"recovered":recovered,"care_spent":care_spent,
        "supply_asset":supply_asset,"replenished":replenished,"morale":morale}
    if (scope!="synthetic" or type(source_id) is not int or source_id<1
        or not isinstance(reviewer,str) or not 1<=len(reviewer.strip())<=500
        or not readiness_shape(value)):
        raise ValueError("Explicit reviewed readiness effects required")
    w=world
    if log is None:log=w.get_narrative_log()
    sources=[_entry(e) for e in log if e["id"]==source_id]
    if (len(sources)!=1 or digest(sources[0])!=source_hash
        or sources[0]["kind"] not in ("scene_resolution","npc_resolution","offscreen_resolution")):
        raise ValueError("Exact retained resolved consequence required")
    source=sources[0]
    loc=source["location_id"]
    asset="formation_"+formation
    holder="site:"+loc+":"+asset
    suffix=digest({"source":source_id,"formation":formation})
    key="edward.military.readiness."+suffix
    reason="military-readiness:"+suffix
    state_key="edward.military.condition."+formation
    with w.lock:
        facts=w.to_dict()["world_facts"]
        fac=w.story.factions.get(faction)
        if (source["tick"]!=w.tick or source["clock"]!=w.format_clock()
            or not w.get_location(loc) or loc.startswith("edward_transit_")
            or fac is None or asset not in fac.assets
            or facts.get("edward.military.formation."+formation)!=faction+":"+loc
            or holder not in res.ledger.holders()):
            raise ValueError("Established formation at exact consequence boundary required")
        if (key in facts or "edward.military.aftermath."+suffix in facts
            or any(f.reason==reason for f in res.ledger.flows())):
            raise ValueError("Formation consequence already accounted for")
        before,previous,depot=readiness_plan(w,res,loc=loc,log=log,facts=facts,**value)
        supplies_before={k:res.ledger.stock(holder,k) for k in _SUPPLIES}
        for k,v in sorted(replenished.items()):
            depot_before=res.ledger.stock(depot,k)
            res.apply_resolved({"kind":"transfer","source":depot,"target":holder,
                "resource":k,"amount":v,"evidence":reason})
            if res.ledger.stock(depot,k)!=depot_before-v:
                raise RuntimeError("Unexpected depot transfer; discard fork")
        if recovered:
            recipe=Recipe("reviewed_formation_recovery",
                inputs={"personnel_wounded":recovered,**care_spent},
                outputs={"personnel_fit":recovered})
            if res.apply_resolved({"kind":"produce","holder":holder,"recipe":recipe,
                "batches":1,"evidence":reason})!=1:
                raise RuntimeError("Unexpected recovery recipe; discard fork")
        after={k:res.ledger.stock(holder,"personnel_"+k) for k in _STATES}
        expected=before|{"fit":before["fit"]+recovered,"wounded":before["wounded"]-recovered}
        if (after!=expected or not res.ledger.is_conserved()
            or any(res.ledger.stock(holder,k)!=supplies_before[k]+replenished.get(k,0)-care_spent.get(k,0)
                   for k in _SUPPLIES)):
            raise RuntimeError("Unexpected readiness balances; discard fork")
        condition=morale if morale is not None else (previous["morale"] if previous else None)
        receipt={"source_id":source_id,"source_hash":source_hash,"formation":formation,
            "faction":faction,"location":loc,"minute":w.clock_minutes,
            "before":before,"after":after,"care_spent":copy.deepcopy(care_spent),
            "replenished":copy.deepcopy(replenished),"supply_asset":supply_asset,
            "morale_before":previous["morale"] if previous else None,"morale_after":condition,
            "reviewer":reviewer,"receipt":reason}
        w.set_world_fact(key,digest(receipt))
        w.set_world_fact(state_key,json.dumps({"minute":w.clock_minutes,"morale":condition,
            "receipt_hash":digest(receipt)},sort_keys=True))
        w.append_narrative_entry(kind="military_readiness_review",actor=formation,
            text=json.dumps(receipt,sort_keys=True,ensure_ascii=False),location_id=loc)
    return receipt


def stage_readiness(base, *, source_id, source_hash, formation, faction,
                    recovered, care_spent, supply_asset, replenished, morale,
                    reviewer, scope, factory=None):
    """Reviewed recovery, local resupply and collective morale on a native fork.

    No inferred recovery rate, recruitment, resurrection, automatic orders
    or global knowledge. Morale is a reviewed collective condition, not
    the emotion of each named NPC. The source must establish local delivery,
    actual completed treatment and the observed morale change as applicable.
    """
    from integrations.adventure_turn_review import model_profile
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory

    p,log=native_journal(base)
    if scope!="synthetic" or model_profile(p)!={"mode":"fixture"}:
        raise ValueError("Only fixture world forks are qualified")
    session=restore(copy.deepcopy(base),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim,res,_,_,_=session
        receipt=apply_readiness(sim.ledger,res,source_id=source_id,source_hash=source_hash,
            formation=formation,faction=faction,recovered=recovered,care_spent=care_spent,
            supply_asset=supply_asset,replenished=replenished,morale=morale,
            reviewer=reviewer,scope=scope,log=log)
        return _seal({"scope":scope,"base":base["sha256"],"world":snapshot(session),
            "receipt":receipt,"status":"candidate_needs_director_review","publication_allowed":False})
    finally:
        close(session)


def commander_opportunities(session,*,selected_actor=None,log=None,facts=None):
    """Existing delivered-report selection, reusable on the already live fork.

    Does not restore, advance time, call a model or transmit private stock.
    selected_actor restricts discovery to the native scheduler's own choice.
    """
    import json
    from integrations.adventure_physical import deceased
    sim,_,_,notice,_=session
    w=sim.ledger
    # Cheap absence test before obtaining the retained narrative journal.
    if selected_actor is not None and selected_actor not in notice._recipient_entities.values():
        return []
    with w.lock:
        if facts is None:facts=w.to_dict()["world_facts"]
        if not any(k.startswith("edward.military.commander.") for k in facts):
            return []
        if log is None:log=w.get_narrative_log()
        options=[]
        # Match only actual delivered historical reports to an
        # established assigned NPC, not globally known journal data.
        receipts={digest(r):r for e in log if e["kind"]=="military_review"
            for r in [json.loads(e["text"])]}
        for recipient,actor in sorted(notice._recipient_entities.items()):
            if selected_actor is not None and actor!=selected_actor:continue
            npc=w.get_npc(actor)
            if (actor==w.player_name or npc is None or deceased(w,actor)
                or npc.tier.value not in ("hot","warm")
                or npc.location_id.startswith("edward_transit_")
                or (npc.tier.value=="hot")!=(npc.location_id==w.player_location_id)
                or sim.roster.get_live_entity(actor) is None):
                continue
            for line in notice.received(recipient).splitlines():
                if not line.startswith("- "):
                    continue
                report=json.loads(line[2:])
                evidence=report.get("evidence","")
                if not re.fullmatch(r"native-formation:[a-f0-9]{64}",evidence):
                    continue
                h=evidence.split(":")[1]
                r=receipts.get(h)
                if not r:
                    continue
                formation=r["formation"]
                dispatch="edward.military.dispatch."+digest({"receipt":h,"recipient":recipient})
                used="edward.military.initiative."+digest({"formation":formation,"receipt":h,"actor":actor})
                key="edward.military.aftermath."+digest({"source":r["source_id"],"formation":formation})
                expected=formation_report(r)
                try:
                    actual=json.loads(report["claim"])
                except (ValueError,TypeError):
                    continue
                if (actual==expected and facts.get("edward.military.commander."+formation)==actor
                    and facts.get(dispatch)==str(report["message_id"])
                    and facts.get(key)==h and used not in facts):
                    options.append({"formation":formation,"recipient":recipient,"message_id":report["message_id"]})
                    break
        return options


def prepare_commander_report(session,*,formation,recipient,message_id,run_id,scope,log=None):
    """Queue one established report to its commander on the current fork.

    Shared by the reviewed diagnostic route and ordinary synthetic story
    initiative. The returned actor still needs their original native turn.
    """
    import json
    from integrations.adventure_talemate_knowledge import export_received_report
    if scope!="synthetic":raise ValueError("Synthetic command initiative required")
    sim,_,_,notice,_=session
    w=sim.ledger
    if log is None:log=w.get_narrative_log()
    with w.lock:
        facts=w.to_dict()["world_facts"]
        report=export_received_report(notice,run_id=run_id,recipient=recipient,
            message_id=message_id,scope=scope)["packet"]
        actor=report["actor"]
        r=report["report"]
        if (facts.get("edward.military.commander."+formation)!=actor
            or actor==w.player_name or not w.get_npc(actor)):
            raise ValueError("Established world-controlled formation commander required")
        evidence=r["evidence"]
        if not isinstance(evidence,str) or not re.fullmatch(r"native-formation:[a-f0-9]{64}",evidence):
            raise ValueError("Actual native historical formation report required")
        receipt_hash=evidence.split(":")[1]
        dispatch="edward.military.dispatch."+digest({"receipt":receipt_hash,"recipient":recipient})
        if facts.get(dispatch)!=str(message_id):
            raise ValueError("Report lacks matching verified dispatch")
        records=[json.loads(e["text"]) for e in log if e["kind"]=="military_review"]
        records=[x for x in records if digest(x)==receipt_hash and x["formation"]==formation]
        if len(records)!=1:
            raise ValueError("Exact retained formation record required")
        rec=records[0]
        key="edward.military.aftermath."+digest({"source":rec["source_id"],"formation":formation})
        if facts.get(key)!=receipt_hash:
            raise ValueError("Formation review no longer established")
        expected=formation_report(rec)
        if json.loads(r["claim"])!=expected:
            raise ValueError("Historical report content differs from verified dispatch")
        used="edward.military.initiative."+digest({"formation":formation,"receipt":receipt_hash,"actor":actor})
        if used in facts:
            raise ValueError("Commander already considered this report")
        # Keep the actual received claim salient in the NPC's existing
        # associative memory, without upgrading it to eyewitness truth.
        from integrations.adventure_emotions import SALIENT_TAG
        message=(f"{SALIENT_TAG} received report; attributed to {r['from']}; "
                 f"sent at world minute {r['sent_minute']}; historical claim, "
                 f"not personally witnessed or independently verified: {r['claim']}")
        sim.observation_queue.add(actor,message,())
        w.set_world_fact(used,str(message_id))
    return actor,receipt_hash


def prepare_selected_commander(session,actor):
    """Use only the first eligible delivered report for an already chosen NPC."""
    options=commander_opportunities(session,selected_actor=actor)
    if not options:return False
    actual,_=prepare_commander_report(session,**options[0],
        run_id="integration-test-story-commander",scope="synthetic")
    if actual!=actor:raise ValueError("Commander identity changed")
    return True


def stage_commander_initiative(base, *, formation, recipient, message_id,
                               run_id, boundary, scope, factory=None):
    """Let an assigned native NPC react to a report actually received.

    The native actor and resolver own the decision; the host selects neither
    its content nor its outcome. No hidden current military stock is passed
    to the actor. Only a reviewed candidate results, not an executed order.
    """
    import json
    from integrations.adventure_talemate_knowledge import export_received_report
    from integrations.adventure_turn_review import model_profile,advance_world_step,stage_autonomous
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    if (scope!="synthetic" or boundary!="continue_world"
        or not isinstance(formation,str) or not _ID.fullmatch(formation)):
        raise ValueError("Synthetic world-only command initiative required")
    p,log=native_journal(base)
    if model_profile(p)!={"mode":"fixture"}:
        raise ValueError("Only fixture world forks are qualified")
    session=restore(copy.deepcopy(base),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim,_,_,notice,_=session
        w=sim.ledger
        actor,receipt_hash=prepare_commander_report(session,formation=formation,
            recipient=recipient,message_id=message_id,run_id=run_id,scope=scope,log=log)
        step=advance_world_step(sim,actor=actor,military_initiative=True,scope=scope)
        candidate=stage_autonomous(snapshot(session),base=base,scope=scope)
        return _seal({"scope":scope,"base":base["sha256"],"candidate":candidate,"step":step,
            "actor":actor,"report_hash":receipt_hash,"status":"candidate_needs_director_review",
            "publication_allowed":False})
    finally:
        close(session)


def battle_shape(value):
    """Two distinct authored fictional formation consequences; no model counts."""
    if not isinstance(value,(list,tuple)) or len(value)!=2:return False
    required={"formation","faction","losses","spent"}
    for side in value:
        if (not isinstance(side,dict) or not required<=set(side) or set(side)-required-{"morale","requires_morale"}
            or ("morale" in side and side["morale"] not in _MORALE)
            or ("requires_morale" in side and (not isinstance(side["requires_morale"],(list,tuple))
                or not side["requires_morale"] or any(x not in _MORALE for x in side["requires_morale"])))
            or any(not isinstance(side[k],str) or not _ID.fullmatch(side[k]) for k in ("formation","faction"))
            or not isinstance(side["losses"],dict) or set(side["losses"])-{"wounded","missing","dead"}
            or not isinstance(side["spent"],dict) or set(side["spent"])-set(_SUPPLIES)
            or not (side["losses"] or side["spent"])
            or any(type(v) is not int or not 1<=v<=10**9
                   for v in [*side["losses"].values(),*side["spent"].values()])):
            return False
    return (value[0]["formation"]!=value[1]["formation"]
        and value[0]["faction"]!=value[1]["faction"])


def battle_available(world,value,*,actor,location):
    """An authored clash may resolve only with actual local formations and stock."""
    if not battle_shape(value):return False
    npc=world.get_npc(actor)
    from integrations.adventure_physical import deceased
    res=getattr(world,"_edward_resource_binding",None)
    if (npc is None or deceased(world,actor) or npc.location_id!=location
        or res is None or res._closed or location==world.player_location_id):
        return False
    facts=world.to_dict()["world_facts"]
    if not any(npc.faction==side["faction"] and
        facts.get("edward.military.commander."+side["formation"])==actor for side in value):
        return False
    for side in value:
        formation,faction=side["formation"],side["faction"]
        asset="formation_"+formation
        holder="site:"+location+":"+asset
        fac=world.story.factions.get(faction)
        if (fac is None or asset not in fac.assets
            or facts.get("edward.military.formation."+formation)!=faction+":"+location
            or holder not in res.ledger.holders()):
            return False
        if "requires_morale" in side:
            import json
            raw=facts.get("edward.military.condition."+formation)
            if raw is None or json.loads(raw)["morale"] not in side["requires_morale"]:return False
        stock=res.ledger
        fit=stock.stock(holder,"personnel_fit")
        if (fit<=0 or sum(side["losses"].values())>fit
            or any(stock.stock(holder,k)<v for k,v in side["spent"].items())):
            return False
    return True


def apply_authored_battle(world,value,*,source,beat_id):
    """One already chosen encounter, both sides accounted on the same fork."""
    res=world._edward_resource_binding
    if not battle_available(world,value,actor=source["actor"],location=source["location_id"]):
        raise ValueError("Authored fictional battle is no longer available")
    log=world.get_narrative_log()
    return [apply_aftermath(world,res,source_id=source["id"],source_hash=digest(_entry(source)),
        **{k:v for k,v in side.items() if k!="requires_morale"},
        reviewer="authored native storylet:"+beat_id,scope="synthetic",log=log)
        for side in value]


def remember_own_formation_resolution(sim,*,actor,after_id):
    """Directed memory of the commander's own resolved authored operation.

    No enemy stock, global journal, new personality judgment or unseen
    outcome. Only the actor who actually executed the local command receives
    their own formation's established account on the original observation
    queue. No separate model call or memory store.
    """
    import json
    from integrations.adventure_emotions import SALIENT_TAG
    w=sim.ledger
    with w.lock:
        facts=w.to_dict()["world_facts"]
        if actor not in [v for k,v in facts.items() if k.startswith("edward.military.commander.")]:
            return 0
        log=[e for e in w.get_narrative_log() if e["id"]>after_id]
        sources={e["id"]:e for e in log if e["kind"]=="offscreen_resolution" and e["actor"]==actor}
        if not sources:return 0
        count=0
        for e in log:
            if e["kind"] not in ("military_review","military_readiness_review","military_travel_review"):
                continue
            r=json.loads(e["text"])
            source=sources.get(r["source_id"])
            if (source is None or digest(_entry(source))!=r["source_hash"]
                or facts.get("edward.military.commander."+r["formation"])!=actor
                or not r["reviewer"].startswith("authored native storylet:")):
                continue
            if e["kind"]=="military_travel_review":
                account={"formation":r["formation"],"origin":r["origin"],"destination":r["destination"],
                    "started":r["started"],"status":"departed"}
            elif e["kind"]=="military_readiness_review":
                account={"formation":r["formation"],"personnel":r["after"],
                    "care_spent":r["care_spent"],"replenished":r["replenished"],"morale":r["morale_after"]}
            else:
                account=formation_report(r)
            sim.observation_queue.add(actor,
                f"{SALIENT_TAG} own completed fictional military operation at {e['clock']}: "
                +json.dumps(account,ensure_ascii=False,sort_keys=True),())
            count+=1
        return count


def report_shape(value):
    from integrations.adventure_transport import _identity
    return (isinstance(value,dict) and set(value)=={"formation","battle","sender","recipient"}
        and all(isinstance(value[k],str) and _ID.fullmatch(value[k]) for k in ("formation","battle"))
        and _identity(value["sender"]) and _identity(value["recipient"]) and value["sender"]!=value["recipient"])


def authored_report_receipt(world,value,*,actor,location):
    """Find an actual own operation and an explicitly authored report channel."""
    import json
    from integrations.adventure_physical import deceased
    if not report_shape(value):return None
    notice=getattr(world,"_edward_notice_binding",None)
    npc=world.get_npc(actor)
    if (notice is None or notice._closed or npc is None or deceased(world,actor)
        or npc.location_id!=location or location==world.player_location_id):
        return None
    channel=notice._channels.get((value["sender"],value["recipient"]))
    if channel is None or channel.mode!="abstract" or not notice.recipient_entity(value["recipient"]):
        return None
    facts=world.to_dict()["world_facts"]
    if facts.get("edward.military.commander."+value["formation"])!=actor:return None
    log=world.get_narrative_log()
    sources={e["id"]:e for e in log if e["kind"]=="offscreen_resolution" and e["actor"]==actor}
    for e in reversed(log):
        if e["kind"]!="military_review" or e["actor"]!=value["formation"]:continue
        r=json.loads(e["text"])
        source=sources.get(r["source_id"])
        if (source is None or digest(_entry(source))!=r["source_hash"]
            or r["faction"]!=npc.faction or r["reviewer"]!="authored native storylet:"+value["battle"]
            or json.loads(source["text"]).get("beat")!=value["battle"]):
            continue
        h=digest(r)
        key="edward.military.aftermath."+digest({"source":r["source_id"],"formation":r["formation"]})
        dispatch="edward.military.dispatch."+digest({"receipt":h,"recipient":value["recipient"]})
        if facts.get(key)==h and dispatch not in facts:return h
    return None


def apply_authored_report(world,value,*,source,beat_id):
    h=authored_report_receipt(world,value,actor=source["actor"],location=source["location_id"])
    if h is None:raise ValueError("Own historical formation report no longer available")
    return dispatch_formation_report(world,world._edward_resource_binding,world._edward_notice_binding,
        receipt_hash=h,sender=value["sender"],recipient=value["recipient"])
