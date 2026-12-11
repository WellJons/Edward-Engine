"""Guard the original Adventure graph and movement at its existing seam.

Not a new map, pathfinder or scheduler. Route durations are trusted world
data. This synthetic adapter rejects unresolved long journeys rather than
inventing travel time or silently rewriting the narrator's prose.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from collections.abc import Mapping


class RouteViolation(ValueError):
    """The native resolver proposed movement without an authorized route."""


@dataclass(frozen=True)
class Route:
    origin: str
    destination: str
    minutes: int
    open: bool = True


class RouteBinding:
    """Install a per-instance guard before running the native world.

    Uses WorldLedger.apply_delta and move_entity for actual state changes.
    Direct routine teleports fail closed; an approved NPC movement can use
    the same resolved delta as a player. Only one binding per WorldLedger.
    This is not a continuous in-transit simulation yet.
    """

    def __init__(self, world, routes, *, scope):
        if scope != "synthetic":
            raise RouteViolation("Canonical route activation is not approved")
        from examples.adventure.world_ledger import WorldLedger
        if not isinstance(world, WorldLedger):
            raise TypeError("Expected original Adventure WorldLedger")
        if getattr(world, "_edward_route_binding", None) is not None:
            raise RouteViolation("World already has a route binding")
        self.world = world
        self._routes = {}
        self._active = None
        self._player_permit = None
        self._last_rejection = None
        self._closed = False
        self.journeys = None
        self.physical = None
        with world.lock:
            for route in routes:
                if (not isinstance(route, Route) or route.origin == route.destination
                    or type(route.minutes) is not int or route.minutes < 1
                    or type(route.open) is not bool):
                    raise RouteViolation("Invalid route data")
                origin, target = world.get_location(route.origin), world.get_location(route.destination)
                if (origin is None or target is None or origin.location_id != route.origin
                    or target.location_id != route.destination
                    or route.destination not in origin.exits.values()):
                    raise RouteViolation("Route must correspond to a real directed graph edge")
                key = (route.origin, route.destination)
                if key in self._routes:
                    raise RouteViolation("Duplicate directed route")
                self._routes[key] = route
            # An empty reviewed route set is valid: no travel is authorized.
            # Keep the guard installed, rather than fabricating a route or
            # falling back to unguarded native movement.
            self._original_delta = world.apply_delta
            self._original_move = world.move_entity
            self._original_player_action = world.record_player_action
            world.record_player_action = self._record_player_action
            world.apply_delta = self._apply_delta
            world.move_entity = self._move_entity
            world._edward_route_binding = self

    @property
    def routes(self):
        return MappingProxyType(self._routes)

    def set_open(self, origin, destination, is_open):
        """Trusted world effect only; not a direct LLM tool."""
        if type(is_open) is not bool:
            raise RouteViolation("Invalid route status")
        with self.world.lock:
            if self._closed or self._active is not None:
                raise RouteViolation("Route binding unavailable")
            old = self._routes[(origin, destination)]
            self._routes[(origin, destination)] = Route(origin,destination,old.minutes,is_open)
            if old.open != is_open:
                if self.journeys is not None:
                    self.journeys.route_changed(origin,destination,is_open)
                from integrations.adventure_formation_travel import route_changed
                route_changed(self.world,origin,destination,is_open)

    def _origin(self, actor):
        if actor == self.world.player_name:
            return self.world.player_location_id
        npc = self.world.get_npc(actor)
        if npc is None:
            raise RouteViolation("Unknown actor cannot move")
        return npc.location_id

    def _target(self, origin, candidate):
        if not isinstance(candidate, str) or not candidate.strip():
            raise RouteViolation("Missing route destination")
        node = self.world.get_location(origin)
        if node is None:
            raise RouteViolation("Actor has no registered origin")
        value = candidate.strip().casefold()
        matches = set()
        for direction, target_id in node.exits.items():
            target = self.world.get_location(target_id)
            if target is not None and value in (
                    direction.casefold(), target_id.casefold(), target.name.casefold()):
                matches.add(target_id)
        if len(matches) != 1:
            raise RouteViolation("Destination is not an unambiguous existing exit")
        return matches.pop()

    def _record_player_action(self,*args,**kwargs):
        from integrations.adventure_physical import deceased
        with self.world.lock:
            if deceased(self.world,self.world.player_name):
                raise RouteViolation("Deceased player cannot act; successor control required")
            return self._original_player_action(*args,**kwargs)

    def _inspect_delta(self, delta, actor):
        """Check the existing native delta before any clock or map mutation."""
        if not isinstance(delta, Mapping):
            raise RouteViolation("Invalid world delta")
        if self._closed:
            raise RouteViolation("Route binding is closed")
        if self.physical is not None and actor==self.world.player_name and self.physical.death(actor) is not None:
            raise RouteViolation("Deceased player cannot resolve actions")
        origin = self._origin(actor)
        if origin.startswith("edward_transit_"):
            raise RouteViolation("Actor is in a scheduled journey")
        if delta.get("new_exits"):
            raise RouteViolation("Unreviewed map change")
        facts=delta.get("world_facts")
        # All edward.* facts belong to authoritative integration receipts,
        # not to a model-generated native action delta. This also protects
        # macro treaty history, personal origins and regional crisis states
        # added after the original political guard was introduced.
        if isinstance(facts,Mapping) and any(
                str(k).strip().casefold().startswith("edward.") for k in facts):
            raise RouteViolation("Reserved authority and causal facts require reviewed resolution")
        if self.physical is not None and delta.get("player_status"):
            raise RouteViolation("Physical state requires separately reviewed evidence")
        minutes = delta.get("advance_minutes", 2)
        if type(minutes) is not int or minutes < 1:
            raise RouteViolation("Invalid elapsed world time")
        candidate = delta.get("move_to")
        if candidate is None or candidate == "":
            return None
        if self.physical is not None and self.physical.movement_blocked(actor):
            raise RouteViolation("Reviewed physical injury prevents movement")
        if self.journeys and self.journeys.couriers and self.journeys.couriers.holds(actor):
            raise RouteViolation("Courier must complete or end the entrusted mission")
        target = self._target(origin, candidate)
        route = self._routes.get((origin,target))
        if route is None or not route.open:
            raise RouteViolation("Route is unknown or closed")
        if minutes < route.minutes:
            raise RouteViolation("Elapsed time cannot cover this route")
        return route

    def authorize_player_move(self, action, destination):
        """Trusted caller explicitly approves one human action and route.

        No model, NPC or substring heuristic may issue this permission.
        The interactive caller must establish actual user intent. Direct
        apply_delta calls remain trusted diagnostic operations.
        """
        if not isinstance(action,str) or not action.strip() or len(action)>16000:
            raise RouteViolation("Exact nonempty player action required")
        with self.world.lock:
            if self._closed or self._active is not None or self._player_permit is not None:
                raise RouteViolation("Another route authorization is active")
            origin=self._origin(self.world.player_name)
            if self.physical is not None and self.physical.movement_blocked(self.world.player_name):
                raise RouteViolation("Reviewed physical injury prevents movement")
            target=self._target(origin,destination)
            route=self._routes.get((origin,target))
            if route is None or not route.open:
                raise RouteViolation("Route is unknown or closed")
            self._player_permit=(action.strip(),origin,target)
            return route

    def take_player_move(self, action):
        """Consume once, even on mismatch or a newly blocked route."""
        with self.world.lock:
            permit,self._player_permit=self._player_permit,None
            if permit is None:
                return None
            expected,origin,target=permit
            route=self._routes.get((origin,target))
            if (action.strip()!=expected or self._origin(self.world.player_name)!=origin
                or route is None or not route.open):
                return None
            return route

    @property
    def last_rejection(self):
        with self.world.lock:
            return dict(self._last_rejection) if self._last_rejection else None

    def review_foreground(self, delta, actor, approved_target):
        """Return a rejection reason or None at the actual resolver boundary.

        Must run in the same world lock as apply_delta. A rejected proposal
        is never partially committed or sent to the player as a world event.
        NPC movement is subject to routes/time too; remote NPCs cannot alter
        the player's inventory or status through the native global fields.
        """
        with self.world.lock:
            try:
                route=self._inspect_delta(delta,actor)
                if actor==self.world.player_name and route is not None and route.destination!=approved_target:
                    raise RouteViolation("Movement not authorized by the player")
                if (actor!=self.world.player_name and self._origin(actor)!=self.world.player_location_id
                    and any(delta.get(k) for k in ("add_inventory","remove_inventory","player_status"))):
                    raise RouteViolation("Remote NPC cannot directly modify player state")
            except RouteViolation as err:
                self._last_rejection={"actor":actor,"reason":str(err),"minute":self.world.clock_minutes}
                return str(err)
            return None

    def _apply_delta(self, delta, *, acting_entity, narrative_event, record_in_narrative_log=True):
        with self.world.lock:
            route = self._inspect_delta(delta,acting_entity)
            if route is None:
                return self._original_delta(delta, acting_entity=acting_entity,
                    narrative_event=narrative_event,
                    record_in_narrative_log=record_in_narrative_log)
            if self._active is not None:
                raise RouteViolation("Nested unresolved movement")
            origin,target=route.origin,route.destination
            self._active = (acting_entity,origin,target,self.world.clock_minutes,route.minutes)
            try:
                # The stock resolver advances native world time before invoking
                # move_entity. Pass the exact canonical ID, not fuzzy names.
                return self._original_delta(dict(delta,move_to=target),
                    acting_entity=acting_entity,narrative_event=narrative_event,
                    record_in_narrative_log=record_in_narrative_log)
            finally:
                self._active = None

    def _move_entity(self, entity_name, target_location_id_or_name):
        with self.world.lock:
            if self._closed or self._active is None:
                raise RouteViolation("Direct movement has no resolved time or route")
            actor,origin,target,started,duration = self._active
            if (entity_name != actor or self._origin(actor) != origin
                or target_location_id_or_name != target
                or self.world.clock_minutes - started < duration):
                raise RouteViolation("Movement does not match the authorized delta")
            return self._original_move(entity_name,target)

    def local_political_report(self,actor,result,location):
        from integrations.adventure_political import local_report
        with self.world.lock:
            return local_report(self.world,actor,result,location)

    def control_is(self,value,location,npc_name):
        from integrations.adventure_offscreen import control_is
        return control_is(self.world,value,location,npc_name)

    def mandate_is(self,value,location,npc_name):
        from integrations.adventure_offscreen import mandate_is
        return mandate_is(self.world,value,location,npc_name)

    def shipment_delivered(self,value,location):
        from integrations.adventure_offscreen import shipment_delivered
        return shipment_delivered(self.world,value,location)

    def stock_condition(self,key,value,location):
        from integrations.adventure_offscreen import stock_condition
        return stock_condition(self.world,key,value,location)

    def advance_timed(self,director):
        from integrations.adventure_offscreen import advance_timed
        if director._ledger is not self.world or self._closed:
            raise RouteViolation("Mismatched timed director")
        try:
            return advance_timed(director)
        except Exception:
            # Even if the native caller catches an exception, do not allow
            # publication of a partially mutated candidate.
            with self.world.lock:
                self._last_rejection={"actor":"StoryDirector","reason":"Timed resolution failed",
                                      "minute":self.world.clock_minutes}
            raise

    def choose_warm(self,director,npc):
        from integrations.adventure_offscreen import choose
        if director._ledger is not self.world or self._closed:
            raise RouteViolation("Mismatched offscreen director")
        return choose(director,npc)

    def resolve_warm(self,director,actor,move,action,location):
        from integrations.adventure_offscreen import resolve
        if director is None or director._ledger is not self.world or self._closed:
            raise RouteViolation("Mismatched offscreen director")
        try:
            return resolve(director,actor,move,action,location)
        except Exception:
            with self.world.lock:
                self._last_rejection={"actor":actor,"reason":"Offscreen resolution failed",
                                      "minute":self.world.clock_minutes}
            raise

    def snapshot_routes(self):
        with self.world.lock:
            if self._last_rejection is not None:
                raise RouteViolation("Unresolved rejected proposal; restore last approved checkpoint")
            if self._player_permit is not None or self._active is not None:
                raise RouteViolation("Cannot save an unconsumed player movement permit")
            return [{"origin":r.origin,"destination":r.destination,
                     "minutes":r.minutes,"open":r.open}
                    for _,r in sorted(self._routes.items())]

    def close(self):
        with self.world.lock:
            if self._closed:
                return
            if self._active is not None:
                raise RouteViolation("Cannot remove an active movement guard")
            if self.journeys is not None:
                self.journeys.close()
            if self.physical is not None:
                self.physical.close()
            self.world.apply_delta = self._original_delta
            self.world.move_entity = self._original_move
            self.world.record_player_action = self._original_player_action
            self.world._edward_route_binding = None
            self._player_permit = None
            self._closed = True
