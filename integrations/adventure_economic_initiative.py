"""Economic choices belong to original native WARM actors and StockFlowLedger.

No alternative economy, artificial prices or instant resources. This adapter
only discovers already eligible authored transfer/shipment storylets whose
actual native holders, route, stock and capacity still exist. The original
NPC chooses EXECUTE vs DEFER; the existing guarded resolver commits flows.
"""
from __future__ import annotations

import copy
import json
from core.turns import digest


def _economic_choices(sim, *, limit=4):
    from examples.adventure.world_ledger import NpcTier
    from integrations.adventure_offscreen import _allowed, _shipment_link
    from integrations.adventure_physical import deceased
    w=sim.ledger
    resources=getattr(w,"_edward_resource_binding",None)
    if resources is None or resources._closed or resources.world is not w:
        return []
    resources._sync()
    stock=resources.ledger
    holders=stock.holders()
    rows=[]
    for npc in w.npcs_in_tier(NpcTier.WARM):
        if (npc.location_id==w.player_location_id
            or npc.location_id.startswith("edward_transit_")
            or deceased(w,npc.name)
            or sim.roster.get_live_entity(npc.name) is None):
            continue
        offers=[]
        for beat in w.director.eligible("warm",
                location_id=npc.location_id,npc_name=npc.name):
            if not _allowed(beat,npc):
                continue
            transfers=[e["edward_transfer"] for e in beat.effects if "edward_transfer" in e]
            ships=[e["edward_ship"] for e in beat.effects if "edward_ship" in e]
            if bool(transfers)==bool(ships):
                continue
            if transfers:
                source,target,resource,amount=transfers[0]
                if (source not in holders or target not in holders
                    or stock.stock(source,resource)<amount):
                    continue
                kind="local_transfer"
            else:
                name,amount=ships[0]
                pair=_shipment_link(w,resources,name,npc.location_id)
                if pair is None:
                    continue
                link,route=pair
                due=resources.epoch+(stock.tick+link.latency)*resources.minutes_per_tick
                if (not route.open or due-w.clock_minutes<route.minutes
                    or stock.stock(link.source,link.resource)<amount
                    or stock.remaining_capacity(name)<amount):
                    continue
                kind="route_shipment"
            offers.append({"id":beat.id,"hash":digest(beat.to_dict()),"kind":kind})
        if offers:
            offers=sorted(offers,key=lambda x:x["id"])[:4]
            rows.append({"actor":npc.name,"location_id":npc.location_id,
                "last_active_tick":npc.last_active_tick,
                "offers_hash":digest(offers),
                "kinds":[x["kind"] for x in offers]})
    rows.sort(key=lambda x:(x["last_active_tick"],x["actor"]))
    return rows[:limit]


def opportunities(sim, *, scope, limit=4):
    from examples.adventure.adventure_prefab import AdventureSimulation
    if (scope!="synthetic" or not isinstance(sim,AdventureSimulation)
        or sim.is_turn_busy() or type(limit) is not int or not 1<=limit<=8):
        raise ValueError("Stopped synthetic native economic review required")
    with sim.ledger.lock:
        if sim.ledger.story.ended:
            return []
        return copy.deepcopy(_economic_choices(sim,limit=limit))


def _verified_flows(sim, *, actor, after_id):
    """Compare native economic receipt against authoritative stock flows.

    Original StockFlowLedger may eventually trim its audit; missing flows
    fail closed rather than inferring a transfer or shipment from prose.
    """
    w=sim.ledger
    resources=getattr(w,"_edward_resource_binding",None)
    if resources is None:
        raise ValueError("Missing original stock ledger")
    flows=resources.ledger.flows()
    out=[]
    for e in w.get_narrative_log():
        if e["id"]<=after_id or e["kind"]!="offscreen_resolution" or e["actor"]!=actor:
            continue
        try:
            event=json.loads(e["text"])
        except (ValueError,TypeError) as error:
            raise ValueError("Malformed native economic event") from error
        transfer=event.get("transfer")
        shipment=event.get("shipment")
        if transfer is None and shipment is None:
            continue
        if transfer is not None and shipment is not None:
            raise ValueError("One native economic effect per actor resolution")
        beat=event.get("beat")
        if not isinstance(beat,str) or not w.story.fired.get(beat,0):
            raise ValueError("No original fired economic storylet")
        if transfer:
            reason=f"storylet:{beat}:{event['minute']}:{e['location_id']}"
            matching=[f for f in flows if f.reason==reason]
            if (len(matching)!=1 or matching[0].kind!="transfer"
                or any(getattr(matching[0],k)!=transfer[x]
                       for k,x in (("source","source"),("target","target"),
                                   ("resource","resource"),("amount","amount")))):
                raise ValueError("No corresponding native transfer flow")
            result={"kind":"local_transfer","quantity":transfer["amount"],
                    "resource":transfer["resource"]}
        else:
            reason="storylet-shipment:"+beat
            matching=[f for f in flows if f.reason==reason]
            if (len(matching)!=1 or matching[0].kind!="ship"
                or matching[0].source!=shipment["source"]
                or matching[0].target!=shipment["link"]
                or matching[0].resource!=shipment["resource"]
                or matching[0].amount!=shipment["amount"]):
                raise ValueError("No corresponding original native shipment")
            result={"kind":"route_shipment","quantity":shipment["amount"],
                    "resource":shipment["resource"],"due_minute":shipment["due_minute"]}
        out.append({"source_id":e["id"],"source_hash":digest(e),
                    "actor":actor,"beat":beat,**result})
    return out


def stage(base, *, actor, offers_hash, reviewer, scope, factory=None):
    """Candidate-only original NPC choice with stock-conserving native receipts."""
    from integrations.adventure_checkpoint import restore
    from integrations.adventure_turn_review import (
        model_profile,advance_world_step,stage_autonomous)
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    if (scope!="synthetic" or model_profile(base["packet"])!={"mode":"fixture"}
        or not isinstance(actor,str) or not actor.strip()
        or not isinstance(offers_hash,str) or len(offers_hash)!=64
        or not isinstance(reviewer,str) or not 10<=len(reviewer.strip())<=500):
        raise ValueError("Independent source-bound economic review required")
    session=restore(copy.deepcopy(base),
        factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim=session[0]
        with sim.ledger.lock:
            offered=opportunities(sim,scope=scope)
            if not any(x["actor"]==actor and x["offers_hash"]==offers_hash for x in offered):
                raise ValueError("Native economic choice or available resources changed")
            log=sim.ledger.get_narrative_log()
            last=log[-1]["id"] if log else 0
        # Original native StoryDirector and its WARM actor own every choice.
        step=advance_world_step(sim,actor=actor,scope=scope)
        with sim.ledger.lock:
            receipts=_verified_flows(sim,actor=actor,after_id=last)
            if not session[1].ledger.is_conserved():
                raise RuntimeError("Original native resource conservation failed")
        candidate=stage_autonomous(snapshot(session),base=base,scope=scope)
        if candidate["packet"]["entries"]:
            raise ValueError("Remote private trade cannot be narrated to Ed directly")
        packet={"scope":scope,"base":base["sha256"],
                "actor":actor,"offers_hash":offers_hash,"step":step,
                "economic_receipts":receipts,"candidate":candidate,
                "status":"candidate_needs_director_review",
                "publication_allowed":False}
        return {"packet":packet,"hash":digest(packet)}
    finally:
        close(session)
