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
        self._closed = False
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
            if not self._routes:
                raise RouteViolation("At least one confirmed route is required")
            self._original_delta = world.apply_delta
            self._original_move = world.move_entity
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

    def _apply_delta(self, delta, *, acting_entity, narrative_event, record_in_narrative_log=True):
        if not isinstance(delta, Mapping):
            raise RouteViolation("Invalid world delta")
        with self.world.lock:
            if self._closed:
                raise RouteViolation("Route binding is closed")
            # Native frontier may propose new locations, but a model delta
            # cannot authorize a new physical route. Trusted map updates
            # should use a separate reviewed path.
            if delta.get("new_exits"):
                raise RouteViolation("Unreviewed map change")
            minutes = delta.get("advance_minutes", 2)
            if type(minutes) is not int or minutes < 1:
                raise RouteViolation("Invalid elapsed world time")
            candidate = delta.get("move_to")
            if candidate is None or candidate == "":
                return self._original_delta(delta, acting_entity=acting_entity,
                    narrative_event=narrative_event,
                    record_in_narrative_log=record_in_narrative_log)
            if self._active is not None:
                raise RouteViolation("Nested unresolved movement")
            origin = self._origin(acting_entity)
            target = self._target(origin, candidate)
            route = self._routes.get((origin,target))
            if route is None or not route.open:
                raise RouteViolation("Route is unknown or closed")
            if minutes < route.minutes:
                raise RouteViolation("Elapsed time cannot cover this route")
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

    def snapshot_routes(self):
        with self.world.lock:
            return [{"origin":r.origin,"destination":r.destination,
                     "minutes":r.minutes,"open":r.open}
                    for _,r in sorted(self._routes.items())]

    def close(self):
        with self.world.lock:
            if self._closed:
                return
            if self._active is not None:
                raise RouteViolation("Cannot remove an active movement guard")
            self.world.apply_delta = self._original_delta
            self.world.move_entity = self._original_move
            self.world._edward_route_binding = None
            self._closed = True
