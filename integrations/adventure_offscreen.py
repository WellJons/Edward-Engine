"""Guard the existing Warm NPC decision and native storylet outcome seam.

Only reviewed authored, actor/locality-specific fact transitions can be
committed as a structured warm candidate. Other free-form NPC intentions
remain private proposals, not physical effects, rumors or target knowledge.
The native world and story director own all state; no extra scheduler.
"""
from __future__ import annotations

import json
import re
from integrations import adventure_political as political_rules
from collections.abc import Mapping

_ID=re.compile(r"[a-z0-9_-]{1,60}")
_FACT=re.compile(r"edward[.]offscreen[.][a-z0-9_.-]{1,80}")


def _local_actor(world,name,location):
    npc=world.get_npc(name)
    if (npc is None or npc.name!=name or npc.tier.value!="warm"
        or npc.location_id!=location or location==world.player_location_id
        or location.startswith("edward_transit_") or world.get_location(location) is None):
        return None
    return npc


def _allowed(beat,npc):
    """Trusted authored native Storylet, not arbitrary model-supplied effects."""
    if (beat.trigger!="warm" or not beat.once or "edward-offscreen" not in beat.tags
        or not _ID.fullmatch(beat.id) or not beat.effects or len(beat.effects)>8
        or {"npc_present":npc.name} not in beat.preconditions
        or {"location_is":npc.location_id} not in beat.preconditions):
        return False
    return _fact_transitions(beat,npc.location_id) and all(
        next(iter(c)) in ("location_is","npc_present","npc_absent","npc_tier",
            "fact_is","fired_count_lt","clock_minute_gte","clock_minute_lt",
            "stock_at_least","stock_below","shipment_delivered","mandate_is","control_is") for c in beat.preconditions)


def _fact_transitions(beat,location):
    expected={}
    for condition in beat.preconditions:
        if not isinstance(condition,Mapping) or len(condition)!=1:
            return False
        if set(condition)=={"fact_is"}:
            pair=condition["fact_is"]
            if isinstance(pair,(list,tuple)) and len(pair)==2 and all(isinstance(s,str) for s in pair):
                if pair[0] in expected:
                    return False
                expected[pair[0]]=pair[1]
    changed=set()
    transfers=0
    political=0
    military=0
    for effect in beat.effects:
        if not isinstance(effect,Mapping) or len(effect)!=1:
            return False
        if any(k in effect for k in ("edward_battle","edward_readiness","edward_departure","edward_report")):
            from integrations.adventure_military import battle_shape,readiness_shape,report_shape
            military+=1
            key=next(iter(effect))
            from integrations.adventure_formation_travel import departure_shape
            tag,shape={"edward_battle":("edward-battle",battle_shape),
                "edward_readiness":("edward-readiness",readiness_shape),
                "edward_departure":("edward-departure",departure_shape),
                "edward_report":("edward-report",report_shape)}[key]
            if military>1 or beat.trigger!="warm" or tag not in beat.tags or not shape(effect[key]):
                return False
            continue
        if "edward_transfer" in effect or "edward_ship" in effect:
            transfers+=1
            if transfers>1:
                return False
            if "edward_transfer" in effect:
                if not _transfer_shape(effect["edward_transfer"],location):
                    return False
            elif not _ship_shape(effect["edward_ship"]):
                return False
            continue
        if any(k in effect for k in ("edward_road_order","edward_diplomatic_stance","edward_control_handover","edward_control_displacement",*political_rules.KEYS)):
            political+=1
            if political>1 or beat.trigger!="warm":
                return False
            if not _political_shape(effect,location,beat):
                return False
            continue
        if set(effect)!={"set_fact"}:
            return False
        pair=effect["set_fact"]
        if (not isinstance(pair,(list,tuple)) or len(pair)!=2
            or not all(isinstance(s,str) and s.strip()==s and 0<len(s)<=120 for s in pair)
            or not _FACT.fullmatch(pair[0]) or pair[0].startswith(("edward.offscreen.mandate.","edward.offscreen.control.","edward.offscreen.successor.","edward.offscreen.agreement.","edward.offscreen.death_notice.","edward.military.","edward.psychology.","edward.civilian.","edward.successor."))
            or pair[0] not in expected
            or pair[0] in changed or pair[1]==expected[pair[0]]):
            return False
        if pair[0].startswith("edward.offscreen.willing.") and not _claim_shape(beat,pair,location):
            return False
        changed.add(pair[0])
    return bool(changed) and not (political and transfers) and not (military and (political or transfers))


def _mandate_key(faction,asset):
    return "edward.offscreen.mandate."+faction+"."+asset


def _valid_id(s):
    return isinstance(s,str) and bool(_ID.fullmatch(s))


def _control_key(faction,asset):
    return "edward.offscreen.control."+faction+"."+asset


def _willing_key(faction,asset):
    return "edward.offscreen.willing."+faction+"."+asset


def _effective_controller(world,faction,asset):
    facts=world.to_dict()["world_facts"]
    return facts.get(_control_key(faction,asset),facts.get(_mandate_key(faction,asset)))


def _authority_actor(world,value,location,npc_name):
    if (not isinstance(value,(list,tuple)) or len(value)!=3
        or not _valid_id(value[0]) or not _valid_id(value[1])
        or not isinstance(value[2],str) or not value[2].strip()
        or len(value[2])>120 or value[2]!=npc_name):
        return False
    faction,asset,actor=value
    npc=_local_actor(world,actor,location)
    fac=world.story.factions.get(faction)
    return bool(npc is not None and npc.faction==faction and fac is not None
                and asset in fac.assets)


def mandate_is(world,value,location,npc_name):
    # A title is not enough to issue a physical order after loss of control.
    if not _authority_actor(world,value,location,npc_name):
        return False
    faction,asset,actor=value
    return (world.to_dict()["world_facts"].get(_mandate_key(faction,asset))==actor
            and (not asset.startswith("road_")
                 or control_is(world,value,location,npc_name)))


def control_is(world,value,location,npc_name):
    if not _authority_actor(world,value,location,npc_name):
        return False
    faction,asset,actor=value
    routes=getattr(world,"_edward_route_binding",None)
    local_assets={"road_"+a+"_"+b for a,b in routes.routes if a==location} if routes else set()
    return asset in local_assets and _effective_controller(world,faction,asset)==actor


def _claim_shape(beat,pair,location):
    suffix=pair[0].removeprefix("edward.offscreen.willing.").split(".")
    return (len(suffix)==2 and all(_valid_id(x) for x in suffix)
        and suffix[1].startswith("road_") and beat.trigger=="warm" and beat.once
        and "edward-accept-control" in beat.tags
        and beat.effects==[{"set_fact":list(pair)}]
        and {"npc_present":pair[1]} in beat.preconditions
        and {"location_is":location} in beat.preconditions
        and {"fact_is":[pair[0],"open"]} in beat.preconditions)


def _claim_receipt(world,beat_id,faction,asset,claimant,location):
    """Independent, completed, local acceptance by the proposed successor."""
    beat=world.story.storylets.get(beat_id)
    key=_willing_key(faction,asset)
    if (beat is None or beat.trigger!="warm" or not beat.once
        or "edward-accept-control" not in beat.tags
        or {"npc_present":claimant} not in beat.preconditions
        or {"location_is":location} not in beat.preconditions
        or beat.effects!=[{"set_fact":[key,claimant]}]
        or world.story.fired.get(beat_id,0)!=1
        or world.to_dict()["world_facts"].get(key)!=claimant):
        return False
    if not any(f["storylet_id"]==beat_id and f["source"]==claimant
               for f in world.story.fired_log):
        return False
    # The receipt is private native journal evidence. Missing/evicted
    # evidence fails closed. Authored text alone cannot confer control.
    for entry in reversed(world.get_narrative_log()):
        if (entry["kind"]!="offscreen_resolution" or entry["actor"]!=claimant
            or entry["location_id"]!=location):
            continue
        data=json.loads(entry["text"])
        if data.get("beat")==beat_id:
            return any(x["fact"]==key and x["after"]==claimant for x in data["changes"])
    return False


def _political_shape(effect,location,beat):
    if next(iter(effect)) in political_rules.KEYS:
        return political_rules.shape(effect,location,beat)
    if "edward_control_displacement" in effect:
        value=effect["edward_control_displacement"]
        if (not isinstance(value,(list,tuple)) or len(value)!=6
            or not _valid_id(value[0]) or not _valid_id(value[1])
            or not value[1].startswith("road_")
            or any(not isinstance(x,str) or not x.strip() or len(x)>120 for x in value[2:4])
            or value[2]==value[3]
            or any(not isinstance(x,str) or not x.startswith("integration-test-")
                   or len(x)>120 for x in value[4:])):
            return False
        return ("edward-reviewed-displacement" in beat.tags
                and all({"npc_present":name} in beat.preconditions for name in value[2:4])
                and not any("mandate_is" in c or "control_is" in c for c in beat.preconditions))
    if "edward_control_handover" in effect:
        value=effect["edward_control_handover"]
        if (not isinstance(value,(list,tuple)) or len(value)!=6
            or not _valid_id(value[0]) or not _valid_id(value[1])
            or not value[1].startswith("road_")
            or any(not isinstance(x,str) or not x.strip() or len(x)>120 for x in value[2:4])
            or value[2]==value[3] or not _valid_id(value[4])
            or value[5] not in ("control","lawful")):
            return False
        faction,asset,incumbent,claimant,_,mode=value
        auth="mandate_is" if mode=="lawful" else "control_is"
        conditions=[c for c in beat.preconditions if "mandate_is" in c or "control_is" in c]
        return (conditions==[{auth:[faction,asset,incumbent]}]
                and {"npc_present":incumbent} in beat.preconditions
                and {"npc_present":claimant} in beat.preconditions)
    if "edward_road_order" in effect:
        value=effect["edward_road_order"]
        if (not isinstance(value,(list,tuple)) or len(value)!=5
            or not all(_valid_id(x) for x in value[:3])
            or value[1]!=location or value[2]==location
            or type(value[3]) is not bool or type(value[4]) is not bool
            or value[3]==value[4]):
            return False
        faction,origin,target,_,_=value
        asset="road_"+origin+"_"+target
    else:
        value=effect["edward_diplomatic_stance"]
        if (not isinstance(value,(list,tuple)) or len(value)!=5
            or not _valid_id(value[0]) or not _valid_id(value[1])
            or value[0]==value[1] or type(value[2]) is not int
            or type(value[3]) is not int or not -5<=value[2]<=5
            or not -5<=value[3]<=5 or value[2]==value[3]
            or not isinstance(value[4],str) or not value[4].strip()
            or len(value[4])>200):
            return False
        faction=value[0]
        asset="diplomacy"
    keys=("mandate_is","control_is") if "edward_road_order" in effect else ("mandate_is",)
    mandates=[c[k] for c in beat.preconditions for k in keys if k in c]
    return (sum("mandate_is" in c or "control_is" in c for c in beat.preconditions)==1
        and len(mandates)==1 and isinstance(mandates[0],(list,tuple))
        and len(mandates[0])==3 and list(mandates[0][:2])==[faction,asset]
        and {"npc_present":mandates[0][2]} in beat.preconditions)


def _political_plan(world,beat,source,location):
    effects=[e for e in beat.effects
        if any(k in e for k in ("edward_road_order","edward_diplomatic_stance","edward_control_handover","edward_control_displacement",*political_rules.KEYS))]
    if not effects:
        return None
    effect=effects[0]
    if next(iter(effect)) in political_rules.KEYS:
        return political_rules.plan(world,beat,effect,source,location)
    if "edward_control_displacement" in effect:
        faction,asset,incumbent,claimant,incoming,injury=effect["edward_control_displacement"]
        if (source!=claimant or not _authority_actor(world,[faction,asset,claimant],location,claimant)
            or not political_rules.present_control(world,faction,asset,incumbent,location)):
            return False
        physical=world._edward_route_binding.physical
        receipt=physical.displacement_evidence(incoming=incoming,injury=injury,
            claimant=claimant,incumbent=incumbent,location=location) if physical else None
        title=world.to_dict()["world_facts"].get(_mandate_key(faction,asset))
        if receipt is None or not title:
            return False
        return {"kind":"control_displacement","faction":faction,"asset":asset,
                "mode":"contested","before":incumbent,"after":claimant,
                "title_before":title,"title_after":title,"physical_receipt":receipt}
    auth=next((k,c[k]) for c in beat.preconditions for k in ("mandate_is","control_is") if k in c)
    if not (mandate_is if auth[0]=="mandate_is" else control_is)(world,auth[1],location,source):
        return False
    if "edward_control_handover" in effect:
        faction,asset,incumbent,claimant,claim_beat,mode=effect["edward_control_handover"]
        if (incumbent!=source or not political_rules.present_asset_actor(world,faction,asset,claimant,location)
            or not _claim_receipt(world,claim_beat,faction,asset,claimant,location)):
            return False
        title=world.to_dict()["world_facts"].get(_mandate_key(faction,asset))
        if not title or (mode=="lawful" and title!=incumbent):
            return False
        return {"kind":"control_handover","faction":faction,"asset":asset,
                "mode":mode,"before":incumbent,"after":claimant,
                "title_before":title,"title_after":claimant if mode=="lawful" else title,
                "claim_receipt":claim_beat}
    if "edward_road_order" in effect:
        faction,origin,target,before,after=effect["edward_road_order"]
        routes=getattr(world,"_edward_route_binding",None)
        route=routes.routes.get((origin,target)) if routes else None
        if route is None or route.open!=before:
            return False
        return {"kind":"road_order","faction":faction,"origin":origin,
                "destination":target,"before":before,"after":after}
    faction,target,before,after,reason=effect["edward_diplomatic_stance"]
    fac=world.story.factions.get(faction)
    other=world.story.factions.get(target)
    if (fac is None or other is None or fac.standing.get(target)!=before
        or faction not in other.standing):
        # Native relation lookup falls back to the reverse direction if
        # one side is missing. Require both independently established.
        return False
    return {"kind":"diplomatic_stance","faction":faction,"target":target,
            "before":before,"after":after,"reason":reason}


def _apply_political(world,plan,beat):
    if plan["kind"] in ("succession","agreement_offer","agreement_answer","agreement_repudiation",
                        "treaty_dispatch","treaty_reaction","report_relay"):
        return political_rules.apply(world,plan,beat)
    if plan["kind"] in ("control_handover","control_displacement"):
        faction,asset=plan["faction"],plan["asset"]
        world.set_world_fact(_control_key(faction,asset),plan["after"])
        if plan["mode"]=="lawful":
            world.set_world_fact(_mandate_key(faction,asset),plan["after"])
        if plan["kind"]=="control_handover":
            world.set_world_fact(_willing_key(faction,asset),"consumed")
    elif plan["kind"]=="road_order":
        world._edward_route_binding.set_open(plan["origin"],plan["destination"],plan["after"])
    else:
        # Native shift_inter_faction is reciprocal and may trigger an
        # implicit war. Keep a unilateral decision in native faction
        # fields, not another political ledger or an invented reaction.
        fac=world.story.factions[plan["faction"]]
        fac.standing[plan["target"]]=plan["after"]
        fac.relations[plan["target"]]=plan["reason"]
        fac.recent_actions.append(f"[tick {world.tick}] "+plan["reason"])
        fac.recent_actions[:]=fac.recent_actions[-8:]


def _holder(value,location):
    prefix='site:'+location+':'
    return isinstance(value,str) and value.startswith(prefix) and bool(_ID.fullmatch(value[len(prefix):]))


def _transfer_shape(value,location):
    return (isinstance(value,(list,tuple)) and len(value)==4
        and _holder(value[0],location) and _holder(value[1],location)
        and value[0]!=value[1] and isinstance(value[2],str) and bool(_ID.fullmatch(value[2]))
        and type(value[3]) is int and 0<value[3]<=10**9)


def _ship_shape(value):
    return (isinstance(value,(tuple,list)) and len(value)==2
            and isinstance(value[0],str) and bool(_ID.fullmatch(value[0]))
            and type(value[1]) is int and 0<value[1]<=10**9)


def _shipment_link(world,resources,name,location):
    """Existing native link must correspond to an authored directed route."""
    import math
    link=next((x for x in resources.ledger.links() if x.name==name),None)
    if link is None or not _holder(link.source,location):
        return None
    target=link.target.split(":")
    if len(target)!=3 or target[0]!="site" or not _holder(link.target,target[1]):
        return None
    routes=getattr(world,"_edward_route_binding",None)
    route=routes.routes.get((location,target[1])) if routes is not None else None
    if (route is None or type(link.latency) is not int or link.latency<=0
        or not math.isfinite(link.capacity) or link.capacity<=0
        or not isinstance(link.resource,str) or not _ID.fullmatch(link.resource)
        or link.source not in resources.ledger.holders()
        or link.target not in resources.ledger.holders()):
        return None
    return link,route


def shipment_delivered(world,value,location):
    """Receipt for the particular native shipment, not just stock at destination."""
    if (not isinstance(value,(list,tuple)) or len(value)!=3
        or not isinstance(value[0],str) or not _ID.fullmatch(value[0])
        or not _ship_shape(value[1:])):
        return False
    beat_id,name,amount=value
    with world.lock:
        resources=getattr(world,"_edward_resource_binding",None)
        if resources is None or resources._closed:
            return False
        beat=world.story.storylets.get(beat_id)
        if (beat is None or world.story.fired.get(beat_id,0)!=1
            or not any(e.get("edward_ship")==[name,amount] for e in beat.effects)):
            return False
        resources._sync()
        link=next((x for x in resources.ledger.links() if x.name==name),None)
        if link is None or not _holder(link.target,location):
            return False
        reason="storylet-shipment:"+beat_id
        flows=[f for f in resources.ledger.flows() if f.reason==reason]
        if len(flows)!=2:
            return False  # bounded audit may have expired; never infer arrival
        ship,delivery=flows
        return (ship.kind=="ship" and delivery.kind=="deliver"
            and ship.source==link.source and ship.target==link.name
            and delivery.source==link.name and delivery.target==link.target
            and ship.resource==delivery.resource==link.resource
            and ship.amount==delivery.amount==amount
            and delivery.tick==ship.tick+link.latency
            and delivery.tick<=resources.ledger.tick)


def _dispatch(director,beat,location,value):
    world=director._ledger
    resources=getattr(world,"_edward_resource_binding",None)
    if resources is None or resources._closed:
        return None
    resources._sync()
    stock=resources.ledger
    name,amount=value
    pair=_shipment_link(world,resources,name,location)
    if pair is None:
        return None
    link,route=pair
    # Native tick latency is measured from the beginning of the current
    # tick. A late dispatch must not arrive sooner than the physical route.
    due=resources.epoch+(stock.tick+link.latency)*resources.minutes_per_tick
    if (not route.open or due-world.clock_minutes<route.minutes
        or stock.stock(link.source,link.resource)<amount
        or stock.remaining_capacity(name)<amount):
        return None
    reason="storylet-shipment:"+beat.id
    if any(f.reason==reason for f in stock.flows()):
        raise RuntimeError("Shipment identity already used; discard candidate")
    moved=resources.apply_resolved({"kind":"ship","link":name,"amount":amount,"evidence":reason})
    if moved!=amount:
        raise RuntimeError("Unexpected partial native shipment; discard candidate")
    return {"link":name,"source":link.source,"target":link.target,
            "resource":link.resource,"amount":moved,"due_minute":due,
            "source_after":stock.stock(link.source,link.resource),
            "target_at_dispatch":stock.stock(link.target,link.resource),
            "receipt":reason}

def stock_condition(world,key,value,location):
    if (key not in ('stock_at_least','stock_below') or not isinstance(value,(list,tuple))
        or len(value)!=3 or not _holder(value[0],location)
        or not isinstance(value[1],str) or not _ID.fullmatch(value[1])
        or type(value[2]) is not int or not 0<=value[2]<=10**9):
        return False
    resources=getattr(world,'_edward_resource_binding',None)
    if resources is None or resources._closed:
        return False
    with world.lock:
        resources._sync()
        if value[0] not in resources.ledger.holders():
            return False  # unknown holdings are not established shortages
        quantity=resources.ledger.stock(value[0],value[1])
        return quantity>=value[2] if key=='stock_at_least' else quantity<value[2]


def _military_available(world,beat,*,actor,location):
    for effect in beat.effects:
        if "edward_battle" in effect:
            from integrations.adventure_military import battle_available
            return battle_available(world,effect["edward_battle"],actor=actor,location=location)
        if "edward_readiness" in effect:
            from integrations.adventure_military import readiness_available
            return readiness_available(world,effect["edward_readiness"],actor=actor,location=location)
        if "edward_departure" in effect:
            from integrations.adventure_formation_travel import departure_available
            return departure_available(world,effect["edward_departure"],actor=actor,location=location)
        if "edward_report" in effect:
            from integrations.adventure_military import authored_report_receipt
            return authored_report_receipt(world,effect["edward_report"],actor=actor,location=location) is not None
    return True


def economic_offer(world,beat,location):
    """Project the already established material opportunity, not its success.

    None means this is not an economic storylet; False means its actual
    stock/route/capacity does not support the proposed operation now.
    Shared by native choice and private economic discovery.
    """
    transfer=next((e["edward_transfer"] for e in beat.effects if "edward_transfer" in e),None)
    shipment=next((e["edward_ship"] for e in beat.effects if "edward_ship" in e),None)
    if transfer is None and shipment is None:return None
    if transfer is not None and shipment is not None:return False
    resources=getattr(world,"_edward_resource_binding",None)
    if resources is None or resources._closed or resources.world is not world:return False
    resources._sync()
    stock=resources.ledger
    if transfer is not None:
        source,target,resource,amount=transfer
        holders=stock.holders()
        if source not in holders or target not in holders or stock.stock(source,resource)<amount:
            return False
        return {"kind":"local_transfer","resource":resource,"amount":amount}
    name,amount=shipment
    pair=_shipment_link(world,resources,name,location)
    if pair is None:return False
    link,route=pair
    due=resources.epoch+(stock.tick+link.latency)*resources.minutes_per_tick
    if (not route.open or due-world.clock_minutes<route.minutes
        or stock.stock(link.source,link.resource)<amount or stock.remaining_capacity(name)<amount):
        return False
    return {"kind":"route_shipment","resource":link.resource,"amount":amount,
            "earliest_arrival_minute":due}


def offer_window(rows,*,limit=4):
    """Keep the original two leading choices; make room for other domains.

    Rows already passed the native eligibility checks and are in the
    original StoryDirector order. This never selects the actor's decision.
    The two leading choices preserve common paired branches (e.g. accept
    or decline); use the remaining slots for different kinds of pressure.
    """
    if len(rows)<=limit:return list(rows)
    selected=list(range(min(2,limit)))
    kinds={rows[i][1] for i in selected}
    for i,(_,kind) in enumerate(rows):
        if len(selected)>=limit:break
        if kind not in kinds:
            selected.append(i);kinds.add(kind)
    selected.extend(i for i in range(len(rows)) if i not in selected)
    return [rows[i] for i in selected[:limit]]


def offer_kind(beat,political,economic):
    if political is not None:return "political"
    if economic is not None:return "economic"
    if any(any(k in e for k in ("edward_battle","edward_readiness","edward_departure","edward_report"))
           for e in beat.effects):return "military"
    return "local_commitment"


def local_interlocutors(world,actor,location):
    """Existing native people who can hear direct speech at this site.

    A passive COLD resident is physically present, just as in the original
    political address seam. Do not activate them or infer their reply.
    """
    from integrations.adventure_physical import deceased
    return tuple(sorted(n.name for n in world.npcs_at_location(location)
        if n.name not in (actor,world.player_name) and ":" not in n.name
        and "\n" not in n.name and "\r" not in n.name and len(n.name)<=120
        and political_rules._present(world,n.name,location) is not None
        and not deceased(world,n.name))[:4])


def addressed_words(action,recipients):
    """One explicit addressed utterance, not a narrated physical action."""
    if not isinstance(action,str) or not action.startswith("SPEAK TO ") or "\n" in action or "\r" in action:
        return None
    target,separator,message=action[len("SPEAK TO "):].partition(": ")
    if not separator or target not in recipients or not message.strip() or len(message.strip())>500:
        return None
    return {"recipient":target,"words":message.strip()}


def _address_instruction(recipients):
    if not recipients:return ""
    return (" You may instead initiate a direct local conversation with one of these present people: "
            +json.dumps(recipients,ensure_ascii=False)+
            ". Reply SPEAK TO <exact name>: <your actual spoken words> (one utterance). "
            "Speak from your own purpose: a demand, doubt, proposal, accusation or ordinary question. "
            "Do not narrate the recipient's reply, acceptance or a material result.")


def choose(director,npc):
    from examples.adventure.story_director import WarmMove
    world=director._ledger
    with world.lock:
        current=_local_actor(world,npc.name,npc.location_id)
        if current is None:
            return WarmMove(kind="pursue",call_to_action="No local action available. Reply DEFER NOW.")
        import dataclasses
        from core.turns import digest

        @dataclasses.dataclass(frozen=True)
        class ScopedWarmMove(WarmMove):
            actor: str = ""
            location: str = ""
            offered: tuple = ()
            recipients: tuple = ()

        recipients=local_interlocutors(world,current.name,current.location_id)
        speech=_address_instruction(recipients)
        pool=[]
        plans={};material={}
        for beat in director.eligible("warm",location_id=current.location_id,npc_name=current.name):
            if not _allowed(beat,current):
                continue
            plan=_political_plan(world,beat,current.name,current.location_id)
            if not _military_available(world,beat,actor=current.name,location=current.location_id):
                continue
            if plan is False:
                continue
            economic=economic_offer(world,beat,current.location_id)
            if economic is False:
                continue
            pool.append((beat,offer_kind(beat,plan,economic)))
            plans[beat.id]=plan
            material[beat.id]=economic
        if pool:
            # The native scheduler owns this transient in-flight decision.
            # Bind every offered authored opportunity by immutable digest.
            # No additional saved state, no unoffered action authority.
            pool=[b for b,_ in offer_window(pool)]
            descriptions=[]
            for b in pool:
                description=political_rules.choice_text(b,plans[b.id])
                offer=material[b.id]
                if offer is not None:
                    description+=f" Proposed quantity: {offer['amount']} {offer['resource']}."
                    if offer["kind"]=="route_shipment":
                        description+=" Dispatch is not delivery; estimated earliest arrival minute "+str(offer["earliest_arrival_minute"])+"."
                descriptions.append(f"{b.id}: {description}")
            descriptions="; ".join(descriptions)
            choices=" or ".join(f"EXECUTE {b.id}" for b in pool)
            return ScopedWarmMove(kind="storylet",storylet=pool[0],
                actor=current.name,location=current.location_id,recipients=recipients,
                offered=tuple((b.id,digest(b.to_dict())) for b in pool),call_to_action=(
                f"You are {current.name}, alone in your own perspective at {current.location_id}. "
                f"Your goal: {current.goal}. Available local opportunities: {descriptions}. "
                f"Decide freely. Reply exactly {choices} or DEFER NOW. "
                "Do not invent the response or knowledge of anyone else."+speech))
        return ScopedWarmMove(kind="pursue",actor=current.name,location=current.location_id,
            recipients=recipients,call_to_action=(
            f"You are {current.name} at {current.location_id}. Your goal: {current.goal}. "
            "State one local action you intend to attempt, or DEFER NOW. Do not claim its success, "
            "control other people, or assume events elsewhere."+speech))


def resolve(director,name,move,action,location):
    """Commit only an eligible explicit native warm choice on the branch.

    Consumes one native world minute; rechecks after clock listeners run.
    The whole candidate still requires existing director approval.
    Return value is private diagnostic text, never an observation.
    """
    world=director._ledger
    with world.lock:
        npc=_local_actor(world,name,location)
        if npc is None:
            return ""
        world.mark_npc_acted(name)
        world.advance_clock(1)
        npc=_local_actor(world,name,location)
        if npc is None:
            return ""
        # Native ConcatActComponent may prefix the actor name. Permit only
        # that exact framing, not substring matching or inferred consent.
        action=action.strip()
        for prefix in (name+": ",name+" "):
            if action.startswith(prefix):
                action=action[len(prefix):].strip()
                break
        if getattr(move,"actor",None)==name and getattr(move,"location",None)==location:
            spoken=addressed_words(action,getattr(move,"recipients",()))
            if spoken is not None and spoken["recipient"] in local_interlocutors(world,name,location):
                # The only automatic consequence is that the person actually
                # spoke to their local counterpart. All assertions remain
                # that speaker's words, even if they are lies or threats.
                result=json.dumps({"address":spoken},ensure_ascii=False,sort_keys=True)
                world.append_narrative_entry(kind="offscreen_address",actor=name,
                    location_id=location,text=result)
                return result
        from core.turns import digest
        selected=action.removeprefix("EXECUTE ") if action.startswith("EXECUTE ") else ""
        current=world.story.storylets.get(selected)
        if (getattr(move,"kind",None)=="storylet" and current is not None
            and getattr(move,"actor",None)==name and getattr(move,"location",None)==location
            and (selected,digest(current.to_dict())) in getattr(move,"offered",())
            and _allowed(current,npc) and action==f"EXECUTE {current.id}"
            and current in director.eligible("warm",location_id=location,npc_name=name)):
            result=_commit(director,current,source=name,location=location,kind="offscreen_resolution")
            if result:
                return result
            result=json.dumps({"beat":current.id,"status":"blocked","minute":world.clock_minutes,
                               "reason":"Required authority, current conditions or local resources unavailable"},sort_keys=True)
            world.append_narrative_entry(kind="offscreen_blocked",actor=name,
                location_id=location,text=result)
            return result
        if action.strip() and action.strip() not in ("DEFER","DEFER NOW"):
            world.append_narrative_entry(kind="offscreen_intention",actor=name,
                location_id=location,text=action.strip()[:1600])
        return ""


def _commit(director,beat,*,source,location,kind):
    world=director._ledger
    import dataclasses
    from concordia.contrib.components.game_master.stock_flow_ledger import InsufficientStockError
    before=world.to_dict().get("world_facts",{})
    facts=[e for e in beat.effects if "set_fact" in e]
    transfers=[e["edward_transfer"] for e in beat.effects if "edward_transfer" in e]
    political=_political_plan(world,beat,source,location)
    if political is False:
        return ""
    battle=next((e["edward_battle"] for e in beat.effects if "edward_battle" in e),None)
    readiness=next((e["edward_readiness"] for e in beat.effects if "edward_readiness" in e),None)
    departure=next((e["edward_departure"] for e in beat.effects if "edward_departure" in e),None)
    report=next((e["edward_report"] for e in beat.effects if "edward_report" in e),None)
    if not _military_available(world,beat,actor=source,location=location):return ""
    receipt=None
    shipment=None
    ships=[e["edward_ship"] for e in beat.effects if "edward_ship" in e]
    if ships:
        shipment=_dispatch(director,beat,location,ships[0])
        if shipment is None:
            return ""
    if transfers:
        source_holder,target,resource,amount=transfers[0]
        resources=getattr(world,"_edward_resource_binding",None)
        if resources is None or resources._closed:
            return ""
        resources._sync()
        stock=resources.ledger
        # Both endpoints must be explicitly established local holders.
        # An authorized storylet is not permission to teleport goods.
        if source_holder not in stock.holders() or target not in stock.holders():
            return ""
        old_source,old_target=stock.stock(source_holder,resource),stock.stock(target,resource)
        if old_source<amount:
            return ""
        try:
            moved=resources.apply_resolved({"kind":"transfer","source":source_holder,
                "target":target,"resource":resource,"amount":amount,
                "evidence":f"storylet:{beat.id}:{world.clock_minutes}:{location}"})
        except InsufficientStockError:
            return ""
        if moved!=amount:
            raise RuntimeError("Unexpected partial native transfer; discard candidate")
        receipt={"source":source_holder,"target":target,"resource":resource,"amount":moved,
                 "source_before":old_source,"source_after":stock.stock(source_holder,resource),
                 "target_before":old_target,"target_after":stock.stock(target,resource)}
    # All supported native fact effects were validated before transfer.
    # An unexpected error invalidates the entire disposable world candidate;
    # caller must restore last approved boundary, never retry partial state.
    if political is not None:
        if _apply_political(world,political,beat) is False:
            return ""
    director.fire_storylet(dataclasses.replace(beat,effects=facts),source=source,is_warm=True)
    after=world.to_dict().get("world_facts",{})
    data={"beat":beat.id,"minute":world.clock_minutes,"changes":[
        {"fact":key,"before":before[key],"after":after[key]}
        for effect in facts for key,_ in [effect["set_fact"]]]}
    if receipt is not None:
        data["transfer"]=receipt
    if shipment is not None:
        data["shipment"]=shipment
    if political is not None:
        data["political"]=political
    if battle is not None:data["military"]=battle
    if readiness is not None:data["military_readiness"]=readiness
    if departure is not None:data["military_departure"]=departure
    if report is not None:data["military_report"]=report
    result=json.dumps(data,ensure_ascii=False,sort_keys=True)
    entry=world.append_narrative_entry(kind=kind,actor=source,location_id=location,text=result)
    if battle is not None:
        from integrations.adventure_military import apply_authored_battle
        apply_authored_battle(world,battle,source=entry,beat_id=beat.id)
        # Native warm resolution delivers its return value to the acting
        # character. Keep the two-sided accounting in the private journal,
        # not in that observation; own verified account follows separately.
        return json.dumps({"beat":beat.id,"minute":world.clock_minutes,
            "status":"local battle resolved"},sort_keys=True)
    elif readiness is not None:
        from integrations.adventure_military import apply_authored_readiness
        apply_authored_readiness(world,readiness,source=entry,beat_id=beat.id)
    elif departure is not None:
        from integrations.adventure_formation_travel import apply_authored_departure
        apply_authored_departure(world,departure,source=entry,beat_id=beat.id)
    elif report is not None:
        from integrations.adventure_military import apply_authored_report
        apply_authored_report(world,report,source=entry,beat_id=beat.id)
    return result


def _timed_location(world,beat):
    """Only trusted, location-specific fact transitions, never global endings."""
    if (beat.trigger!="doom" or not beat.once or "edward-timed" not in beat.tags
        or not _ID.fullmatch(beat.id) or not beat.effects or len(beat.effects)>8
        ):
        return None
    if any(not isinstance(c,Mapping) or len(c)!=1 for c in beat.preconditions):
        return None
    conditions={k:[c[k] for c in beat.preconditions if k in c]
                for k in ("location_is","clock_minute_gte","clock_minute_lt")}
    locs,starts,ends=(conditions[k] for k in
                    ("location_is","clock_minute_gte","clock_minute_lt"))
    if (len(locs)!=1 or not isinstance(locs[0],str) or not locs[0]
        or locs[0].startswith("edward_transit_")
        or len(starts)!=1 or type(starts[0]) is not int or starts[0]<0
        or len(ends)>1 or (ends and (type(ends[0]) is not int or ends[0]<=starts[0]))):
        return None
    node=world.get_location(locs[0])
    if node is None or node.location_id!=locs[0] or not _fact_transitions(beat,locs[0]):
        return None
    # Deliberately exclude player-specific progression and hidden-clue
    # predicates. A timer does not confer knowledge or player consent.
    if any(next(iter(c)) not in ("location_is","clock_minute_gte",
            "clock_minute_lt","fact_is","npc_present","npc_absent","npc_tier",
            "fired_count_lt","stock_at_least","stock_below","shipment_delivered","mandate_is") for c in beat.preconditions):
        return None
    return locs[0],starts[0]


def advance_timed(director):
    """Called by native StoryDirector.on_clock at the actual world boundary.

    No independent clock or persisted schedule. Due state and fired IDs
    live in native StoryState. A large clock jump evaluates the current
    facts, not invented intermediate history. Expired windows are skipped.
    """
    world=director._ledger
    with world.lock:
        if not director.active or world.story.ended:
            return []
        pool=[]
        for beat in world.story.storylets.values():
            if beat.trigger!="doom" or world.story.fired.get(beat.id,0)>0:
                continue
            spec=_timed_location(world,beat)
            if spec is not None and spec[1]<=world.clock_minutes:
                pool.append((spec[1],-beat.weight,beat.id,spec[0]))
        if len(pool)>256:
            raise ValueError("Too many due timed storylets in diagnostic boundary")
        completed=[]
        for _,_,id_,location in sorted(pool):
            beat=world.story.storylets[id_]
            if beat not in director.eligible("doom",location_id=location):
                continue
            if _commit(director,beat,source="StoryDirector",location=location,
                    kind="timed_resolution"):
                completed.append(id_)
        return completed
