"""Synthetic aggregate formation travel on the existing world clock and stock ledger.

Not a new map, military AI or combat resolver. Named actors use their own
JourneyBinding. A trusted reviewed fictional order establishes aggregate
departure; arrival is a separate reviewed boundary, never prose alone.
"""
from __future__ import annotations
import copy
import json
from core.turns import digest
from integrations.adventure_military import _ID,_seal,_STATES,_SUPPLIES
from integrations.adventure_checkpoint import restore
from integrations.adventure_talemate_checkpoint import native_journal
from integrations.adventure_talemate_scene import _entry

_PREFIX="edward.military.travel."
_RESOURCES=tuple("personnel_"+k for k in _STATES)+_SUPPLIES

def _move_all(res,source,target,expected,reason):
    if res.ledger.holdings(source)!=expected or res.ledger.holdings(target):
        raise ValueError("Formation holdings or destination differ from reviewed state")
    for k,v in sorted(expected.items()):
        moved=res.apply_resolved({"kind":"transfer","source":source,"target":target,
            "resource":k,"amount":v,"evidence":reason})
        if moved!=v:
            raise RuntimeError("Unexpected native transfer; discard fork")
    if res.ledger.holdings(source) or res.ledger.holdings(target)!=expected or not res.ledger.is_conserved():
        raise RuntimeError("Formation stock not conserved; discard fork")

def _validate_id(value):
    return isinstance(value,str) and bool(_ID.fullmatch(value))

def _read(w,formation):
    value=w.to_dict()["world_facts"].get(_PREFIX+formation)
    return json.loads(value) if value else None

def _write(w,trip):
    w.set_world_fact(_PREFIX+trip["formation"],json.dumps(trip,sort_keys=True,ensure_ascii=False))

def route_changed(world,origin,destination,is_open):
    """Reuse the existing route-change seam; closures pause remaining time."""
    for key,value in sorted(world.to_dict()["world_facts"].items()):
        if not key.startswith(_PREFIX):
            continue
        trip=json.loads(value)
        if (trip["origin"],trip["destination"])!=(origin,destination):
            continue
        if not is_open and trip["status"]=="traveling":
            trip.update(status="blocked",remaining=max(1,trip["due"]-world.clock_minutes),due=None)
            _write(world,trip)
        elif is_open and trip["status"]=="blocked":
            trip.update(status="traveling",due=world.clock_minutes+trip["remaining"],remaining=None)
            _write(world,trip)

def departure_shape(value):
    return (isinstance(value,dict) and set(value)=={"formation","faction","destination","provisions"}
        and all(_validate_id(value[k]) for k in ("formation","faction","destination"))
        and isinstance(value["provisions"],dict) and "food" in value["provisions"]
        and not set(value["provisions"])-set(_SUPPLIES)
        and all(type(v) is int and 1<=v<=10**9 for v in value["provisions"].values()))


def departure_plan(w,res,routes,*,formation,faction,commander,origin,destination,provisions):
    facts=w.to_dict()["world_facts"]
    asset="formation_"+formation
    fac=w.story.factions.get(faction)
    npc=w.get_npc(commander)
    route=routes.routes.get((origin,destination))
    from integrations.adventure_physical import deceased
    old=_read(w,formation)
    if (route is None or not route.open or origin.startswith("edward_transit_")
        or routes._target(origin,destination)!=destination
        or fac is None or asset not in fac.assets or npc is None
        or npc.location_id!=origin or npc.faction!=faction or deceased(w,commander)
        or facts.get("edward.military.commander."+formation)!=commander
        or facts.get("edward.military.formation."+formation)!=faction+":"+origin
        or (old and old["status"]!="arrived")):
        raise ValueError("Established local command, unused order and open route required")
    source="site:"+origin+":"+asset
    target="site:"+destination+":"+asset
    transit="formation-transit:"+formation
    holdings=res.ledger.holdings(source)
    if (not holdings or not holdings.get("personnel_fit")
        or set(holdings)-set(_RESOURCES) or any(v<0 or int(v)!=v for v in holdings.values())
        or res.ledger.holdings(target) or res.ledger.holdings(transit)
        or any(holdings.get(k,0)<v for k,v in provisions.items())):
        raise ValueError("Established aggregate roster and sufficient reviewed travel provisions required")
    return route,source,transit,holdings


def departure_available(world,value,*,actor,location):
    if not departure_shape(value) or location==world.player_location_id:return False
    res=getattr(world,"_edward_resource_binding",None)
    routes=getattr(world,"_edward_route_binding",None)
    if res is None or res._closed or routes is None:return False
    try:departure_plan(world,res,routes,commander=actor,origin=location,**value)
    except ValueError:return False
    return True


def apply_authored_departure(world,value,*,source,beat_id):
    return apply_departure(world,world._edward_resource_binding,world._edward_route_binding,
        commander=source["actor"],source_id=source["id"],source_hash=digest(_entry(source)),
        **value,reviewer="authored native storylet:"+beat_id,scope="synthetic")


def apply_departure(w,res,routes,*,formation,faction,commander,source_id,source_hash,destination,
                    provisions,reviewer,scope,log=None):
    """Reuse the original aggregate departure on an already live native fork."""
    from concordia.contrib.components.game_master.stock_flow_ledger import Recipe
    if (scope!="synthetic" or not all(_validate_id(x) for x in (formation,faction,destination))
        or not isinstance(commander,str) or not commander.strip()
        or type(source_id) is not int or source_id<1
        or not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500
        or not isinstance(provisions,dict) or not provisions or "food" not in provisions
        or set(provisions)-set(_SUPPLIES)
        or any(type(v) is not int or not 1<=v<=10**9 for v in provisions.values())):
        raise ValueError("Explicit reviewed fictional formation departure required")
    if log is None:log=w.get_narrative_log()
    matches=[_entry(e) for e in log if e["id"]==source_id]
    if (len(matches)!=1 or digest(matches[0])!=source_hash
        or matches[0]["actor"]!=commander
        or matches[0]["kind"] not in ("npc_resolution","offscreen_resolution")):
        raise ValueError("Exact reviewed commander consequence required")
    e=matches[0]
    origin=e["location_id"]
    with w.lock:
        suffix=digest({"source":source_id,"formation":formation})
        used="edward.military.departure."+suffix
        if (e["tick"]!=w.tick or e["clock"]!=w.format_clock()
            or used in w.to_dict()["world_facts"]):
            raise ValueError("Established local command, unused order and open route required")
        route,source,transit,holdings=departure_plan(w,res,routes,formation=formation,
            faction=faction,commander=commander,origin=origin,destination=destination,provisions=provisions)
        res.apply_resolved({"kind":"produce","holder":source,
            "recipe":Recipe("reviewed_formation_travel",inputs=provisions,outputs={}),
            "batches":1,"evidence":"formation-travel:"+suffix})
        remaining={k:v-provisions.get(k,0) for k,v in holdings.items() if v-provisions.get(k,0)}
        _move_all(res,source,transit,remaining,"formation-departure:"+suffix)
        trip={"formation":formation,"faction":faction,"commander":commander,"source_id":source_id,
            "source_hash":source_hash,"origin":origin,"destination":destination,
            "started":w.clock_minutes,"due":w.clock_minutes+route.minutes,"remaining":None,
            "status":"traveling","holdings":remaining,"provisions":copy.deepcopy(provisions),
            "reviewer":reviewer}
        w.set_world_fact("edward.military.formation."+formation,faction+":in_transit")
        w.set_world_fact(used,digest(trip))
        _write(w,trip)
        w.append_narrative_entry(kind="military_travel_review",actor=formation,
            text=json.dumps(trip,sort_keys=True,ensure_ascii=False),location_id=origin)
    return trip


def stage_departure(base,*,formation,faction,commander,source_id,source_hash,destination,
                    provisions,reviewer,scope,factory=None):
    """Move aggregate holdings into a private transit holder, not destination."""
    from integrations.adventure_turn_review import model_profile
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    p,log=native_journal(base)
    if scope!="synthetic" or model_profile(p)!={"mode":"fixture"}:
        raise ValueError("Only fixture world forks are qualified")
    session=restore(copy.deepcopy(base),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim,res,routes,_,_=session
        trip=apply_departure(sim.ledger,res,routes,formation=formation,faction=faction,
            commander=commander,source_id=source_id,source_hash=source_hash,destination=destination,
            provisions=provisions,reviewer=reviewer,scope=scope,log=log)
        return _seal({"scope":scope,"base":base["sha256"],"world":snapshot(session),
            "trip":trip,"status":"candidate_needs_director_review","publication_allowed":False})
    finally:
        close(session)

def arrival_opportunities(session,*,offscreen_only=False,log=None,facts=None):
    """Reuse the existing due-formation selection on a stopped native fork."""
    sim,res,routes,_,_=session
    w=sim.ledger
    with w.lock:
        if facts is None:facts=w.to_dict()["world_facts"]
        if not any(k.startswith(_PREFIX) for k in facts):return []
        if log is None:log=w.get_narrative_log()
        options=[]
        # Existing reviewed departure and route state, not a second
        # scheduler. Sort by earliest due, then stable identity.
        trips=[json.loads(v) for k,v in facts.items() if k.startswith("edward.military.travel.")]
        due=sorted((t for t in trips if t["status"]=="traveling"
            and t["due"]<=w.clock_minutes),key=lambda t:(t["due"],t["formation"]))
        departures={digest(r):r for e in log if e["kind"]=="military_travel_review"
            for r in [json.loads(e["text"])]}
        for t in due:
            route=routes.routes.get((t["origin"],t["destination"]))
            formation=t["formation"]
            if offscreen_only and t["destination"]==w.player_location_id:continue
            suffix=digest({"source":t["source_id"],"formation":formation})
            old=departures.get(facts.get("edward.military.departure."+suffix))
            faction=w.story.factions.get(t["faction"])
            if (route and route.open and routes._target(t["origin"],t["destination"])==t["destination"] and old
                and all(t[k]==old[k] for k in old if k not in ("status","due","remaining"))
                and faction is not None and "formation_"+formation in faction.assets
                and facts.get("edward.military.formation."+formation)==t["faction"]+":in_transit"
                and "edward.military.arrival."+suffix not in facts
                and res.ledger.holdings("formation-transit:"+formation)==t["holdings"]
                and not res.ledger.holdings("site:"+t["destination"]+":formation_"+formation)):
                options.append(formation)
                if len(options)>=8:
                    break
        return options


def complete_arrival(session,*,formation,reviewer,scope,log=None):
    """Apply previously established travel when its actual arrival is due.

    Uses original stock transfer and native route/time, not a new order.
    A caller must separately establish any player's perception of arrival.
    """
    if scope!="synthetic" or not _validate_id(formation) or not isinstance(reviewer,str) or not reviewer.strip():
        raise ValueError("Expected established synthetic arrival")
    sim,res,routes,_,_=session
    w=sim.ledger
    if log is None:log=w.get_narrative_log()
    with w.lock:
        trip=_read(w,formation)
        facts=w.to_dict()["world_facts"]
        if (not trip or trip["status"]!="traveling" or trip["due"]>w.clock_minutes
            or facts.get("edward.military.formation."+formation)!=trip["faction"]+":in_transit"):
            raise ValueError("Formation is not eligible for arrival")
        route=routes.routes.get((trip["origin"],trip["destination"]))
        if route is None or not route.open or routes._target(trip["origin"],trip["destination"])!=trip["destination"]:
            raise ValueError("Formation route unavailable")
        asset="formation_"+formation
        fac=w.story.factions.get(trip["faction"])
        if fac is None or asset not in fac.assets:
            raise ValueError("Formation identity no longer established")
        suffix=digest({"source":trip["source_id"],"formation":formation})
        arrivals="edward.military.arrival."+suffix
        if arrivals in facts:
            raise ValueError("Formation arrival already reviewed")
        original=[json.loads(e["text"]) for e in log
            if e["kind"]=="military_travel_review" and e["actor"]==formation]
        matches=[r for r in original if digest(r)==facts.get("edward.military.departure."+suffix)]
        if (len(matches)!=1 or any(trip[k]!=matches[0][k] for k in matches[0]
            if k not in ("status","due","remaining"))):
            raise ValueError("Exact retained departure evidence required")
        _move_all(res,"formation-transit:"+formation,
            "site:"+trip["destination"]+":"+asset,trip["holdings"],"formation-arrival:"+suffix)
        trip.update(status="arrived",arrived=w.clock_minutes,arrival_reviewer=reviewer)
        w.set_world_fact("edward.military.formation."+formation,trip["faction"]+":"+trip["destination"])
        w.set_world_fact(arrivals,digest(trip))
        _write(w,trip)
        w.append_narrative_entry(kind="military_arrival_review",actor=formation,
            text=json.dumps(trip,sort_keys=True,ensure_ascii=False),location_id=trip["destination"])
    return trip


def complete_due_offscreen_arrival(session):
    """At most one remote due arrival in existing story time, no model call."""
    options=arrival_opportunities(session,offscreen_only=True)
    if not options:return False
    complete_arrival(session,formation=options[0],
        reviewer="synthetic established departure and actual native arrival",
        scope="synthetic")
    return True


def stage_arrival(base,*,formation,reviewer,scope,factory=None):
    """Complete an eligible reviewed journey at the actual current boundary."""
    from integrations.adventure_turn_review import model_profile
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    if (scope!="synthetic" or not _validate_id(formation)
        or not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500):
        raise ValueError("Explicit reviewed fictional formation arrival required")
    p,log=native_journal(base)
    if model_profile(p)!={"mode":"fixture"}:
        raise ValueError("Only fixture world forks are qualified")
    session=restore(copy.deepcopy(base),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim,res,routes,_,_=session
        w=sim.ledger
        trip=complete_arrival(session,formation=formation,reviewer=reviewer,scope=scope,log=log)
        return _seal({"scope":scope,"base":base["sha256"],"world":snapshot(session),
            "trip":trip,"status":"candidate_needs_director_review","publication_allowed":False})
    finally:
        close(session)
