"""Reviewed capabilities and lasting injuries on existing Adventure state.

Legacy status semantics (established/conditional/unestablished/forbidden)
are retained. Native StockFlowLedger owns all quantities. This is a
trusted adjudication boundary, not a damage formula or model tool.
"""
from __future__ import annotations

from dataclasses import dataclass,asdict,replace,field
import math
import json
import hashlib
import copy
from integrations.adventure_routes import RouteBinding,RouteViolation
from integrations.adventure_resources import ResourceBinding
from integrations.adventure_transport import _identity

STATUSES={"established","conditional","unestablished","forbidden"}

def _text(x,n=256):
    return isinstance(x,str) and bool(x.strip()) and x==x.strip() and len(x)<=n

def _cost(x):
    return isinstance(x,dict) and all(_text(k) and type(v) in (float,int)
        and math.isfinite(v) and v>0 for k,v in x.items())

@dataclass(frozen=True)
class Attempt:
    id:str
    actor:str
    ability:str
    target:str|None
    controller:str
    action:str
    evidence:str
    place:str
    minute:int

@dataclass(frozen=True)
class Injury:
    id:str
    attempt:str
    actor:str
    description:str
    blocks:tuple[str,...]
    prevents_movement:bool
    evidence:str
    minute:int
    earliest_recovery:int
    recovered:int|None=None
    recovery_evidence:str|None=None


class PhysicalBinding:
    def __init__(self,routes,resources,profiles,*,scope):
        if (scope!="synthetic" or not isinstance(routes,RouteBinding)
            or not isinstance(resources,ResourceBinding) or resources.world is not routes.world
            or routes._closed or resources._closed or routes.physical is not None):
            raise ValueError("Expected active native route and stock bindings")
        self.routes=routes
        self.resources=resources
        self.world=routes.world
        self._profiles={}
        self._attempts={}
        self._injuries={}
        self._permit=None
        self._closed=False
        self._broken=False
        if not isinstance(profiles,dict) or not profiles:
            raise ValueError("Authored physical profiles required")
        holders=set()
        for actor,p in profiles.items():
            if (not self._exists(actor) or not isinstance(p,dict)
                or set(p)!={"holder","abilities"} or not _text(p["holder"])
                or p["holder"] in holders or not isinstance(p["abilities"],dict)):
                raise ValueError("Invalid actor profile")
            holders.add(p["holder"])
            for ability,a in p["abilities"].items():
                if (not _text(ability) or not isinstance(a,dict)
                    or set(a)!={"status","source","limits","cost"}
                    or a["status"] not in STATUSES or not _text(a["source"])
                    or not isinstance(a["limits"],str) or len(a["limits"])>4000
                    or not _cost(a["cost"])):
                    raise ValueError("Invalid source-backed capability")
            self._profiles[actor]=copy.deepcopy(p)
        routes.physical=self

    def _exists(self,actor):
        if not _text(actor) or actor.lower()=="all":
            return False
        if actor==self.world.player_name:
            return True
        rec=self.world.get_npc(actor)
        return rec is not None and rec.name==actor

    def _active(self):
        if self._closed or self._broken:
            raise ValueError("Physical session requires restore")
        self.resources._require_active()

    def injuries(self,actor):
        with self.world.lock:
            self._active()
            return tuple(i for _,i in sorted(self._injuries.items())
                         if i.actor==actor and i.recovered is None)

    def movement_blocked(self,actor):
        return any(i.prevents_movement for i in self.injuries(actor))

    def eligibility(self,actor,ability,controller):
        """Known ability != automatic success. No invented capability defaults."""
        with self.world.lock:
            self._active()
            if not self._exists(actor):
                return {"status":"rejected","reason":"unknown_actor"}
            expected="player" if actor==self.world.player_name else "world"
            if controller!=expected:
                return {"status":"rejected","reason":"controller_mismatch"}
            if self.routes._origin(actor).startswith("edward_transit_"):
                return {"status":"rejected","reason":"in_transit"}
            p=self._profiles.get(actor,{})
            a=p.get("abilities",{}).get(ability)
            if a is None:
                return {"status":"rejected","reason":"ability_not_established"}
            if a["status"]=="conditional":
                return {"status":"needs_resolution","limits":a["limits"]}
            if a["status"]!="established":
                return {"status":"rejected","reason":a["status"]}
            if any(ability in i.blocks for i in self.injuries(actor)):
                return {"status":"rejected","reason":"injury_blocks_ability"}
            if any(self.resources.ledger.stock(p["holder"],k)<v for k,v in a["cost"].items()):
                return {"status":"rejected","reason":"insufficient_resources"}
            return {"status":"eligible","limits":a["limits"],"outcome_guaranteed":False}

    def authorize_player(self,*,id,ability,target,action):
        """Trusted UI/director establishes user's exact decision. Never infer it."""
        with self.world.lock:
            self._active()
            if (not _identity(id) or id in self._attempts or self._permit is not None
                or not _text(ability) or not _text(action,16000)
                or (target is not None and not self._exists(target))):
                raise ValueError("Invalid one-shot player capability permission")
            self._permit=(id,ability,target,action)

    def attempt(self,*,id,actor,ability,target,controller,action,evidence):
        """Spend an established attempt's authored costs once, not its outcome.

        This is a trusted reviewed action; do not expose to an arbitrary LLM.
        A targeted attempt requires actual shared place. Reach, line of sight,
        defenses and the outcome itself require separate human/director review.
        """
        from concordia.contrib.components.game_master.stock_flow_ledger import Recipe,InsufficientStockError
        with self.world.lock:
            self._active()
            if (not _identity(id) or not _text(action,16000) or not _text(evidence)
                or not _text(ability) or not self._exists(actor)
                or (target is not None and (not self._exists(target) or target==actor))):
                raise ValueError("Invalid reviewed attempt")
            old=self._attempts.get(id)
            if old:
                if (old.actor,old.ability,old.target,old.controller,old.action,old.evidence)!=(
                    actor,ability,target,controller,action,evidence):
                    raise ValueError("Conflicting attempt replay")
                return old
            if len(self._attempts)>=512:
                raise ValueError("Diagnostic attempt capacity reached")
            if actor==self.world.player_name:
                permit,self._permit=self._permit,None
                if permit!=(id,ability,target,action):
                    raise ValueError("No matching player decision")
            result=self.eligibility(actor,ability,controller)
            if result["status"]!="eligible":
                raise ValueError("Capability not eligible: "+str(result))
            place=self.routes._origin(actor)
            if target is not None and self.routes._origin(target)!=place:
                raise ValueError("Target not in actual shared place")
            p=self._profiles[actor]
            cost=p["abilities"][ability]["cost"]
            if cost:
                try:
                    self.resources.apply_resolved({"kind":"produce","holder":p["holder"],
                        "recipe":Recipe("attempt:"+ability,dict(cost),{}),"batches":1,
                        "evidence":evidence})
                except InsufficientStockError as err:
                    raise ValueError("Insufficient resources for attempt") from err
                except Exception:
                    self._broken=True
                    raise
            a=Attempt(id,actor,ability,target,controller,action,evidence,place,self.world.clock_minutes)
            self._attempts[id]=a
            return a

    def record_injury(self,*,id,attempt,description,blocks,prevents_movement,
                      evidence,min_recovery_minutes):
        """Trusted outcome separately reviewed; not inferred from an attempt."""
        with self.world.lock:
            self._active()
            a=self._attempts.get(attempt)
            if (not _identity(id) or a is None or a.target is None
                or not _text(description,4000) or not _text(evidence)
                or not isinstance(blocks,(list,tuple)) or any(not _text(b) for b in blocks)
                or len(set(blocks))!=len(blocks) or type(prevents_movement) is not bool
                or type(min_recovery_minutes) is not int or not 1<=min_recovery_minutes<=525600):
                raise ValueError("Invalid reviewed injury")
            old=self._injuries.get(id)
            if old:
                if (old.attempt,old.description,old.blocks,old.prevents_movement,old.evidence,
                    old.earliest_recovery-old.minute)!=(attempt,description,tuple(sorted(blocks)),
                    prevents_movement,evidence,min_recovery_minutes):
                    raise ValueError("Conflicting injury replay")
                return old
            if len(self._injuries)>=512:
                raise ValueError("Diagnostic injury capacity reached")
            # This diagnostic resolves outcomes at the same stopped boundary
            # as the attempt. Delayed projectiles need a real future event.
            if (a.minute!=self.world.clock_minutes or self.routes._origin(a.actor)!=a.place
                or self.routes._origin(a.target)!=a.place):
                raise ValueError("Injury outcome no longer at attempt boundary")
            now=self.world.clock_minutes
            i=Injury(id,attempt,a.target,description,tuple(sorted(blocks)),prevents_movement,
                evidence,now,now+min_recovery_minutes)
            self._injuries[id]=i
            return i

    def recover(self,id,*,evidence):
        """Time alone never erases a wound. Requires a reviewed recovery."""
        with self.world.lock:
            self._active()
            i=self._injuries[id]
            if not _text(evidence):
                raise ValueError("Reviewed recovery evidence required")
            if i.recovered is not None:
                if i.recovery_evidence!=evidence:
                    raise ValueError("Conflicting recovery replay")
                return i
            if self.world.clock_minutes<i.earliest_recovery:
                raise ValueError("Recovery too early")
            i=replace(i,recovered=self.world.clock_minutes,recovery_evidence=evidence)
            self._injuries[id]=i
            return i

    def snapshot(self):
        with self.world.lock:
            self._active()
            if self._permit is not None:
                raise ValueError("Pending player ability permission")
            return {"schema":1,"scope":"synthetic","minute":self.world.clock_minutes,
                "profiles":copy.deepcopy(self._profiles),
                "attempts":[asdict(a) for _,a in sorted(self._attempts.items())],
                "injuries":[asdict(i) for _,i in sorted(self._injuries.items())]}

    @classmethod
    def restore(cls,routes,resources,packet,*,scope):
        if (scope!="synthetic" or packet.get("scope")!=scope or packet.get("schema")!=1
            or packet.get("minute")!=routes.world.clock_minutes):
            raise ValueError("Invalid physical checkpoint")
        bound=cls(routes,resources,packet["profiles"],scope=scope)
        try:
            now=bound.world.clock_minutes
            for raw in packet["attempts"]:
                a=Attempt(**raw)
                expected="player" if a.actor==bound.world.player_name else "world"
                if (not _identity(a.id) or a.id in bound._attempts or a.controller!=expected
                    or bound._profiles.get(a.actor,{}).get("abilities",{}).get(a.ability,{}).get("status")!="established"
                    or not _text(a.action,16000) or not _text(a.evidence)
                    or (a.target is not None and (not bound._exists(a.target) or a.target==a.actor))
                    or bound.world.get_location(a.place) is None or a.place.startswith("edward_transit_")
                    or type(a.minute) is not int or not 0<=a.minute<=now):
                    raise ValueError("Invalid saved ability attempt")
                bound._attempts[a.id]=a
            for raw in packet["injuries"]:
                i=Injury(**(raw|{"blocks":tuple(raw["blocks"])}))
                a=bound._attempts.get(i.attempt)
                if (not _identity(i.id) or i.id in bound._injuries or a is None
                    or i.actor!=a.target or i.minute!=a.minute
                    or not _text(i.description,4000) or not _text(i.evidence)
                    or any(not _text(b) for b in i.blocks) or len(set(i.blocks))!=len(i.blocks)
                    or type(i.prevents_movement) is not bool
                    or type(i.earliest_recovery) is not int
                    or not 1<=i.earliest_recovery-i.minute<=525600
                    or (i.recovered is None and i.recovery_evidence is not None)
                    or (i.recovered is not None and (type(i.recovered) is not int
                        or not i.earliest_recovery<=i.recovered<=now or not _text(i.recovery_evidence)))):
                    raise ValueError("Invalid saved injury")
                bound._injuries[i.id]=i
            if len(bound._attempts)>512 or len(bound._injuries)>512:
                raise ValueError("Oversized physical checkpoint")
            return bound
        except Exception:
            bound.close()
            raise

    def close(self):
        with self.world.lock:
            self._closed=True
            self._permit=None
            if self.routes.physical is self:
                self.routes.physical=None


PHYSICAL_REPORT_KEY="OwnPhysicalCondition"


def own_physical_report(world,actor):
    """Read-only native NPC context, never a world effect or a second ledger.

    Resolve the binding at call time (including after cold rehydration and
    checkpoint restore). Concordia evaluates components on worker threads;
    do not block on a world lock which the calling thread might hold.
    """
    if actor==world.player_name:
        raise ValueError("Physical decision report is NPC-only")
    lock=world.lock
    if not lock.acquire(blocking=False):
        return "Own physical information temporarily unavailable; do not assume capability or resources."
    try:
        routes=getattr(world,"_edward_route_binding",None)
        bound=getattr(routes,"physical",None)
        if bound is None or bound._closed or bound._broken or actor not in bound._profiles:
            return "Own physical profile unavailable; do not assume capability or resources."
        bound._active()
        profile=bound._profiles[actor]
        abilities={}
        resource_keys=set()
        for name,ability in sorted(profile["abilities"].items()):
            # Unknown or forbidden powers are not supplied as knowledge.
            if ability["status"] not in ("established","conditional"):
                continue
            resource_keys.update(ability["cost"])
            verdict=bound.eligibility(actor,name,"world")
            abilities[name]={"status":ability["status"],"limits":ability["limits"],
                             "cost":ability["cost"],"eligibility":verdict["status"],
                             "reason":verdict.get("reason")}
        stock={key:bound.resources.ledger.stock(profile["holder"],key)
               for key in sorted(resource_keys)}
        wounds=[{"blocks":[a for a in i.blocks if a in abilities],"prevents_movement":i.prevents_movement}
                for i in bound.injuries(actor)]
        # Deliberately omit evidence, source IDs, hidden injury cause and
        # exact future recovery deadlines. No other actor's profile/stock.
        packet={"abilities":abilities,"own_resources":stock,"active_injury_limits":wounds,
                "movement_blocked":bound.movement_blocked(actor)}
        return ("Your own physical condition (attempt eligibility is not success; "
                "unlisted capabilities are not established):\n"+
                json.dumps(packet,ensure_ascii=False,sort_keys=True,allow_nan=False))
    finally:
        lock.release()


def make_own_physical_component(world,actor):
    """Configure the pinned upstream ReportFunction, not a bespoke agent."""
    if actor==world.player_name:
        raise ValueError("Physical decision report is NPC-only")
    from concordia.components.agent.report_function import ReportFunction
    return ReportFunction(function=lambda:own_physical_report(world,actor),
                          pre_act_label="Own physical condition")



@dataclass(frozen=True)
class NpcPhysicalProposal:
    """A native actor's choice, not a hit, wound or observation."""
    id:str
    actor:str
    target:str|None
    allowed:tuple[str,...]
    eligible:tuple[str,...]
    selected:str|None
    place:str
    minute:int
    condition_sha256:str
    binding:object=field(repr=False,compare=False)


def _choice_boundary(bound,actor,target,allowed):
    """Call under the original world lock; only the actor's own state."""
    bound._active()
    if actor==bound.world.player_name or actor not in bound._profiles:
        raise ValueError("Expected profiled world-controlled NPC")
    if target is not None and (not bound._exists(target) or target==actor):
        raise ValueError("Invalid encounter target")
    place=bound.routes._origin(actor)
    if place.startswith("edward_transit_") or (
        target is not None and bound.routes._origin(target)!=place):
        raise ValueError("Encounter requires actual shared place")
    eligible=tuple(a for a in allowed
                   if bound.eligibility(actor,a,"world")["status"]=="eligible")
    digest=hashlib.sha256(own_physical_report(bound.world,actor).encode("utf-8")).hexdigest()
    return eligible,place,bound.world.clock_minutes,digest


def propose_npc_physical_attempt(sim,*,id,actor,target,allowed,scope):
    """Native choice on a stopped synthetic encounter, no world mutation.

    Trusted encounter caller supplies actual observed target and allowable
    techniques; the original actor selects or declines. Caller must keep
    the simulation stopped (as for checkpoint capture). A candidate may
    not discover targets, authorize the player or establish an outcome.
    """
    if scope!="synthetic":
        raise ValueError("Canonical physical choice not enabled")
    from examples.adventure.adventure_prefab import AdventureSimulation
    from concordia.typing.entity import choice_action_spec
    if not isinstance(sim,AdventureSimulation):
        raise TypeError("Expected original Adventure simulation")
    if (not _identity(id) or not _text(actor) or not isinstance(allowed,(tuple,list))
        or len(allowed)>20 or any(not _text(a) for a in allowed)
        or len(set(allowed))!=len(allowed)):
        raise ValueError("Expected distinct trusted encounter techniques")
    allowed=tuple(sorted(allowed))
    world=sim.ledger
    with world.lock:
        bound=getattr(getattr(world,"_edward_route_binding",None),"physical",None)
        if not isinstance(bound,PhysicalBinding):
            raise ValueError("No active physical binding")
        if id in bound._attempts:
            raise ValueError("Existing attempt requires exact replay, not new NPC deliberation")
        boundary=_choice_boundary(bound,actor,target,allowed)
        eligible,place,minute,digest=boundary
        npc=sim.roster.get_live_entity(actor)
        if npc is None or npc.name!=actor or PHYSICAL_REPORT_KEY not in npc.get_all_context_components():
            raise ValueError("Expected actual live NPC with own-state component")
    selected=None
    if eligible:
        options={"Attempt technique: "+a:a for a in eligible}
        options["Decline all listed techniques."]=None
        # Original ConcatActComponent chooses from exact options. Never
        # parse free narrative as an effect, or infer the user's permission.
        scene="The confirmed encounter target is "+target+"." if target else "No external target is assigned."
        spec=choice_action_spec(
            call_to_action=("PHYSICAL_ENCOUNTER_CHOICE: "+scene+" Based on your own goals, condition and "
                            "observations, choose one attempted technique or decline. "
                            "Eligibility does not guarantee success. Do not decide another person's action."),
            options=tuple(options),tag="diagnostic-physical-choice")
        result=npc.act(spec)
        if result not in options:
            raise ValueError("Native actor returned an unknown encounter choice")
        selected=options[result]
    with world.lock:
        if (getattr(getattr(world,"_edward_route_binding",None),"physical",None) is not bound
            or sim.roster.get_live_entity(actor) is not npc
            or _choice_boundary(bound,actor,target,allowed)!=boundary):
            raise ValueError("Stale physical choice; restore stopped boundary")
        return NpcPhysicalProposal(id,actor,target,allowed,eligible,selected,place,minute,digest,bound)


def execute_npc_physical_proposal(bound,proposal,*,id,evidence):
    """Trusted resolver bridge: use the existing attempt and native Recipe.

    A decline is not a world event and consumes no stock or time. A chosen
    attempt has the existing exact replay contract. No automatic damage.
    """
    if not isinstance(bound,PhysicalBinding) or not isinstance(proposal,NpcPhysicalProposal):
        raise TypeError("Expected reviewed synthetic physical proposal")
    if proposal.binding is not bound:
        raise ValueError("Proposal belongs to a different physical session")
    if id!=proposal.id or not _identity(id) or not _text(evidence):
        raise ValueError("Exact proposal identity and evidence required")
    with bound.world.lock:
        bound._active()
        if proposal.actor==bound.world.player_name:
            raise ValueError("NPC choice cannot control the player")
        selected=proposal.selected
        if selected is not None and selected not in proposal.eligible:
            raise ValueError("Choice not in eligible techniques")
        if selected is None and id in bound._attempts:
            raise ValueError("Decline conflicts with existing attempt")
        args=dict(id=id,actor=proposal.actor,ability=selected,target=proposal.target,
                  controller="world",action="Attempt technique: "+str(selected),evidence=evidence)
        if selected is not None and id in bound._attempts:
            return bound.attempt(**args)
        if _choice_boundary(bound,proposal.actor,proposal.target,proposal.allowed)!=(
            proposal.eligible,proposal.place,proposal.minute,proposal.condition_sha256):
            raise ValueError("Stale physical proposal; no stock spent")
        if selected is None:
            return None
        return bound.attempt(**args)
