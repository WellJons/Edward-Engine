"""Scheduled cold NPC travel using native Adventure and SimTimeScheduler.

No second map, clock, AI, or scheduler. The original daily routine selects
a destination; only a known open directed edge is eligible. The native
ledger holds each actor's actual location, including an isolated transit
node. Pending callbacks are reconstructed from bounded travel records.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, replace
import hashlib

from integrations.adventure_routes import RouteBinding, RouteViolation

PREFIX="edward_transit_"


def transit_actors(world):
    return {name:n.location_id for name,n in world.all_npcs().items()
            if n.location_id.startswith(PREFIX)}


def transit_id(actor):
    return PREFIX+hashlib.sha256(actor.encode("utf-8")).hexdigest()[:24]


@dataclass(frozen=True)
class Journey:
    actor:str
    origin:str
    destination:str
    started:int
    due:int|None
    status:str
    remaining:int|None=None


class JourneyBinding:
    """Optional synthetic profile for the native Cold tier only.

    Departures begin at an actual world clock boundary. Arrival callbacks
    are executed by the original simulated-time scheduler. The native world
    clock is authoritative: on a coarse jump arrival is observed at the
    final clock boundary, never backdated. Closing a road blocks its active
    travelers; reopening schedules only the remaining elapsed travel time.
    """

    def __init__(self,routes,*,scope,policy=None):
        if scope!="synthetic" or not isinstance(routes,RouteBinding):
            raise RouteViolation("Synthetic route binding required")
        from concordia.contrib.pubsub.sim_time import SimTimeScheduler
        self.routes=routes
        self.world=routes.world
        from integrations.adventure_travel_policy import TravelPolicy
        if policy is not None and (not isinstance(policy,TravelPolicy) or policy.routes is not routes):
            raise RouteViolation("Mismatched travel policy")
        self.policy=policy
        self.couriers=None
        with self.world.lock:
            if routes.journeys is not None or routes._closed:
                raise RouteViolation("Journey binding unavailable")
            if self.world.to_dict().get("journey_policy")!="scheduled-cold-v1":
                raise RouteViolation("Native scheduled journey patch required")
            self._closed=False
            self._broken=False
            self._trips={}
            self._handles={}
            self._scheduler=SimTimeScheduler(start_tick=self.world.clock_minutes)
            self._subscription=self.world.bus.observable("world.clock").subscribe(self._on_clock)
            routes.journeys=self

    def _on_clock(self,msg):
        if self._closed or msg.source!="WorldLedger":
            return
        with self.world.lock:
            if self._broken:
                raise RouteViolation("Journey session requires restore")
            try:
                self._scheduler.advance_to(self.world.clock_minutes)
                if self.couriers is not None:
                    self.couriers.tick()
                if self.world.director is not None:
                    self.world.director.step_cold_routines()
            except Exception:
                self._broken=True
                raise

    def consider_routine(self,actor,target_name):
        """Called only by original StoryDirector routine selection."""
        with self.world.lock:
            if self.couriers is not None and self.couriers.holds(actor):
                return False
            return self._depart(actor,target_name)

    def _depart(self,actor,target_name):
        """One shared native movement implementation for routines and dispatch."""
        from examples.adventure.world_ledger import NpcTier
        with self.world.lock:
            if self._closed or self._broken:
                raise RouteViolation("Journey session unavailable")
            rec=self.world.get_npc(actor)
            if (rec is None or rec.tier!=NpcTier.COLD or actor in self._trips
                or rec.location_id.startswith(PREFIX)
                or rec.location_id==self.world.player_location_id
                or (self.routes._active is not None and self.routes._active[0]==actor)):
                return False
            if self.routes.physical is not None and self.routes.physical.movement_blocked(actor):
                return False
            try:
                target=self.routes._target(rec.location_id,target_name)
            except RouteViolation:
                return False
            route=self.routes.routes.get((rec.location_id,target))
            if route is None or not route.open:
                return False
            node_id=transit_id(actor)
            node=self.world.get_location(node_id)
            if node is not None and (node.location_id!=node_id or node.exits or self.world.npcs_at_location(node_id)):
                raise RouteViolation("Reserved transit node collision")
            try:
                if self.policy is not None and not self.policy.pay_departure(actor,route):
                    return False
                if node is None:
                    node=self.world.expand_location(node_id,
                        description="An isolated route segment, not a settlement.")
                if node.location_id!=node_id or node.exits or self.world.npcs_at_location(node_id):
                    raise RouteViolation("Reserved transit node collision")
                trip=Journey(actor,rec.location_id,target,self.world.clock_minutes,
                             self.world.clock_minutes+route.minutes,"traveling")
                self._trips[actor]=trip
                if self.routes._original_move(actor,node_id)!=node_id:
                    raise RouteViolation("Native departure did not reach transit")
                self.world.record_scene_event(trip.origin,
                    f"{actor} departed.",source=actor)
                self._schedule(trip)
            except Exception:
                self._broken=True
                raise
            return True

    def _schedule(self,trip):
        self._handles[trip.actor]=self._scheduler.schedule_at(
            trip.due,lambda *_:self._arrive(trip.actor),key=trip.actor)

    def _arrive(self,actor):
        self._handles.pop(actor,None)
        trip=self._trips[actor]
        route=self.routes.routes[(trip.origin,trip.destination)]
        if (trip.status!="traveling" or trip.due>self.world.clock_minutes
            or self.routes._origin(actor)!=transit_id(actor)):
            raise RouteViolation("Inconsistent scheduled arrival")
        if not route.open:
            # Arrival callback should normally have been canceled by
            # route_changed. If not, stop at the boundary, never arrive.
            self._trips[actor]=replace(trip,status="blocked",due=None,remaining=1)
            return
        # The edge must still be physically present. No new map connection
        # is fabricated at completion.
        if self.routes._target(trip.origin,trip.destination)!=trip.destination:
            raise RouteViolation("Scheduled route no longer exists")
        if self.routes._original_move(actor,trip.destination)!=trip.destination:
            raise RouteViolation("Native arrival did not match destination")
        del self._trips[actor]
        self.world.record_scene_event(trip.destination,
            f"{actor} arrived.",source=actor)
        if self.couriers is not None:
            self.couriers.arrived(trip)

    def route_changed(self,origin,destination,is_open):
        with self.world.lock:
            for actor,trip in sorted(self._trips.items()):
                if (trip.origin,trip.destination)!=(origin,destination):
                    continue
                if not is_open and trip.status=="traveling":
                    self._handles.pop(actor).dispose()
                    remaining=max(1,trip.due-self.world.clock_minutes)
                    self._trips[actor]=replace(trip,status="blocked",due=None,remaining=remaining)
                elif is_open and trip.status=="blocked":
                    resumed=replace(trip,status="traveling",remaining=None,
                        due=self.world.clock_minutes+trip.remaining)
                    self._trips[actor]=resumed
                    self._schedule(resumed)

    def pending(self):
        with self.world.lock:
            return dict(self._trips)

    def snapshot(self):
        with self.world.lock:
            if self._closed or self._broken or self._scheduler.tick!=self.world.clock_minutes:
                raise RouteViolation("Journey session not at a valid boundary")
            self._validate_trips(list(self._trips.values()))
            if self._scheduler.pending()!=sum(t.status=="traveling" for t in self._trips.values()):
                raise RouteViolation("Native journey callbacks mismatch")
            return {"schema":1,"scope":"synthetic","minute":self.world.clock_minutes,
                    "scheduler":self._scheduler.get_state(),
                    "policy":self.policy.snapshot() if self.policy else None,
                    "trips":[asdict(t) for _,t in sorted(self._trips.items())]}

    def _validate_trips(self,trips):
        from examples.adventure.world_ledger import NpcTier
        now=self.world.clock_minutes
        if len({t.actor for t in trips})!=len(trips):
            raise RouteViolation("Duplicate traveler")
        if transit_actors(self.world)!={t.actor:transit_id(t.actor) for t in trips}:
            raise RouteViolation("Transit occupants and journeys differ")
        for t in trips:
            route=self.routes.routes.get((t.origin,t.destination))
            rec=self.world.get_npc(t.actor)
            node=self.world.get_location(transit_id(t.actor))
            if (route is None or rec is None or rec.tier!=NpcTier.COLD
                or node is None or node.exits or type(t.started) is not int
                or not 0<=t.started<=now
                or t.status not in ("traveling","blocked")
                or (t.status=="traveling" and (not route.open or type(t.due) is not int
                    or not now<t.due<=now+route.minutes or t.due<t.started+route.minutes
                    or t.remaining is not None))
                or (t.status=="blocked" and (route.open or t.due is not None
                    or type(t.remaining) is not int or not 1<=t.remaining<=route.minutes))):
                raise RouteViolation("Invalid saved traveler")

    @classmethod
    def restore(cls,routes,packet,*,scope,resources=None):
        if (scope!="synthetic" or packet.get("schema")!=1 or packet.get("scope")!=scope
            or packet.get("minute")!=routes.world.clock_minutes
            or packet["scheduler"]["tick"]!=routes.world.clock_minutes):
            raise RouteViolation("Mismatched journey checkpoint")
        from integrations.adventure_travel_policy import TravelPolicy
        policy=(TravelPolicy.restore(routes,resources,packet["policy"],scope=scope)
                if packet.get("policy") is not None else None)
        bound=cls(routes,scope=scope,policy=policy)
        try:
            with bound.world.lock:
                trips=[Journey(**t) for t in packet["trips"]]
                bound._validate_trips(trips)
                bound._scheduler.set_state(packet["scheduler"])
                for trip in trips:
                    bound._trips[trip.actor]=trip
                    if trip.status=="traveling":
                        bound._schedule(trip)
                return bound
        except Exception:
            bound.close()
            raise

    def close(self):
        with self.world.lock:
            if self._closed:
                return
            self._closed=True
            if self.couriers is not None:
                self.couriers.close()
            self._subscription.dispose()
            for h in self._handles.values():
                h.dispose()
            self._handles.clear()
            self.routes.journeys=None
