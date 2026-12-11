"""Reach a scheduled NPC destination through ORIGINAL native JourneyBinding.

JourneyBinding already owns native simulated-time callbacks, route closure,
provisions, transit isolation and checkpoint restore. This adapter does not
move any character directly or create another travel scheduler. It simply
offers the next genuine arrival for independent director review.
"""
from __future__ import annotations

import copy
import json
from core.turns import digest
from integrations.adventure_journeys import transit_id


def _seal(packet):
    packet=copy.deepcopy(packet)
    return {"packet":packet,"hash":digest(packet)}


def due_arrivals(world,journeys,*,max_minutes=1440):
    """Offer the first bounded, remotely situated ORIGINAL journey deadline."""
    if type(max_minutes) is not int or not 1<=max_minutes<=1440:
        raise ValueError("Bounded native journey horizon required")
    with world.lock:
        if journeys is None or journeys._closed or journeys._broken or journeys.world is not world:
            raise ValueError("Expected synchronized native journey scheduler")
        routes=journeys.routes
        if routes.world is not world or routes._closed:
            raise ValueError("Original native route graph is unavailable")
        now=world.clock_minutes
        due=[]
        on_scene_due=[]
        for actor,trip in journeys.pending().items():
            rec=world.get_npc(actor)
            original=routes.routes.get((trip.origin,trip.destination))
            if (trip.status!="traveling" or trip.due is None):
                continue  # Road-blocked journeys remain suspended, never teleported.
            if (rec is None or rec.location_id!=transit_id(actor)
                or original is None or not original.open
                or world.get_location(trip.destination) is None
                or not now<trip.due
                or trip.due>now+max_minutes):
                raise ValueError("Active native journey does not match route or origin")
            if trip.destination==world.player_location_id:
                # Earlier or simultaneous on-scene arrivals block remote
                # time jumps: they need proper witnessed-scene review.
                on_scene_due.append(trip.due)
                continue
            due.append({"actor":actor,"origin":trip.origin,
                        "destination":trip.destination,"started":trip.started,
                        "due":trip.due,"minutes":trip.due-now})
        due.sort(key=lambda t:(t["due"],t["actor"]))
        if not due:
            return []
        first=due[0]["due"]
        if on_scene_due and min(on_scene_due)<=first:
            return []  # Never skip a human-visible arrival while Ed is present.
        # A time advance may resolve *all* same-minute arrivals. Group them
        # rather than silently accepting unreviewed parallel arrivals.
        same=[x for x in due if x["due"]==first]
        if len(same)>8:
            raise ValueError("More than eight simultaneous native arrivals")
        from integrations.adventure_world_clock import due_candidates
        earlier=due_candidates(world,max_jump=min(first-now,1440),limit=8)
        if earlier and earlier[0]["due"]<first:
            return []  # Evaluate the sooner native deadline first.
        return same


def opportunities(session,*,scope,max_minutes=1440):
    from examples.adventure.adventure_prefab import AdventureSimulation
    if (scope!="synthetic" or len(session)!=5
        or not isinstance(session[0],AdventureSimulation)
        or session[0].is_turn_busy()):
        raise ValueError("Stopped native synthetic Adventure is required")
    sim,_,routes,_,_=session
    return due_arrivals(sim.ledger,routes.journeys,max_minutes=max_minutes)


def stage(base,*,actor,due,reviewer,scope,factory=None):
    """Run original simulated-time arrival callback on a disposable checkpoint."""
    from integrations.adventure_checkpoint import restore
    from integrations.adventure_turn_review import (
        model_profile,advance_world_step,stage_autonomous)
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    if (scope!="synthetic" or model_profile(base["packet"])!={"mode":"fixture"}
        or not isinstance(actor,str) or not actor.strip()
        or type(due) is not int or due<0
        or not isinstance(reviewer,str) or not 10<=len(reviewer.strip())<=500):
        raise ValueError("Independent source-bound native arrival review required")
    session=restore(copy.deepcopy(base),
        factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim,_,routes,_,_=session
        world=sim.ledger
        with world.lock:
            offered=opportunities(session,scope=scope)
            match=[x for x in offered if x["actor"]==actor and x["due"]==due]
            if len(match)!=1:
                raise ValueError("Native journey was blocked, completed or rescheduled")
            # All actors arriving at the same clock minute belong to one
            # independently reviewed native transition.
            minute=match[0]["minutes"]
            arrivals=copy.deepcopy(offered)
            previous=world.get_narrative_log()
            last=previous[-1]["id"] if previous else 0
            before=world.clock_minutes
        step=advance_world_step(sim,minutes=minute,scope=scope)
        with world.lock:
            if world.clock_minutes!=before+minute:
                raise ValueError("Native time was not advanced to exact due boundary")
            still=routes.journeys.pending()
            completed=[]
            for arrival in arrivals:
                who=arrival["actor"]
                rec=world.get_npc(who)
                dest=arrival["destination"]
                if (who in still or rec is None or rec.location_id!=dest
                    or f"{who} arrived." not in world.get_location(dest).recent_events):
                    raise ValueError("Native journey did not reach its declared destination")
                completed.append({"actor":who,"origin":arrival["origin"],
                                  "destination":dest,"started":arrival["started"],
                                  "due":due})
            if any(e["id"]>last and e["kind"]=="player_action"
                   for e in world.get_narrative_log()):
                raise ValueError("Journey callback cannot submit the player's action")
            receipt={"minute":world.clock_minutes,
                "original_native_arrivals":completed,"reviewer":reviewer}
            world.append_narrative_entry(
                kind="native_journey_arrival_review",actor="StoryDirector",
                location_id=completed[0]["destination"],
                text=json.dumps(receipt,sort_keys=True,ensure_ascii=False))
        candidate=stage_autonomous(snapshot(session),base=base,scope=scope)
        if candidate["packet"]["entries"]:
            raise ValueError("Offscreen travel cannot reveal hidden activity to player")
        return _seal({"scope":scope,"base":base["sha256"],
                      "candidate":candidate,"step":step,"receipt":receipt,
                      "status":"candidate_needs_director_review",
                      "publication_allowed":False})
    finally:
        close(session)
