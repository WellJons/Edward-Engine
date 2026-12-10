"""Trusted leg requirements backed by original native StockFlowLedger.

No numerical balance duplicated. No LLM-derived ability, speed or cost.
"""
from __future__ import annotations

import math
from integrations.adventure_routes import RouteBinding,RouteViolation
from integrations.adventure_resources import ResourceBinding


def _name(value):
    return isinstance(value,str) and bool(value.strip()) and value==value.strip() and len(value)<=256


class TravelPolicy:
    def __init__(self,routes,resources,requirements,mobility,*,scope):
        if (scope!="synthetic" or not isinstance(routes,RouteBinding)
            or not isinstance(resources,ResourceBinding) or resources.world is not routes.world
            or resources._closed):
            raise RouteViolation("Expected same native resource and route bindings")
        self.routes=routes
        self.resources=resources
        self._requirements={}
        self._mobility={}
        for rule in requirements:
            if not isinstance(rule,dict) or set(rule)!={"origin","destination","mode","provisions"}:
                raise RouteViolation("Invalid authored travel requirement")
            key=(rule["origin"],rule["destination"])
            if key not in routes.routes or key in self._requirements or not _name(rule["mode"]):
                raise RouteViolation("Unknown or duplicate physical leg")
            supplies=rule["provisions"]
            if not isinstance(supplies,dict) or any(
                not _name(k) or type(v) not in (int,float) or not math.isfinite(v) or v<=0
                for k,v in supplies.items()):
                raise RouteViolation("Invalid authored travel provisions")
            self._requirements[key]=(rule["mode"],dict(supplies))
        if not isinstance(mobility,dict):
            raise RouteViolation("Expected trusted actor mobility profiles")
        holders=set()
        for actor,profile in mobility.items():
            if (not _name(actor) or routes.world.get_npc(actor) is None
                or not isinstance(profile,dict) or set(profile)!={"holder","modes"}
                or not _name(profile["holder"]) or profile["holder"] in holders
                or not isinstance(profile["modes"],list)
                or any(not _name(x) for x in profile["modes"])
                or len(set(profile["modes"]))!=len(profile["modes"])):
                raise RouteViolation("Invalid actor mobility profile")
            holders.add(profile["holder"])
            self._mobility[actor]=(profile["holder"],tuple(sorted(profile["modes"])))

    def pay_departure(self,actor,route):
        from concordia.contrib.components.game_master.stock_flow_ledger import Recipe,InsufficientStockError
        with self.routes.world.lock:
            self.resources._require_active()
            required=self._requirements.get((route.origin,route.destination))
            profile=self._mobility.get(actor)
            if required is None or profile is None or required[0] not in profile[1]:
                return False
            mode,provisions=required
            if not provisions:
                return True
            try:
                # The original recipe operation checks ALL inputs before
                # consuming any stock. No partial batches or resource grants.
                self.resources.apply_resolved({"kind":"produce","holder":profile[0],
                    "recipe":Recipe("travel:"+mode,dict(provisions),{}),"batches":1,
                    "evidence":f"scheduled departure:{actor}:{route.origin}:{route.destination}"})
            except InsufficientStockError:
                return False
            return True

    def snapshot(self):
        return {"schema":1,"scope":"synthetic",
                "requirements":[{"origin":a,"destination":b,"mode":mode,
                    "provisions":dict(supplies)} for (a,b),(mode,supplies) in sorted(self._requirements.items())],
                "mobility":{a:{"holder":holder,"modes":list(modes)}
                    for a,(holder,modes) in sorted(self._mobility.items())}}

    @classmethod
    def restore(cls,routes,resources,packet,*,scope):
        if packet.get("schema")!=1 or packet.get("scope")!=scope:
            raise RouteViolation("Invalid travel policy checkpoint")
        return cls(routes,resources,packet["requirements"],packet["mobility"],scope=scope)
