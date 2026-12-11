"""Material consequences of a REAL native political road decision.

The original offscreen political resolver already changes RouteBinding.
That component, in turn, pauses original JourneyBinding and reviewed
aggregate formation travel. The authoritative StockFlowLedger owns stocks,
links, in-transit cargo and route capacity. This module does not enact the
decision a second time: it verifies current effects and stages an auditable
PRIVATE consequence with no synthetic casualties or invented shortages.
"""
from __future__ import annotations

import copy
import json
from core.turns import digest

PREFIX="edward.political.road_impact."
KIND="political_route_impact_review"


def _seal(p):
    p=copy.deepcopy(p)
    return {"packet":p,"hash":digest(p)}


def impacts(session, *, scope, limit=4):
    from examples.adventure.adventure_prefab import AdventureSimulation
    if (scope!="synthetic" or len(session)!=5
        or not isinstance(session[0],AdventureSimulation)
        or type(limit) is not int or not 1<=limit<=8):
        raise ValueError("Stopped synthetic native political world required")
    sim,res,routes,_,_=session
    if sim.is_turn_busy() or routes._closed or res._closed:
        raise ValueError("Political impact requires original quiescent bindings")
    w=sim.ledger
    with w.lock:
        facts=w.to_dict()["world_facts"]
        result=[]
        for entry in reversed(w.get_narrative_log()):
            if entry["kind"]!="offscreen_resolution":
                continue
            try:
                payload=json.loads(entry["text"])
            except (ValueError,TypeError) as exc:
                raise ValueError("Malformed native political source") from exc
            plan=payload.get("political")
            if not isinstance(plan,dict) or plan.get("kind")!="road_order":
                continue
            beat=payload.get("beat")
            if (not isinstance(beat,str) or not w.story.fired.get(beat,0)
                or not any(x["storylet_id"]==beat and x["source"]==entry["actor"]
                           for x in w.story.fired_log)):
                raise ValueError("Unfired native political road claim")
            identity=PREFIX+digest({"source_id":entry["id"],"actor":entry["actor"],
                                    "beat":beat})
            if identity in facts:
                continue
            # This review records CURRENT effects at the moment of a
            # recently executed order. Later reversals are not interpreted
            # as the earlier order still controlling the route.
            origin,destination=plan.get("origin"),plan.get("destination")
            route=routes.routes.get((origin,destination))
            if (not isinstance(origin,str) or not isinstance(destination,str)
                or route is None or entry["location_id"]!=origin
                or type(plan.get("before")) is not bool
                or type(plan.get("after")) is not bool
                or plan["before"]==plan["after"]
                or route.open!=plan["after"]):
                continue
            if (type(payload.get("minute")) is not int
                or payload["minute"]!=w.clock_minutes):
                continue
            # The original journey binding, not this review, already
            # suspended scheduled actors on the affected directed edge.
            persons=[]
            for traveler,trip in routes.journeys.pending().items():
                if (trip.origin,trip.destination)!=(origin,destination):
                    continue
                expected="traveling" if route.open else "blocked"
                if trip.status!=expected:
                    raise ValueError("Actual native journey did not follow political closure")
                persons.append({"actor":traveler,"status":trip.status})
            formations=[]
            for key,raw in facts.items():
                if not key.startswith("edward.military.travel."):
                    continue
                trip=json.loads(raw)
                if (trip["origin"],trip["destination"])!=(origin,destination):
                    continue
                expected="traveling" if route.open else "blocked"
                if trip["status"]!=expected:
                    raise ValueError("Native formation travel did not obey political order")
                # An aggregate formation carries original conserved stocks.
                # A political border order cannot mint or destroy soldiers.
                native_holdings=res.ledger.holdings(
                    "formation-transit:"+trip["formation"])
                if native_holdings!=trip["holdings"]:
                    raise ValueError("Native formation personnel and supplies diverged")
                formations.append({"formation":trip["formation"],
                    "status":trip["status"],
                    "personnel_fit":native_holdings.get("personnel_fit",0),
                    "food":native_holdings.get("food",0),
                    "equipment":native_holdings.get("equipment",0)})
            # These existing native links identify cargo that could be
            # dispatched only if this route is open. Do not invent a
            # shipment, food shortage, lost cargo or foregone revenue.
            linked=[]
            for link in res.ledger.links():
                source=link.source.split(":")
                target=link.target.split(":")
                if (len(source)==3 and len(target)==3
                    and source[:2]==["site",origin]
                    and target[:2]==["site",destination]):
                    if link.source not in res.ledger.holders():
                        raise ValueError("Native cargo link source no longer exists")
                    linked.append({"name":link.name,"resource":link.resource,
                        "source_stock":res.ledger.stock(link.source,link.resource),
                        "dispatch_available":route.open})
            persons.sort(key=lambda i:i["actor"])
            formations.sort(key=lambda i:i["formation"])
            linked.sort(key=lambda i:i["name"])
            consequence={"source_id":entry["id"],"source_hash":digest(entry),
                "actor":entry["actor"],"beat":beat,
                "origin":origin,"destination":destination,
                "before":plan["before"],"after":plan["after"],
                "minute":w.clock_minutes,
                "npc_journeys":persons,"formation_journeys":formations,
                "native_cargo_links":linked,
                "economic_note":"dispatch eligibility only; no assumed losses"}
            result.append(consequence)
            if len(result)==limit:
                break
        return result


def stage(base, *, source_id, source_hash, reviewer, scope, factory=None):
    """Commit a private source-bound impact receipt on a disposable checkpoint."""
    from integrations.adventure_checkpoint import restore
    from integrations.adventure_turn_review import model_profile
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    if (scope!="synthetic" or model_profile(base["packet"])!={"mode":"fixture"}
        or type(source_id) is not int or source_id<1
        or not isinstance(source_hash,str) or len(source_hash)!=64
        or not isinstance(reviewer,str) or not 10<=len(reviewer.strip())<=500):
        raise ValueError("Independent political material-impact review required")
    session=restore(copy.deepcopy(base),
        factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        w=session[0].ledger
        with w.lock:
            matching=[x for x in impacts(session,scope=scope,limit=8)
                      if x["source_id"]==source_id
                      and x["source_hash"]==source_hash]
            if len(matching)!=1:
                raise ValueError("No current verifiable political road impact")
            event=matching[0]
            key=PREFIX+digest({"source_id":source_id,"actor":event["actor"],
                               "beat":event["beat"]})
            if key in w.to_dict()["world_facts"]:
                raise ValueError("Political material impact was already reviewed")
            receipt={**event,"reviewer":reviewer,
                     "status":"native_route_effects_observed"}
            w.set_world_fact(key,digest(receipt))
            w.append_narrative_entry(kind=KIND,actor="StoryDirector",
                location_id=event["origin"],
                text=json.dumps(receipt,sort_keys=True,ensure_ascii=False))
        packet={"scope":scope,"base":base["sha256"],
                "world":snapshot(session),"receipt":receipt,
                "status":"candidate_needs_director_review",
                "publication_allowed":False}
        return {"packet":packet,"hash":digest(packet)}
    finally:
        close(session)
