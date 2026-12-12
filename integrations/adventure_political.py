"""Trusted authored political transitions; no separate persisted authority.

The local Adventure storylet runtime owns choices, native facts and
journal. Deep Time's original cap treaties remain in its macro simulation.
"""
from __future__ import annotations

import json
from core.turns import digest

KEYS=("edward_succession","edward_offer","edward_answer","edward_repudiate",
      "edward_treaty_dispatch","edward_treaty_reaction","edward_report_relay")


def _offscreen():
    from integrations import adventure_offscreen
    return adventure_offscreen


def _name(x):
    return isinstance(x,str) and 0<len(x)<=120 and x.strip()==x


def _key(id_):
    return "edward.offscreen.agreement."+id_


def _terms(value,location):
    o=_offscreen()
    if not isinstance(value,dict):
        return False
    common={"id","kind","proposer","recipient","location","expires","terms"}
    kind=value.get("kind")
    extra={"proposer_faction","recipient_faction"} if kind=="treaty" else (
        {"faction","asset","resource","amount"} if kind=="bribe" else None)
    if (extra is None or set(value)!=common|extra or not o._valid_id(value["id"])
        or value["location"]!=location or not _name(value["proposer"])
        or not _name(value["recipient"]) or value["recipient"]==value["proposer"]
        or type(value["expires"]) is not int or value["expires"]<0
        or not isinstance(value["terms"],str) or not 1<=len(value["terms"].strip())<=500):
        return False
    if kind=="treaty":
        return (all(o._valid_id(value[k]) for k in extra)
                and value["proposer_faction"]!=value["recipient_faction"])
    return (all(o._valid_id(value[k]) for k in ("faction","asset","resource"))
            and value["asset"].startswith("road_")
            and type(value["amount"]) is int and 0<value["amount"]<=10**9)


_REPORT_MODES=("accurate","withhold_terms","false_rejection")


def shape(effect,location,beat):
    o=_offscreen()
    key=next(iter(effect))
    if key=="edward_treaty_dispatch":
        from integrations.adventure_transport import _identity
        v=effect[key]
        return (isinstance(v,dict) and set(v)-{"mode"}=={"answer","id","sender","courier","recipient","destination","lifetime"}
                and v.get("mode","accurate") in _REPORT_MODES
                and o._valid_id(v["answer"]) and all(_identity(v[k]) for k in ("id","sender","recipient"))
                and _name(v["courier"]) and o._valid_id(v["destination"])
                and v["destination"]!=location and type(v["lifetime"]) is int
                and 1<=v["lifetime"]<=43200 and "edward-treaty-dispatch" in beat.tags
                and {"npc_present":v["courier"]} in beat.preconditions)
    if key=="edward_report_relay":
        from integrations.adventure_transport import _identity
        v=effect[key]
        return (isinstance(v,dict) and set(v)=={"mission","target"}
                and _identity(v["mission"]) and _name(v["target"])
                and "edward-report-relay" in beat.tags
                and {"npc_present":v["target"]} in beat.preconditions)
    if key=="edward_treaty_reaction":
        from integrations.adventure_transport import _identity
        v=effect[key]
        return (isinstance(v,str) and _identity(v) and "edward-treaty-reaction" in beat.tags)
    if key=="edward_succession":
        v=effect[key]
        return (isinstance(v,list) and len(v)==5
                and o._valid_id(v[0]) and o._valid_id(v[1])
                and v[1].startswith("road_")
                and _name(v[2]) and _name(v[3]) and v[2]!=v[3]
                and isinstance(v[4],str) and v[4].startswith("integration-test-")
                and len(v[4])<=77
                and "edward-reviewed-succession" in beat.tags
                and {"npc_present":v[3]} in beat.preconditions
                and {"fact_is":["edward.offscreen.successor."+v[0]+"."+v[1],v[3]]}
                    in beat.preconditions
                and not any("mandate_is" in c or "control_is" in c for c in beat.preconditions))
    if key=="edward_offer":
        terms=effect[key]
        return (_terms(terms,location) and "edward-local-agreement" in beat.tags
                and {"npc_present":terms["proposer"]} in beat.preconditions
                and {"npc_present":terms["recipient"]} in beat.preconditions)
    if key=="edward_repudiate":
        v=effect[key]
        return (isinstance(v,list) and len(v)==4 and o._valid_id(v[0])
                and _terms(v[1],location) and o._valid_id(v[2])
                and v[3] in (v[1]["proposer"],v[1]["recipient"])
                and "edward-local-agreement" in beat.tags
                and all({"npc_present":v[1][k]} in beat.preconditions for k in ("proposer","recipient")))
    v=effect[key]
    return (isinstance(v,list) and len(v)==3 and o._valid_id(v[0])
            and _terms(v[1],location) and type(v[2]) is bool
            and "edward-local-agreement" in beat.tags
            and {"npc_present":v[1]["proposer"]} in beat.preconditions
            and {"npc_present":v[1]["recipient"]} in beat.preconditions)


def _present(world,actor,location):
    # Warm/Cold is an implementation scheduling tier, not consciousness
    # or absence. Only the decision maker must be live Warm; its passive
    # counterparty may be Cold at the same actual site.
    npc=world.get_npc(actor)
    if (npc is None or npc.name!=actor or npc.tier.value=="dead"
        or npc.location_id!=location or location==world.player_location_id
        or location.startswith("edward_transit_") or world.get_location(location) is None):
        return None
    return npc


def present_asset_actor(world,faction,asset,actor,location):
    npc=_present(world,actor,location)
    fac=world.story.factions.get(faction)
    return bool(npc is not None and npc.faction==faction and fac is not None and asset in fac.assets)


def present_control(world,faction,asset,actor,location):
    if not present_asset_actor(world,faction,asset,actor,location):
        return False
    routes=world._edward_route_binding
    actual={"road_"+a+"_"+b for a,b in routes.routes if a==location}
    return asset in actual and _offscreen()._effective_controller(world,faction,asset)==actor


def _present_mandate(world,faction,asset,actor,location):
    o=_offscreen()
    return (present_asset_actor(world,faction,asset,actor,location)
        and world.to_dict()["world_facts"].get(o._mandate_key(faction,asset))==actor
        and (not asset.startswith("road_") or present_control(world,faction,asset,actor,location)))


def _parties(world,t,location):
    a,b=t["proposer"],t["recipient"]
    if (world.clock_minutes>=t["expires"] or _present(world,a,location) is None
        or _present(world,b,location) is None):
        return False
    if t["kind"]=="treaty":
        return (_present_mandate(world,t["proposer_faction"],"diplomacy",a,location)
                and _present_mandate(world,t["recipient_faction"],"diplomacy",b,location))
    return _present_mandate(world,t["faction"],t["asset"],b,location)


def _offer_receipt(world,offer_id,t,location):
    original=world.story.storylets.get(offer_id)
    if (original is None or world.story.fired.get(offer_id,0)!=1
        or {"edward_offer":t} not in original.effects
        or not any(f["storylet_id"]==offer_id and f["source"]==t["proposer"]
                   for f in world.story.fired_log)):
        return False
    for e in reversed(world.get_narrative_log()):
        if (e["kind"]=="offscreen_resolution" and e["actor"]==t["proposer"]
            and e["location_id"]==location):
            d=json.loads(e["text"])
            if d.get("beat")==offer_id:
                p=d.get("political",{})
                return p.get("kind")=="agreement_offer" and p.get("terms")==t
    return False


def _answer_receipt(world,answer_id,offer_id,t,location):
    original=world.story.storylets.get(answer_id)
    if (original is None or world.story.fired.get(answer_id,0)!=1
        or {"edward_answer":[offer_id,t,True]} not in original.effects
        or not any(f["storylet_id"]==answer_id and f["source"]==t["recipient"]
                   for f in world.story.fired_log)):
        return False
    for e in reversed(world.get_narrative_log()):
        if (e["kind"]=="offscreen_resolution" and e["actor"]==t["recipient"]
            and e["location_id"]==location):
            d=json.loads(e["text"])
            if d.get("beat")==answer_id:
                p=d.get("political",{})
                return (p.get("kind")=="agreement_answer" and p.get("terms")==t
                        and p.get("offer")==offer_id and p.get("accepted") is True)
    return False


def _death_recognized(world,receipt,viewer):
    return any(e["kind"]=="death_notice" and e["actor"]==viewer
        and e["location_id"]==receipt.place
        and json.loads(e["text"]).get("receipt")==receipt.id
        and json.loads(e["text"]).get("deceased")==receipt.actor
        for e in world.get_narrative_log())


def terms_text(t):
    """The actual terms, including structured consideration, not just flavor."""
    if t["kind"]=="bribe":
        return (f"{t['proposer']} offers {t['amount']} {t['resource']} to {t['recipient']}; "
                f"requested favor concerns {t['faction']}/{t['asset']}. {t['terms']}")
    return f"{t['proposer_faction']} and {t['recipient_faction']}: {t['terms']}"


def choice_text(beat,verified_plan=None):
    for effect in beat.effects:
        if "edward_report_relay" in effect and verified_plan and verified_plan.get("kind")=="report_relay":
            return f"{beat.beat} Privately tell {verified_plan['target']} this second-hand claim: {verified_plan['claim']}"
        if "edward_treaty_reaction" in effect and verified_plan and verified_plan.get("kind")=="treaty_reaction":
            return f"{beat.beat} Actual received report (not verified current status): {verified_plan['claim']}"
        if "edward_treaty_dispatch" in effect:
            v=effect["edward_treaty_dispatch"]
            mode=v.get("mode","accurate")
            framing={"accurate":"Report your decision accurately",
                     "withhold_terms":"Report acceptance but withhold its terms",
                     "false_rejection":"Knowingly claim you rejected the agreement you accepted"}[mode]
            return (f"{beat.beat} {framing}; send a sealed letter with {v['courier']} to {v['destination']}. " +
                    (verified_plan["dispatch"]["claim"] if verified_plan else ""))
        if "edward_offer" in effect:
            t=effect["edward_offer"]
            return f"Offer {t['id']} before minute {t['expires']}: {terms_text(t)}"
        if "edward_answer" in effect:
            _,t,accepted=effect["edward_answer"]
            return f"{'Accept' if accepted else 'Decline'} {t['id']} before minute {t['expires']}: {terms_text(t)}"
        if "edward_repudiate" in effect:
            _,t,_,_=effect["edward_repudiate"]
            return f"Repudiate the already signed agreement {t['id']}: {terms_text(t)}"
    return beat.beat


def _verified_treaty_dispatch(world,mission):
    """Match physical custody to an actual completed native dispatch decision."""
    for e in reversed(world.get_narrative_log()):
        if (e["kind"]!="offscreen_resolution" or e["actor"]!=mission.author
            or e["location_id"]!=mission.origin):
            continue
        data=json.loads(e["text"])
        p=data.get("political",{})
        if p.get("kind")!="treaty_dispatch" or p.get("mission_id")!=mission.id:
            continue
        beat_id=data.get("beat")
        original=world.story.storylets.get(beat_id)
        if (original is None or world.story.fired.get(beat_id,0)!=1
            or not any(f["storylet_id"]==beat_id and f["source"]==mission.author
                       for f in world.story.fired_log)):
            return False
        for effect in original.effects:
            v=effect.get("edward_treaty_dispatch")
            if not isinstance(v,dict) or v.get("id")!=mission.id:
                continue
            if (not shape(effect,mission.origin,original)
                or p.get("mode","accurate")!=v.get("mode","accurate")
                or p.get("started")!=mission.started
                or p.get("dispatch")!={"id":mission.id,"sender":mission.sender,
                    "courier":mission.courier,"recipient":mission.recipient,
                    "destination":mission.destination,"lifetime":mission.expires-mission.started,
                    "claim":mission.claim,"evidence":mission.evidence}):
                return False
            # Verify the retained original acceptance too. If the journal
            # has evicted it, do not reconstruct an alleged political fact.
            matches=[x for x in world.get_narrative_log()
                     if x["id"]==p.get("source_event") and x["kind"]=="offscreen_resolution"
                     and x["actor"]==mission.author
                     and json.loads(x["text"]).get("beat")==v["answer"]]
            if len(matches)!=1:
                return False
            # Retained decision is private evidence, never sent to the recipient.
            source_data=json.loads(matches[0]["text"]).get("political",{})
            if source_data.get("kind")!="agreement_answer" or source_data.get("accepted") is not True:
                return False
            expected=_report_payload(matches[0],v.get("mode","accurate"))
            return expected=={"claim":mission.claim,"evidence":mission.evidence}
        return False
    return False


def plan(world,beat,effect,source,location):
    o=_offscreen()
    key=next(iter(effect))
    if o._local_actor(world,source,location) is None:
        return False
    facts=world.to_dict()["world_facts"]
    if key=="edward_treaty_dispatch":
        v=effect[key]
        routes=world._edward_route_binding
        courier=routes.journeys.couriers if routes.journeys else None
        if courier is None or courier._senders.get(v["sender"])!=source:
            return False
        # The author must be the actual decision maker; the authored
        # answer ID is resolved to the retained original journal receipt.
        matches=[e for e in world.get_narrative_log()
                 if e["kind"]=="offscreen_resolution" and e["actor"]==source
                 and json.loads(e["text"]).get("beat")==v["answer"]]
        if len(matches)!=1:
            return False
        try:
            report=review_treaty_report(world,event_id=matches[0]["id"],author=source,scope="synthetic",
                                        mode=v.get("mode","accurate"))
        except ValueError:
            return False
        params={k:x for k,x in v.items() if k not in ("answer","mode")}|report
        if not courier.can_start(**params):
            return False
        return {"kind":"treaty_dispatch","dispatch":params,"source_event":matches[0]["id"],
                "mode":v.get("mode","accurate")}
    if key in ("edward_treaty_reaction","edward_report_relay"):
        routes=world._edward_route_binding
        courier=routes.journeys.couriers if routes.journeys else None
        v=effect[key]
        mid=v if key=="edward_treaty_reaction" else v["mission"]
        mission=courier.mission(mid) if courier else None
        if (mission is None or mission.status!="delivered" or mission.target!=source
            or not _verified_treaty_dispatch(world,mission)):
            return False
        # Verify the actual delivered digest. No message means no
        # opportunity, even if a global world fact says the treaty exists.
        from integrations.adventure_talemate_knowledge import export_received_report
        try:
            r=export_received_report(courier.notices,run_id="integration-test-treaty-reaction",
                recipient=mission.recipient,message_id=mission.receipt,scope="synthetic")["packet"]
        except ValueError:
            return False
        if (r["actor"]!=source or r["report"]["claim"]!=mission.claim
            or r["report"]["evidence"]!=mission.evidence
            or r["report"].get("contact",{}).get("dispatch_id")!=mission.id):
            return False
        if key=="edward_report_relay":
            target=v["target"]
            if target==source or _present(world,target,location) is None:
                return False
            return {"kind":"report_relay","dispatch_id":mission.id,"receipt":mission.receipt,
                    "sender":source,"target":target,"claim":mission.claim,"author":mission.author}
        return {"kind":"treaty_reaction","dispatch_id":mission.id,"receipt":mission.receipt,
                "claim":mission.claim,"evidence":mission.evidence}
    if key=="edward_succession":
        faction,asset,previous,successor,death_id=effect[key]
        routes=world._edward_route_binding
        dead=world.get_npc(previous)
        receipt=routes.physical.death(previous) if routes.physical else None
        local_assets={"road_"+a+"_"+b for a,b in routes.routes if a==location}
        if (source!=successor or asset not in local_assets
            or not o._authority_actor(world,[faction,asset,successor],location,successor)
            or dead is None or dead.tier.value!="dead" or dead.faction!=faction
            or receipt is None or receipt.id!=death_id or receipt.place!=location
            or facts.get("edward.offscreen.death_notice."+death_id)!=successor
            or not _death_recognized(world,receipt,successor)
            or facts.get(o._mandate_key(faction,asset))!=previous
            or o._effective_controller(world,faction,asset)!=previous
            or facts.get("edward.offscreen.successor."+faction+"."+asset)!=successor):
            return False
        return {"kind":"succession","faction":faction,"asset":asset,"before":previous,
                "after":successor,"death_receipt":death_id}
    if key=="edward_offer":
        t=effect[key]
        if (source!=t["proposer"] or not _parties(world,t,location)
            or facts.get(_key(t["id"]))!="open"):
            return False
        return {"kind":"agreement_offer","terms":t,"terms_hash":digest(t)}
    if key=="edward_repudiate":
        offer_id,t,answer_id,actor=effect[key]
        # Offer expiry limits acceptance, not repudiation after signing.
        if (source!=actor or facts.get(_key(t["id"]))!="signed:"+digest(t)
            or not all(_present(world,t[k],location) for k in ("proposer","recipient"))
            or not _offer_receipt(world,offer_id,t,location)
            or not _answer_receipt(world,answer_id,offer_id,t,location)):
            return False
        if t["kind"]=="treaty":
            faction=t["proposer_faction"] if actor==t["proposer"] else t["recipient_faction"]
            if not o.mandate_is(world,[faction,"diplomacy",actor],location,actor):
                return False
        return {"kind":"agreement_repudiation","terms":t,"terms_hash":digest(t),
                "offer":offer_id,"answer":answer_id,"actor":actor}
    offer_id,t,accepted=effect[key]
    if (source!=t["recipient"] or not _parties(world,t,location)
        or facts.get(_key(t["id"]))!="pending:"+digest(t)
        or not _offer_receipt(world,offer_id,t,location)):
        return False
    result={"kind":"agreement_answer","terms":t,"terms_hash":digest(t),
            "offer":offer_id,"accepted":accepted}
    if accepted and t["kind"]=="bribe":
        routes=world._edward_route_binding
        physical=routes.physical
        resources=getattr(world,"_edward_resource_binding",None)
        if physical is None or resources is None or resources._closed:
            return False
        a,b=(physical.personal_holder(n) for n in (t["proposer"],t["recipient"]))
        if (a is None or b is None or a==b
            or a not in resources.ledger.holders() or b not in resources.ledger.holders()):
            return False
        resources._sync()
        if resources.ledger.stock(a,t["resource"])<t["amount"]:
            return False
        result["payment"]={"source":a,"target":b,"resource":t["resource"],"amount":t["amount"]}
    return result


def apply(world,p,beat):
    o=_offscreen()
    if p["kind"]=="treaty_dispatch":
        courier=world._edward_route_binding.journeys.couriers
        m=courier.dispatch(**p["dispatch"])
        if m is None:
            return False
        p["mission_id"]=m.id
        p["started"]=m.started
        return
    if p["kind"] in ("treaty_reaction","report_relay"):
        return  # ordinary scoped fact records the recipient's own choice
    if p["kind"]=="succession":
        world.set_world_fact(o._mandate_key(p["faction"],p["asset"]),p["after"])
        world.set_world_fact(o._control_key(p["faction"],p["asset"]),p["after"])
        return
    t=p["terms"]
    if p["kind"]=="agreement_offer":
        world.set_world_fact(_key(t["id"]),"pending:"+p["terms_hash"])
        return
    if p["kind"]=="agreement_repudiation":
        world.set_world_fact(_key(t["id"]),"repudiated:"+p["terms_hash"])
        return  # do not invent a refund, reciprocal response or automatic war
    payment=p.get("payment")
    if payment:
        resources=world._edward_resource_binding
        stock=resources.ledger
        a,b,r,n=(payment[k] for k in ("source","target","resource","amount"))
        before=[stock.stock(a,r),stock.stock(b,r)]
        reason="agreement:"+t["id"]+":"+beat.id
        moved=resources.apply_resolved({"kind":"transfer",**payment,"evidence":reason})
        if moved!=n:
            raise RuntimeError("Incomplete agreement payment; discard candidate")
        payment.update({"before":before,"after":[stock.stock(a,r),stock.stock(b,r)],
                        "receipt":reason})
    # A signed agreement is a recorded promise, not forced future conduct.
    # Do not change faction standing, route permission, or any other asset.
    state="signed" if p["accepted"] else "declined"
    world.set_world_fact(_key(t["id"]),state+":"+p["terms_hash"])


def local_report(world,actor,result,location):
    """Explicit local addressed speech only; not a private state dump."""
    if not result:
        return None
    data=json.loads(result)
    if "address" in data:
        # General local speech reuses this original directed observation
        # seam. Require the exact new journal receipt, not a model claim
        # supplied independently to the delivery adapter.
        speech=data["address"]
        if (not isinstance(speech,dict) or set(speech)!={"recipient","words"}
            or not isinstance(speech["words"],str) or not 1<=len(speech["words"])<=500
            or speech["recipient"] not in _offscreen().local_interlocutors(world,actor,location)):
            return None
        log=world.get_narrative_log()
        if not log:return None
        entry=log[-1]
        if (entry["kind"]!="offscreen_address" or entry["actor"]!=actor
            or entry["location_id"]!=location or entry["text"]!=result
            or entry["tick"]!=world.tick or entry["clock"]!=world.format_clock()):
            return None
        from integrations.adventure_emotions import DIRECT_SPEECH_TAG
        return speech["recipient"],(f"{DIRECT_SPEECH_TAG} {actor} says directly to you: "+speech["words"]+
            " (Their spoken words, not verification of the claims or your agreement.)")
    p=data.get("political",{})
    kind=p.get("kind")
    if kind=="report_relay":
        if p["sender"]!=actor or _present(world,p["target"],location) is None:
            return None
        return p["target"],(f"{actor} relays a second-hand report attributed to {p['author']} "
                            f"(unverified claim): {p['claim']}")
    if kind not in ("agreement_offer","agreement_answer","agreement_repudiation"):
        return None
    t=p["terms"]
    sender,recipient=(t["proposer"],t["recipient"]) if kind=="agreement_offer" else (
        t["recipient"],t["proposer"])
    if kind=="agreement_repudiation" and p["actor"]==t["proposer"]:
        sender,recipient=t["proposer"],t["recipient"]
    if sender!=actor or _present(world,recipient,location) is None:
        return None
    if kind=="agreement_offer":
        message=f"{sender} proposes: {terms_text(t)} (offer {t['id']}, expires at minute {t['expires']})."
    elif kind=="agreement_repudiation":
        message=f"{sender} repudiates agreement {t['id']}."
    else:
        message=f"{sender} {'accepts' if p['accepted'] else 'declines'} offer {t['id']}."
    return recipient,message


def review_death_notice(sim,*,deceased,viewer,evidence,scope):
    """Trusted local recognized death observation, not automatic succession.

    Co-location alone is insufficient: the caller explicitly establishes
    that this living viewer actually recognized the terminal outcome.
    """
    from examples.adventure.adventure_prefab import AdventureSimulation
    if (scope!="synthetic" or not isinstance(sim,AdventureSimulation)
        or not _name(viewer) or not isinstance(evidence,str)
        or not 1<=len(evidence.strip())<=256):
        raise ValueError("Expected reviewed synthetic death observation")
    world=sim.ledger
    with world.lock:
        routes=getattr(world,"_edward_route_binding",None)
        receipt=routes.physical.death(deceased) if routes and routes.physical else None
        if receipt is None or not _present(world,viewer,receipt.place):
            raise ValueError("No current local reviewed terminal receipt and living viewer")
        key="edward.offscreen.death_notice."+receipt.id
        old=world.to_dict()["world_facts"].get(key)
        if old is not None:
            if old!=viewer or not _death_recognized(world,receipt,viewer):
                raise ValueError("Diagnostic death notice already bound or missing evidence")
            return key
        world.set_world_fact(key,viewer)
        sim.observation_queue.add(viewer,f"You recognized that {deceased} has died.",())
        world.append_narrative_entry(kind="death_notice",actor=viewer,location_id=receipt.place,
            text=json.dumps({"deceased":deceased,"receipt":receipt.id,"evidence":evidence},sort_keys=True))
        return key


def _report_payload(entry,mode):
    """Exact outward wording; no private truth label or omitted terms leak."""
    if mode not in _REPORT_MODES:
        raise ValueError("Unsupported report mode")
    t=json.loads(entry["text"])["political"]["terms"]
    author,loc=entry["actor"],entry["location_id"]
    if mode=="accurate":
        claim=f"{author} reports having accepted agreement {t['id']} at {loc}: {terms_text(t)}."
    elif mode=="withhold_terms":
        claim=f"{author} reports having accepted agreement {t['id']} at {loc}."
    else:
        claim=f"{author} reports having rejected agreement {t['id']} at {loc}."
    return {"claim":claim+" This reports the past decision, not its current status.",
            "evidence":f"native-political:{entry['id']}:{digest(entry)}"}


def review_treaty_report(world,*,event_id,author,scope,mode="accurate"):
    """Derive a historical diplomatic report from a retained native decision.

    Trusted director calls this before using the existing NoticeBinding or
    CourierBinding. It does not dispatch, grant a channel, infer what a
    bystander knows, or assert the agreement is still in force. Only the
    actual living decision maker can be the attributed author. Canonical
    import and generic political rumor generation are not enabled here.
    """
    from examples.adventure.world_ledger import WorldLedger
    if (scope!="synthetic" or not isinstance(world,WorldLedger)
        or type(event_id) is not int or event_id<1 or not _name(author) or mode not in _REPORT_MODES):
        raise ValueError("Expected reviewed synthetic treaty report")
    with world.lock:
        npc=world.get_npc(author)
        if npc is None or npc.name!=author or npc.tier.value=="dead":
            raise ValueError("Living decision maker required")
        found=[e for e in world.get_narrative_log() if e["id"]==event_id]
        if len(found)!=1 or found[0]["kind"]!="offscreen_resolution" or found[0]["actor"]!=author:
            raise ValueError("Exact retained native decision required")
        e=found[0]
        d=json.loads(e["text"])
        p=d.get("political",{})
        t=p.get("terms")
        loc=e["location_id"]
        beat=d.get("beat")
        if (p.get("kind")!="agreement_answer" or p.get("accepted") is not True
            or not _terms(t,loc) or t["kind"]!="treaty" or t["recipient"]!=author
            or p.get("terms_hash")!=digest(t)
            or not _offscreen()._valid_id(beat)
            or not _offscreen()._valid_id(p.get("offer"))
            or not _offer_receipt(world,p["offer"],t,loc)
            or not _answer_receipt(world,beat,p["offer"],t,loc)):
            raise ValueError("No matching accepted bilateral treaty decision")
        return _report_payload(e,mode)
