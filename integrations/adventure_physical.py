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

def _body_parts(x):
    return isinstance(x,(tuple,list)) and all(_text(v,120) for v in x) and len(set(x))==len(x)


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
    attempt:str|None
    actor:str
    description:str
    blocks:tuple[str,...]
    prevents_movement:bool
    evidence:str
    minute:int
    earliest_recovery:int|None
    recovered:int|None=None
    recovery_evidence:str|None=None
    kind:str="injury"
    origin:str|None=None
    lost_parts:tuple[str,...]=()


# These records link existing attempts; they do not own resources or time.
CONTACT_RESULTS={"blocked","avoided","contact","partial_contact"}


@dataclass(frozen=True)
class Reaction:
    incoming:str
    id:str
    actor:str
    ability:str|None
    controller:str
    action:str
    cue:str
    evidence:str
    place:str
    minute:int
    reflex_id:str|None=None
    involuntary_reason:str|None=None


@dataclass(frozen=True)
class InteractionRule:
    """Trusted, narrow source-backed law, not an inferred power rating."""
    id:str
    attacker:str
    attack:str
    defender:str
    defense:str|None
    requires:tuple[str,...]
    result:str
    source:str


@dataclass(frozen=True)
class ExchangeOutcome:
    incoming:str
    response:str
    result:str
    evidence:str
    rule:InteractionRule|None
    facts:tuple[tuple[str,str],...]
    place:str
    minute:int


@dataclass(frozen=True)
class WitnessReceipt:
    """One explicitly reviewed local observation queued natively."""
    incoming:str
    viewer:str
    place:str
    minute:int
    text:str
    evidence:str


@dataclass(frozen=True)
class DeathReceipt:
    """Reviewed terminal consequence; native NPC tier owns life state."""
    id:str
    actor:str
    incoming:str|None
    injury:str
    evidence:str
    place:str
    minute:int


def deceased(world,actor):
    if actor==world.player_name:
        physical=getattr(getattr(world,"_edward_route_binding",None),"physical",None)
        return physical is not None and actor in physical._deaths
    rec=world.get_npc(actor)
    return rec is not None and rec.tier.value=="dead"


class PhysicalBinding:
    def __init__(self,routes,resources,profiles,*,scope,_controller_epochs=()):
        if (scope!="synthetic" or not isinstance(routes,RouteBinding)
            or not isinstance(resources,ResourceBinding) or resources.world is not routes.world
            or routes._closed or resources._closed or routes.physical is not None):
            raise ValueError("Expected active native route and stock bindings")
        self.routes=routes
        self.resources=resources
        self.world=routes.world
        self._controller_epochs=copy.deepcopy(list(_controller_epochs))
        self._profiles={}
        self._attempts={}
        self._injuries={}
        self._reactions={}
        self._outcomes={}
        self._witnesses={}
        self._deaths={}
        self._advancements={}
        self._permit=None
        self._response_permit=None
        self._reflex_dispatch=None
        self._closed=False
        self._broken=False
        if not isinstance(profiles,dict) or not profiles:
            raise ValueError("Authored physical profiles required")
        holders=set()
        for actor,p in profiles.items():
            if (not self._exists(actor) or not isinstance(p,dict)
                or set(p)-{"reflexes"}!={"holder","abilities"} or not _text(p["holder"])
                or p["holder"] in holders or not isinstance(p["abilities"],dict)):
                raise ValueError("Invalid actor profile")
            holders.add(p["holder"])
            for ability,a in p["abilities"].items():
                if not _text(ability) or not self._ability_valid(a):
                    raise ValueError("Invalid source-backed capability")
            reflexes=p.get("reflexes",{})
            if (not isinstance(reflexes,dict) or len(reflexes)>32
                or (actor==self.world.player_name and reflexes and not self._controller_epochs)):
                raise ValueError("Only NPCs may have configured diagnostic reflexes")
            cue_kinds=set()
            for rid,rule in reflexes.items():
                if (not _identity(rid) or not isinstance(rule,dict)
                    or set(rule)!={"cue_kind","ability","source"}
                    or not _text(rule["cue_kind"]) or rule["cue_kind"] in cue_kinds
                    or not _text(rule["source"]) or not _text(rule["ability"])
                    or p["abilities"].get(rule["ability"],{}).get("status")!="established"):
                    raise ValueError("Invalid source-backed trained reflex")
                cue_kinds.add(rule["cue_kind"])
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

    @staticmethod
    def _ability_valid(a):
        return (isinstance(a,dict)
                and set(a)-{"requires_stock","requires_body"}=={"status","source","limits","cost"}
                and a["status"] in STATUSES and _text(a["source"])
                and isinstance(a["limits"],str) and len(a["limits"])<=4000
                and _cost(a["cost"]) and _cost(a.get("requires_stock",{}))
                and isinstance(a.get("requires_body",[]),list) and _body_parts(a.get("requires_body",[])))

    def review_advancement(self,*,id,actor,ability,profile,basis,evidence,practice=None):
        """Trusted source-backed acquisition, never an XP/level gate.

        Practice requires an actual earlier established attempt by this
        character; a breakthrough or transformation requires explicit
        reviewed causal evidence. No automatic mastery or divine immunity.
        Existing established techniques stay immutable (a refined technique
        can be added under its own name). Forbidden status cannot be waived
        by practice. These references are synthetic reviewed evidence,
        not verified Notion provenance.
        """
        with self.world.lock:
            self._active()
            if (not _identity(id) or actor not in self._profiles or not _text(ability)
                or not self._ability_valid(profile) or profile["status"]!="established"
                or not profile["limits"].strip()
                or basis not in ("practice","breakthrough","transformation")
                or not _text(evidence)):
                raise ValueError("Invalid reviewed advancement")
            old=self._advancements.get(id)
            if old:
                if (old["actor"],old["ability"],old["after"],old["basis"],old["evidence"],old["practice"])!=(
                    actor,ability,profile,basis,evidence,practice):
                    raise ValueError("Conflicting advancement replay")
                return copy.deepcopy(old)
            if deceased(self.world,actor) or self.routes._origin(actor).startswith("edward_transit_"):
                raise ValueError("Actor cannot acquire a technique at this boundary")
            before=self._profiles[actor]["abilities"].get(ability)
            if before is not None and before["status"] not in ("conditional","unestablished"):
                raise ValueError("Existing established or forbidden technique cannot be overwritten")
            if basis=="practice":
                a=self._attempts.get(practice)
                if (a is None or a.actor!=actor or a.minute>=self.world.clock_minutes
                    or any(r.id==practice for r in self._reactions.values())
                    or any(x["practice"]==practice for x in self._advancements.values())):
                    raise ValueError("Distinct earlier practice by this actor required")
            elif practice is not None:
                raise ValueError("Unexpected practice reference")
            receipt={"id":id,"actor":actor,"ability":ability,"before":copy.deepcopy(before),
                     "after":copy.deepcopy(profile),"basis":basis,"evidence":evidence,
                     "practice":practice,"minute":self.world.clock_minutes}
            self._profiles[actor]["abilities"][ability]=copy.deepcopy(profile)
            self._advancements[id]=receipt
            return copy.deepcopy(receipt)

    def _validate_advancements(self):
        # The final native profile and every recorded before/after must agree.
        # Historical action eligibility is checked against acquisition time.
        for id,x in self._advancements.items():
            actor,ability=x["actor"],x["ability"]
            before=x["before"]
            d=self._deaths.get(actor)
            if (not _identity(id) or x["id"]!=id or actor not in self._profiles
                or not _text(ability) or not self._ability_valid(x["after"])
                or x["after"]["status"]!="established" or not x["after"]["limits"].strip()
                or self._profiles[actor]["abilities"].get(ability)!=x["after"]
                or (before is not None and (not self._ability_valid(before)
                    or before["status"] not in ("conditional","unestablished")))
                or x["basis"] not in ("practice","breakthrough","transformation")
                or not _text(x["evidence"]) or type(x["minute"]) is not int
                or not 0<=x["minute"]<=self.world.clock_minutes
                or (d is not None and x["minute"]>d.minute)
                or sum((y["actor"],y["ability"])==(actor,ability)
                       for y in self._advancements.values())!=1):
                raise ValueError("Invalid saved ability advancement")
            if x["basis"]=="practice":
                a=self._attempts.get(x["practice"])
                if (a is None or a.actor!=actor or a.minute>=x["minute"]
                    or any(r.id==a.id for r in self._reactions.values())
                    or sum(y["practice"]==a.id for y in self._advancements.values())!=1):
                    raise ValueError("Invalid saved practice provenance")
            elif x["practice"] is not None:
                raise ValueError("Invalid saved breakthrough provenance")
            if any(a.actor==actor and a.ability==ability and a.minute<x["minute"]
                   for a in self._attempts.values()):
                raise ValueError("Ability used before reviewed acquisition")

    def injuries(self,actor):
        with self.world.lock:
            self._active()
            return tuple(i for _,i in sorted(self._injuries.items())
                         if i.actor==actor and i.recovered is None)

    def movement_blocked(self,actor):
        return deceased(self.world,actor) or any(i.prevents_movement for i in self.injuries(actor))

    def eligibility(self,actor,ability,controller):
        """Known ability != automatic success. No invented capability defaults."""
        with self.world.lock:
            self._active()
            if not self._exists(actor):
                return {"status":"rejected","reason":"unknown_actor"}
            if deceased(self.world,actor):
                return {"status":"rejected","reason":"actor_deceased"}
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
            injuries=self.injuries(actor)
            if any(set(a.get("requires_body",[])) & set(i.lost_parts) for i in injuries):
                return {"status":"rejected","reason":"missing_required_body_part"}
            if any(ability in i.blocks for i in injuries):
                return {"status":"rejected","reason":"injury_blocks_ability"}
            if any(self.resources.ledger.stock(p["holder"],k)<v for k,v in a.get("requires_stock",{}).items()):
                return {"status":"rejected","reason":"required_stock_unavailable"}
            if any(self.resources.ledger.stock(p["holder"],k)<v for k,v in a["cost"].items()):
                return {"status":"rejected","reason":"insufficient_resources"}
            return {"status":"eligible","limits":a["limits"],"outcome_guaranteed":False}

    def authorize_player(self,*,id,ability,target,action):
        """Trusted UI/director establishes user's exact decision. Never infer it."""
        with self.world.lock:
            self._active()
            if (deceased(self.world,self.world.player_name) or not _identity(id) or id in self._attempts or self._permit is not None
                or self._response_permit is not None or any(r.id==id for r in self._reactions.values())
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
            if not old and any(r.id==id for r in self._reactions.values()):
                raise ValueError("Response identity already used")
            if old:
                if (old.actor,old.ability,old.target,old.controller,old.action,old.evidence)!=(
                    actor,ability,target,controller,action,evidence):
                    raise ValueError("Conflicting attempt replay")
                return old
            if target is not None and deceased(self.world,target):
                raise ValueError("Deceased NPC is not an active encounter target")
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

    def _incoming(self,incoming,actor=None):
        """Actual uninjured primary attempt at the stopped encounter."""
        self._active()
        a=self._attempts.get(incoming)
        if (a is None or a.target is None or (actor is not None and a.target!=actor)
            or any(r.id==incoming for r in self._reactions.values())
            or deceased(self.world,a.actor) or deceased(self.world,a.target)
            or a.minute!=self.world.clock_minutes
            or self.routes._origin(a.actor)!=a.place or self.routes._origin(a.target)!=a.place
            or any(i.attempt==incoming for i in self._injuries.values())):
            raise ValueError("No current primary attempt for this reaction")
        return a

    def authorize_player_response(self,*,incoming,id,ability,action):
        """A separate exact human decision, including explicit refusal."""
        with self.world.lock:
            a=self._incoming(incoming,self.world.player_name)
            if (not _identity(id) or id in self._attempts or incoming in self._reactions
                or any(r.id==id for r in self._reactions.values())
                or self._permit is not None or self._response_permit is not None
                or (ability is not None and not _text(ability)) or not _text(action,16000)):
                raise ValueError("Invalid one-shot player response")
            self._response_permit=(a.id,id,ability,action)

    def respond(self,*,incoming,id,actor,ability,controller,action,cue,evidence,reflex_id=None):
        """Record one witnessed response to an actual incoming attempt.

        Cue is trusted perception, not an omniscient disclosure. The existing
        attempt consumes the response's own resources. A refusal is retained
        without stock mutation. This alone does not determine contact.
        """
        with self.world.lock:
            self._active()
            if (not _identity(id) or not _identity(incoming) or not _text(actor)
                or not _text(action,16000) or not _text(cue,4000) or not _text(evidence)
                or (ability is not None and not _text(ability))):
                raise ValueError("Invalid reviewed response")
            expected="player" if actor==self.world.player_name else "world"
            if controller!=expected:
                raise ValueError("Response controller mismatch")
            old=self._reactions.get(incoming)
            if reflex_id is not None:
                if not _identity(reflex_id):
                    raise ValueError("Invalid trained reflex identity")
                rule=self._profiles.get(actor,{}).get("reflexes",{}).get(reflex_id)
                if (expected!="world" or rule is None or rule["ability"]!=ability
                    or action!="Trained reflex: "+ability):
                    raise ValueError("Invalid trained reflex response")
                if old is None and self._reflex_dispatch!=(incoming,id,actor,reflex_id):
                    raise ValueError("No native reflex dispatch for this response")
            if old is not None:
                if old.involuntary_reason is not None:
                    raise ValueError("Involuntary outcome is not a voluntary response")
                if (old.id,old.actor,old.ability,old.controller,old.action,old.cue,old.evidence,old.reflex_id)!=(
                    id,actor,ability,controller,action,cue,evidence,reflex_id):
                    raise ValueError("Conflicting response replay")
                return old
            a=self._incoming(incoming,actor)
            if id in self._attempts or any(r.id==id for r in self._reactions.values()):
                raise ValueError("Response identity already used")
            if expected=="player":
                permit,self._response_permit=self._response_permit,None
                if permit!=(incoming,id,ability,action):
                    raise ValueError("No matching player response decision")
            elif self._response_permit is not None or self._permit is not None:
                raise ValueError("Pending player decision")
            if ability is not None:
                if expected=="player":
                    self.authorize_player(id=id,ability=ability,target=a.actor,action=action)
                self.attempt(id=id,actor=actor,ability=ability,target=a.actor,
                             controller=controller,action=action,evidence=evidence)
            result=Reaction(incoming,id,actor,ability,controller,action,cue,evidence,
                            a.place,a.minute,reflex_id)
            self._reactions[incoming]=result
            return result

    def record_involuntary_no_response(self,*,incoming,id,reason,evidence):
        """Reviewed absence of a reaction opportunity, not a fictional choice.

        Caller must establish the actual lack of perception or physical
        opportunity. Does not determine contact, injury or death.
        """
        with self.world.lock:
            self._active()
            if (not _identity(id) or not _identity(incoming) or not _text(evidence)
                or reason not in ("unperceived","physically_unable")):
                raise ValueError("Reviewed absence of reaction opportunity required")
            old=self._reactions.get(incoming)
            if old is not None:
                if (old.id,old.involuntary_reason,old.evidence)!=(id,reason,evidence):
                    raise ValueError("Conflicting involuntary response replay")
                return old
            a=self._incoming(incoming,self.world.player_name)
            if (self._permit is not None or self._response_permit is not None
                or id in self._attempts or any(r.id==id for r in self._reactions.values())):
                raise ValueError("Pending player decision or duplicate response")
            result=Reaction(incoming,id,a.target,None,"player",
                "No reaction opportunity.","No actionable cue or physical opportunity.",
                evidence,a.place,a.minute,involuntary_reason=reason)
            self._reactions[incoming]=result
            return result

    def react_to_perceived_cue(self,*,incoming,id,actor,cue_kind,cue,perceived,evidence):
        """Use original Concordia Reflexes for a source-authored NPC response.

        The trusted encounter caller supplies an actual observed signal, not
        an LLM's invented stimulus or a numerical combat score. This is a
        synchronous one-shot local pipeline; no second clock or persistent
        bus. Only the existing response consumes stock and records an attempt.
        No trigger is not a recorded decision to decline.
        """
        from concordia.contrib.pubsub import reflexes,topics
        if (actor==self.world.player_name or not _text(actor)
            or not _identity(incoming) or not _identity(id) or not _text(cue_kind)
            or not _text(cue,4000) or not _text(evidence) or type(perceived) is not bool):
            raise ValueError("Expected NPC and verified cue")
        with self.world.lock:
            self._active()
            configured=self._profiles.get(actor,{}).get("reflexes",{})
            matches=[(rid,rule) for rid,rule in configured.items()
                     if rule["cue_kind"]==cue_kind]
            old=self._reactions.get(incoming)
            if old is not None:
                if not perceived or len(matches)!=1:
                    raise ValueError("Conflicting reflex replay")
                rid,rule=matches[0]
                return self.respond(incoming=incoming,id=id,actor=actor,
                    ability=rule["ability"],controller="world",
                    action="Trained reflex: "+rule["ability"],cue=cue,
                    evidence=evidence,reflex_id=rid)
            self._incoming(incoming,actor)
            if not matches:
                return None
            rid,rule=matches[0]
            ability=rule["ability"]
            if self.eligibility(actor,ability,"world")["status"]!="eligible":
                return None
            # One private non-retaining input channel, exactly one known
            # physical cue. Native ReflexSpec validates the operator data.
            bus=topics.TopicBus(clock=lambda:self.world.clock_minutes,
                                default_retention=topics.Retention.NONE)
            engine=reflexes.Reflexes(bus)
            emitted=[]
            subscription=bus.observable("response").subscribe(lambda m:emitted.append(m))
            try:
                spec=reflexes.ReflexSpec.from_dict({
                    "name":rid,"input":"cue",
                    "pipeline":[{"op":"json_field","path":"perceived"},
                                {"op":"threshold","above":0}],
                    "emit":{"topic":"response","template":"{name}"},
                },allowed_ops={"json_field","threshold"})
                engine.install(spec,owner=actor)
                bus.publish("cue",json.dumps({"perceived":int(perceived)}),
                            source="reviewed-perception")
                if not perceived:
                    if emitted or engine.stats(rid)["fires"]!=0:
                        raise ValueError("Unperceived cue fired a native reflex")
                    return None
                if (len(emitted)!=1 or emitted[0].source!=actor
                    or emitted[0].payload!=rid or engine.stats(rid)["fires"]!=1):
                    raise ValueError("Native reflex did not emit exactly one response")
            finally:
                subscription.dispose()
                engine.close()
                bus.close()
            self._reflex_dispatch=(incoming,id,actor,rid)
            try:
                return self.respond(incoming=incoming,id=id,actor=actor,ability=ability,
                    controller="world",action="Trained reflex: "+ability,cue=cue,
                    evidence=evidence,reflex_id=rid)
            finally:
                self._reflex_dispatch=None

    def response(self,incoming):
        with self.world.lock:
            self._active()
            return self._reactions.get(incoming)

    def personal_holder(self,actor):
        with self.world.lock:
            self._active()
            profile=self._profiles.get(actor)
            return profile['holder'] if profile and not deceased(self.world,actor) else None

    def displacement_evidence(self,*,incoming,injury,claimant,incumbent,location):
        """Return existing reviewed contact/incapacity, never infer authority.

        The trusted political resolver must independently establish the
        exact asset and actual takeover opportunity. Injury alone is not
        an automatic political outcome.
        """
        with self.world.lock:
            self._active()
            a=self._attempts.get(incoming)
            i=self._injuries.get(injury)
            o=self._outcomes.get(incoming)
            if (a is None or i is None or o is None or claimant==incumbent
                or a.actor!=claimant or a.target!=incumbent
                or a.place!=location or o.place!=location
                or o.result not in ("contact","partial_contact")
                or i.attempt!=incoming or i.actor!=incumbent
                or not i.prevents_movement or i.recovered is not None
                or deceased(self.world,claimant) or deceased(self.world,incumbent)
                or self.routes._origin(claimant)!=location
                or self.routes._origin(incumbent)!=location
                or self.movement_blocked(claimant)):
                return None
            return {"incoming":a.id,"injury":i.id,"contact":o.result,
                    "place":location,"minute":i.minute}

    def outcome(self,incoming):
        with self.world.lock:
            self._active()
            return self._outcomes.get(incoming)

    @staticmethod
    def _facts(facts):
        if (not isinstance(facts,dict) or len(facts)>32
            or any(not _text(k) or not _text(v) for k,v in facts.items())):
            raise ValueError("Verified condition references required")
        return tuple(sorted(facts.items()))

    @staticmethod
    def _rule_matches(rule,a,r,facts):
        if (not isinstance(rule,InteractionRule) or not _identity(rule.id)
            or not _text(rule.source) or rule.result not in CONTACT_RESULTS
            or not isinstance(rule.requires,tuple) or not rule.requires
            or any(not _text(k) for k in rule.requires)
            or len(set(rule.requires))!=len(rule.requires)
            or not _text(rule.attacker) or not _text(rule.attack)
            or not _text(rule.defender)
            or (rule.defense is not None and not _text(rule.defense))):
            raise ValueError("Invalid source-backed interaction law")
        return ((rule.attacker,rule.attack,rule.defender,rule.defense)==
                (a.actor,a.ability,r.actor,r.ability)
                and set(rule.requires)<=dict(facts).keys())

    def resolve_interaction(self,incoming,*,rules,facts,evidence):
        """Automatically apply only an exact, grounded authored interaction.

        No match returns None (needs review), including no defense. Multiple
        matching rules are ambiguous, not an excuse to choose a convenient
        outcome. Facts must be trusted evidence references, not model text.
        """
        facts=self._facts(facts)
        if not isinstance(rules,(list,tuple)) or len(rules)>128 or not _text(evidence):
            raise ValueError("Invalid trusted interaction input")
        with self.world.lock:
            self._active()
            a=self._attempts.get(incoming)
            r=self._reactions.get(incoming)
            if a is None or r is None:
                raise ValueError("A witnessed reaction is required")
            matches=[rule for rule in rules if self._rule_matches(rule,a,r,facts)]
            if len(matches)>1:
                raise ValueError("Ambiguous interaction laws")
            if not matches:
                if incoming in self._outcomes:
                    raise ValueError("Conflicting resolved interaction")
                return None
            rule=matches[0]
            return self._record_outcome(incoming,rule.result,evidence,rule,facts)

    def review_interaction(self,incoming,*,result,evidence):
        """Explicit director fallback where no grounded law is available."""
        with self.world.lock:
            return self._record_outcome(incoming,result,evidence,None,())

    def _record_outcome(self,incoming,result,evidence,rule,facts):
        self._active()
        r=self._reactions.get(incoming)
        if r is None or result not in CONTACT_RESULTS or not _text(evidence):
            raise ValueError("Invalid exchange outcome")
        candidate=ExchangeOutcome(incoming,r.id,result,evidence,rule,facts,r.place,r.minute)
        old=self._outcomes.get(incoming)
        if old is not None:
            if old!=candidate:
                raise ValueError("Conflicting exchange outcome replay")
            return old
        self._incoming(incoming,r.actor)
        self._outcomes[incoming]=candidate
        return candidate

    @staticmethod
    def _witness_text(a,o):
        # Only the confirmed, recognized contact result. Never serialize
        # private capability IDs, stock, rule, evidence or hidden wounds.
        wording={"blocked":"was blocked","avoided":"was avoided",
                 "contact":"made contact","partial_contact":"made partial contact"}
        return f"You witnessed {a.actor}'s attempt against {a.target}: it {wording[o.result]}."

    def publish_recognized_outcome(self,sim,*,incoming,viewer,evidence,scope):
        """Queue a verified recognized outcome in native MakeObservation.

        Trusted caller establishes perception and recognition of both
        participants and the actual result. Co-location alone grants no
        knowledge. Do not use for someone who only heard a sound, for a
        rumor, or for an invisible effect. Queueing is not yet acquisition.
        """
        from examples.adventure.adventure_prefab import AdventureSimulation
        if (scope!="synthetic" or not isinstance(sim,AdventureSimulation)
            or sim.ledger is not self.world or not _identity(incoming)
            or not _text(viewer) or not _text(evidence)):
            raise ValueError("Expected reviewed synthetic witness and native simulation")
        with self.world.lock:
            self._active()
            if not self._exists(viewer):
                raise ValueError("Unknown observation audience")
            a=self._attempts.get(incoming)
            o=self._outcomes.get(incoming)
            if a is None or o is None:
                raise ValueError("Confirmed physical outcome required")
            receipt=WitnessReceipt(incoming,viewer,o.place,o.minute,
                                   self._witness_text(a,o),evidence)
            old=self._witnesses.get((incoming,viewer))
            if old is not None:
                if old!=receipt:
                    raise ValueError("Conflicting witness receipt replay")
                return old
            if (deceased(self.world,viewer) or o.minute!=self.world.clock_minutes
                or self.routes._origin(viewer)!=o.place
                or self.routes._origin(a.actor)!=o.place
                or self.routes._origin(a.target)!=o.place):
                raise ValueError("Witness not at actual outcome boundary")
            if len(self._witnesses)>=2048:
                raise ValueError("Diagnostic witness capacity reached")
            # No world rumor, no direct memory injection, no LLM
            # observer selection. Native MakeObservation delivers it.
            try:
                sim.observation_queue.add(viewer,receipt.text,())
            except Exception:
                self._broken=True
                raise
            self._witnesses[(incoming,viewer)]=receipt
            return receipt

    def record_injury(self,*,id,attempt,description,blocks,prevents_movement,
                      evidence,min_recovery_minutes,lost_parts=()):
        """Trusted outcome separately reviewed; not inferred from an attempt."""
        with self.world.lock:
            self._active()
            a=self._attempts.get(attempt)
            if (not _identity(id) or a is None or a.target is None
                or not _text(description,4000) or not _text(evidence)
                or not isinstance(blocks,(list,tuple)) or any(not _text(b) for b in blocks)
                or len(set(blocks))!=len(blocks) or type(prevents_movement) is not bool
                or not _body_parts(lost_parts) or (lost_parts and min_recovery_minutes is not None)
                or (min_recovery_minutes is not None and (type(min_recovery_minutes) is not int
                    or not 1<=min_recovery_minutes<=525600))):
                raise ValueError("Invalid reviewed injury")
            old=self._injuries.get(id)
            if old:
                if (old.attempt,old.description,old.blocks,old.prevents_movement,old.evidence,
                    None if old.earliest_recovery is None else old.earliest_recovery-old.minute,old.lost_parts)!=(attempt,description,tuple(sorted(blocks)),
                    prevents_movement,evidence,min_recovery_minutes,tuple(sorted(lost_parts))):
                    raise ValueError("Conflicting injury replay")
                return old
            if any(r.id==attempt for r in self._reactions.values()):
                raise ValueError("Defensive response is not a reviewed counterattack")
            if attempt in self._reactions or lost_parts:
                outcome=self._outcomes.get(attempt)
                if outcome is None or outcome.result not in ("contact","partial_contact"):
                    raise ValueError("Exchange has no confirmed harmful contact")
            if deceased(self.world,a.actor) or deceased(self.world,a.target):
                raise ValueError("Cannot create a new injury involving a deceased NPC")
            if len(self._injuries)>=512:
                raise ValueError("Diagnostic injury capacity reached")
            # This diagnostic resolves outcomes at the same stopped boundary
            # as the attempt. Delayed projectiles need a real future event.
            if (a.minute!=self.world.clock_minutes or self.routes._origin(a.actor)!=a.place
                or self.routes._origin(a.target)!=a.place):
                raise ValueError("Injury outcome no longer at attempt boundary")
            now=self.world.clock_minutes
            i=Injury(id,attempt,a.target,description,tuple(sorted(blocks)),prevents_movement,
                evidence,now,None if min_recovery_minutes is None else now+min_recovery_minutes,
                lost_parts=tuple(sorted(lost_parts)))
            self._injuries[id]=i
            return i

    def record_condition(self,*,id,actor,kind,origin,description,blocks,prevents_movement,evidence,min_recovery_minutes):
        """Reviewed illness, environmental harm or imported prior condition without a fake attack."""
        with self.world.lock:
            self._active()
            if (not _identity(id) or not self._exists(actor) or kind not in ("illness","environmental","prior_condition")
                or (kind=="prior_condition" and (not isinstance(origin,str) or not origin.startswith("legacy:")))
                or not _text(origin) or not _text(description,4000) or not _text(evidence)
                or not isinstance(blocks,(list,tuple)) or any(not _text(b) for b in blocks)
                or len(set(blocks))!=len(blocks) or type(prevents_movement) is not bool
                or (min_recovery_minutes is not None and (type(min_recovery_minutes) is not int
                    or not 1<=min_recovery_minutes<=525600))):
                raise ValueError("Invalid reviewed non-combat condition")
            old=self._injuries.get(id)
            if old:
                if (old.attempt,old.actor,old.kind,old.origin,old.description,old.blocks,
                    old.prevents_movement,old.evidence,
                    None if old.earliest_recovery is None else old.earliest_recovery-old.minute)!=(
                    None,actor,kind,origin,description,tuple(sorted(blocks)),prevents_movement,evidence,min_recovery_minutes):
                    raise ValueError("Conflicting condition replay")
                return old
            if deceased(self.world,actor) or self.routes._origin(actor).startswith("edward_transit_"):
                raise ValueError("Invalid condition boundary")
            if len(self._injuries)>=512:
                raise ValueError("Diagnostic injury capacity reached")
            now=self.world.clock_minutes
            i=Injury(id,None,actor,description,tuple(sorted(blocks)),prevents_movement,
                evidence,now,None if min_recovery_minutes is None else now+min_recovery_minutes,
                kind=kind,origin=origin)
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
            if deceased(self.world,i.actor):
                raise ValueError("Deceased NPC cannot recover")
            if i.earliest_recovery is None:
                if i.kind=="prior_condition":
                    raise ValueError("No established recovery time; separately reviewed restoration required")
                raise ValueError("Permanent loss requires separately reviewed restoration, not ordinary recovery")
            if self.world.clock_minutes<i.earliest_recovery:
                raise ValueError("Recovery too early")
            i=replace(i,recovered=self.world.clock_minutes,recovery_evidence=evidence)
            self._injuries[id]=i
            return i

    def death(self,actor):
        with self.world.lock:
            self._active()
            return self._deaths.get(actor)

    def _terminal_context(self,sim,scope,id,injury,evidence):
        from examples.adventure.adventure_prefab import AdventureSimulation
        from examples.adventure.world_ledger import NpcTier
        if (scope!="synthetic" or not isinstance(sim,AdventureSimulation)
            or sim.ledger is not self.world or not hasattr(NpcTier,"DEAD")
            or not _identity(id) or not _identity(injury) or not _text(evidence)):
            raise ValueError("Expected reviewed synthetic terminal consequence")

    def record_death(self,sim,*,id,incoming,injury,evidence,scope):
        """Reviewed terminal combat result for any actor, including player."""
        self._terminal_context(sim,scope,id,injury,evidence)
        with self.world.lock:
            self._active()
            a=self._attempts.get(incoming)
            i=self._injuries.get(injury)
            o=self._outcomes.get(incoming)
            if (not _identity(incoming) or a is None or a.target is None
                or i is None or i.attempt!=incoming or i.actor!=a.target
                or o is None or o.result not in ("contact","partial_contact")):
                raise ValueError("Terminal consequence requires confirmed contact and injury")
            receipt=DeathReceipt(id,a.target,incoming,injury,evidence,a.place,a.minute)
            if a.target in self._deaths:
                return self._existing_death(receipt)
            if (deceased(self.world,a.actor) or a.minute!=self.world.clock_minutes
                or self.routes._origin(a.actor)!=a.place):
                raise ValueError("Terminal consequence outside valid stopped boundary")
            return self._retire(sim,receipt,i)

    def record_condition_death(self,sim,*,id,condition,evidence,scope):
        """Reviewed fatal illness/environmental outcome, without fake combat."""
        self._terminal_context(sim,scope,id,condition,evidence)
        with self.world.lock:
            self._active()
            i=self._injuries.get(condition)
            if i is None or i.kind not in ("illness","environmental") or i.attempt is not None:
                raise ValueError("An existing non-combat condition is required")
            old=self._deaths.get(i.actor)
            if old:
                return self._existing_death(DeathReceipt(id,i.actor,None,condition,evidence,
                    old.place,old.minute))
            receipt=DeathReceipt(id,i.actor,None,condition,evidence,
                self.routes._origin(i.actor),self.world.clock_minutes)
            return self._retire(sim,receipt,i)

    def _existing_death(self,receipt):
        old=self._deaths[receipt.actor]
        if old!=receipt:
            raise ValueError("Conflicting death receipt replay")
        return old

    def _retire(self,sim,receipt,i):
        from examples.adventure.world_ledger import NpcTier
        from concordia.components.game_master import interrupt_scheduling
        actor=receipt.actor
        if (any(d.id==receipt.id for d in self._deaths.values()) or i.recovered is not None
            or deceased(self.world,actor) or receipt.place.startswith("edward_transit_")
            or receipt.minute!=self.world.clock_minutes or i.minute>receipt.minute
            or self.routes._origin(actor)!=receipt.place
            or self._permit is not None or self._response_permit is not None
            or self.routes._active is not None or self.routes._player_permit is not None):
            raise ValueError("Terminal consequence outside valid stopped boundary")
        for k,r in self._reactions.items():
            if k not in self._outcomes and actor in (r.actor,self._attempts[k].actor):
                raise ValueError("Resolve other pending exchanges before retirement")
        journeys=self.routes.journeys
        if journeys is not None:
            if actor in journeys.pending():
                raise ValueError("Transit death is not supported")
            if journeys.couriers is not None and any(
                m.status in ("traveling","waiting") and actor in (m.author,m.courier,m.target)
                for m in journeys.couriers._missions.values()):
                raise ValueError("Resolve active courier custody before retirement")
        # Caller must stop all native workers as for combined capture.
        # Keep the existing identity and resources. A terminal player stops
        # only this control session, not the native world's clock or story.
        try:
            if actor==self.world.player_name:
                self._deaths[actor]=receipt
                self.attach_terminal_player(sim)
            else:
                sim.roster.hibernate_to_cold(actor)
                if sim.roster.get_live_entity(actor) is not None:
                    raise RuntimeError("Native retirement did not release live actor")
                self.world.set_npc_tier(actor,NpcTier.DEAD)
                sim.roster.sync_actor_access(actor)
                scheduler=sim.next_acting_component.warm_scheduler
                if actor in scheduler.player_names:
                    scheduler.set_mask(actor,interrupt_scheduling.MATCH_NONE)
                    scheduler.clear_timer(actor)
                    scheduler.drain_pending(actor)
                sim.observation_queue.get_and_clear(actor)
                self._deaths[actor]=receipt
        except Exception:
            self._broken=True
            raise
        return receipt

    def attach_terminal_player(self,sim):
        """Reapply stopped-session controls after verified native restore.

        Native player identity is fixed across components. Do not rename
        or transfer it in place. The next viewpoint needs a separate reviewed
        controller migration, not a reset or a new world.
        """
        if sim.ledger is not self.world:
            raise ValueError("Terminal guard belongs to a different world")
        actor=self.world.player_name
        if actor not in self._deaths:
            return
        sim.topic_obs.set_access(actor,())
        sim.observation_queue.get_and_clear(actor)
        sim.terminate_component.request_stop()
        def stopped_play(*args,**kwargs):
            raise ValueError("Player is deceased; explicit successor control handoff required")
        def no_player_access():
            sim.topic_obs.set_access(actor,())
        sim.play=stopped_play
        sim.roster._sync_player_access=no_player_access

    def _validate_deaths(self):
        from examples.adventure.world_ledger import NpcTier
        if not hasattr(NpcTier,"DEAD"):
            if self._deaths:
                raise ValueError("Terminal native roster extension required")
            return
        actual={r.name for r in self.world.npcs_in_tier(NpcTier.DEAD)}
        if (actual!=set(self._deaths)-{self.world.player_name}
            or len({d.id for d in self._deaths.values()})!=len(self._deaths)):
            raise ValueError("Native terminal tier and death receipts differ")
        for actor,d in self._deaths.items():
            i=self._injuries.get(d.injury)
            if (not _identity(d.id) or not _text(d.evidence) or i is None
                or not self._exists(actor) or i.actor!=actor or i.recovered is not None
                or type(d.minute) is not int or not i.minute<=d.minute<=self.world.clock_minutes
                or self.routes._origin(actor)!=d.place or d.place.startswith("edward_transit_")):
                raise ValueError("Invalid reviewed terminal consequence")
            if d.incoming is None:
                if i.kind not in ("illness","environmental") or i.attempt is not None:
                    raise ValueError("Invalid fatal non-combat condition")
            else:
                a=self._attempts.get(d.incoming)
                o=self._outcomes.get(d.incoming)
                if (a is None or o is None or o.result not in ("contact","partial_contact")
                    or a.target!=actor or i.attempt!=a.id or (d.place,d.minute)!=(a.place,a.minute)):
                    raise ValueError("Invalid fatal contact")
            if any(x.minute>d.minute and actor in (x.actor,x.target) for x in self._attempts.values()):
                raise ValueError("Physical activity after terminal consequence")
            if any(w.viewer==actor and w.minute>d.minute for w in self._witnesses.values()):
                raise ValueError("Observation after terminal consequence")
            if any(x.actor==actor and x.minute>d.minute for x in self._injuries.values()):
                raise ValueError("Condition acquired after terminal consequence")

    def snapshot(self):
        with self.world.lock:
            self._active()
            if self._permit is not None or self._response_permit is not None:
                raise ValueError("Pending player ability permission")
            if any(k not in self._outcomes and (r.minute!=self.world.clock_minutes
                   or self.routes._origin(r.actor)!=r.place
                   or self.routes._origin(self._attempts[k].actor)!=r.place)
                   for k,r in self._reactions.items()):
                raise ValueError("Unresolved response at a past boundary; restore required")
            self._validate_deaths()
            self._validate_advancements()
            packet={"schema":1,"scope":"synthetic","minute":self.world.clock_minutes,
                "profiles":copy.deepcopy(self._profiles),
                "attempts":[asdict(a) for _,a in sorted(self._attempts.items())],
                "injuries":[asdict(i) for _,i in sorted(self._injuries.items())],
                "reactions":[asdict(r) for _,r in sorted(self._reactions.items())],
                "outcomes":[asdict(o) for _,o in sorted(self._outcomes.items())],
                "witnesses":[asdict(w) for _,w in sorted(self._witnesses.items())],
                "deaths":[asdict(d) for _,d in sorted(self._deaths.items())],
                "advancements":copy.deepcopy(list(self._advancements.values()))}
            if self._controller_epochs:
                packet["controller_epochs"]=copy.deepcopy(self._controller_epochs)
            from integrations.adventure_control_history import KEY,validate_history
            validate_history(packet,self.world.player_name,self.world.to_dict()["world_facts"].get(KEY))
            return packet

    @classmethod
    def restore(cls,routes,resources,packet,*,scope):
        if (scope!="synthetic" or packet.get("scope")!=scope or packet.get("schema")!=1
            or packet.get("minute")!=routes.world.clock_minutes):
            raise ValueError("Invalid physical checkpoint")
        from integrations.adventure_control_history import KEY,validate_history
        roles,_=validate_history(packet,routes.world.player_name,routes.world.to_dict()["world_facts"].get(KEY))
        bound=cls(routes,resources,packet["profiles"],scope=scope,
                  _controller_epochs=packet.get("controller_epochs",[]))
        try:
            now=bound.world.clock_minutes
            for raw in packet["attempts"]:
                a=Attempt(**raw)
                expected=roles.get(("attempts",a.id),"player" if a.actor==bound.world.player_name else "world")
                if (not _identity(a.id) or a.id in bound._attempts or a.controller!=expected
                    or bound._profiles.get(a.actor,{}).get("abilities",{}).get(a.ability,{}).get("status")!="established"
                    or not _text(a.action,16000) or not _text(a.evidence)
                    or (a.target is not None and (not bound._exists(a.target) or a.target==a.actor))
                    or bound.world.get_location(a.place) is None or a.place.startswith("edward_transit_")
                    or type(a.minute) is not int or not 0<=a.minute<=now):
                    raise ValueError("Invalid saved ability attempt")
                bound._attempts[a.id]=a
            for raw in packet["injuries"]:
                i=Injury(**(raw|{"blocks":tuple(raw["blocks"]),"lost_parts":tuple(raw.get("lost_parts",()))}))
                a=bound._attempts.get(i.attempt)
                if (not _identity(i.id) or i.id in bound._injuries or not bound._exists(i.actor)
                    or type(i.minute) is not int or not 0<=i.minute<=now
                    or (i.kind=="injury" and (a is None or i.actor!=a.target or i.minute!=a.minute or i.origin is not None))
                    or (i.kind in ("illness","environmental","prior_condition") and (i.attempt is not None or not _text(i.origin)))
                    or (i.kind=="prior_condition" and not i.origin.startswith("legacy:"))
                    or i.kind not in ("injury","illness","environmental","prior_condition")
                    or not _text(i.description,4000) or not _text(i.evidence)
                    or any(not _text(b) for b in i.blocks) or len(set(i.blocks))!=len(i.blocks)
                    or not _body_parts(i.lost_parts) or (i.lost_parts and (i.kind!="injury" or i.earliest_recovery is not None))
                    or type(i.prevents_movement) is not bool
                    or (i.earliest_recovery is not None and (type(i.earliest_recovery) is not int
                        or not 1<=i.earliest_recovery-i.minute<=525600))
                    or (i.recovered is None and i.recovery_evidence is not None)
                    or (i.recovered is not None and (type(i.recovered) is not int
                        or i.earliest_recovery is None or not i.earliest_recovery<=i.recovered<=now or not _text(i.recovery_evidence)))):
                    raise ValueError("Invalid saved injury")
                bound._injuries[i.id]=i
            response_ids=set()
            for raw in packet.get("reactions",[]):
                r=Reaction(**raw)
                a=bound._attempts.get(r.incoming)
                b=bound._attempts.get(r.id)
                expected=roles.get(("reactions",r.id),"player" if r.actor==bound.world.player_name else "world")
                if (not _identity(r.id) or r.id in response_ids or r.incoming in bound._reactions
                    or a is None or a.target!=r.actor or a.place!=r.place or a.minute!=r.minute
                    or r.controller!=expected or not _text(r.action,16000)
                    or not _text(r.cue,4000) or not _text(r.evidence)
                    or (r.ability is None and b is not None)
                    or (r.ability is not None and (b is None or
                        (b.actor,b.target,b.ability,b.controller,b.action,b.evidence,b.place,b.minute)!=
                        (r.actor,a.actor,r.ability,r.controller,r.action,r.evidence,r.place,r.minute)))):
                    raise ValueError("Invalid saved physical response")
                if r.involuntary_reason is not None and (r.controller!="player" or r.ability is not None
                    or r.reflex_id is not None or r.involuntary_reason not in ("unperceived","physically_unable")
                    or r.action!="No reaction opportunity." or r.cue!="No actionable cue or physical opportunity."):
                    raise ValueError("Invalid saved involuntary no-response")
                if r.reflex_id is not None:
                    rule=bound._profiles.get(r.actor,{}).get("reflexes",{}).get(r.reflex_id)
                    if (r.controller!="world" or rule is None or rule["ability"]!=r.ability
                        or r.action!="Trained reflex: "+r.ability):
                        raise ValueError("Invalid saved reflex provenance")
                response_ids.add(r.id)
                bound._reactions[r.incoming]=r
            if response_ids & bound._reactions.keys():
                raise ValueError("Recursive saved physical response")
            for raw in packet.get("outcomes",[]):
                rule=raw["rule"]
                if rule is not None:
                    rule=InteractionRule(**(rule|{"requires":tuple(rule["requires"])}))
                facts=tuple(tuple(f) for f in raw["facts"])
                o=ExchangeOutcome(**(raw|{"rule":rule,"facts":facts}))
                r=bound._reactions.get(o.incoming)
                a=bound._attempts.get(o.incoming)
                if (r is None or a is None or o.incoming in bound._outcomes
                    or (o.response,o.place,o.minute)!=(r.id,r.place,r.minute)
                    or o.result not in CONTACT_RESULTS or not _text(o.evidence)
                    or bound._facts(dict(facts))!=facts
                    or (rule is None and facts)
                    or (rule is not None and (rule.result!=o.result or
                        not bound._rule_matches(rule,a,r,facts)))):
                    raise ValueError("Invalid saved interaction outcome")
                bound._outcomes[o.incoming]=o
            for raw in packet.get("witnesses",[]):
                w=WitnessReceipt(**raw)
                a=bound._attempts.get(w.incoming)
                o=bound._outcomes.get(w.incoming)
                key=(w.incoming,w.viewer)
                if (a is None or o is None or key in bound._witnesses
                    or not bound._exists(w.viewer) or not _text(w.evidence)
                    or (w.place,w.minute)!=(o.place,o.minute)
                    or w.text!=bound._witness_text(a,o)):
                    raise ValueError("Invalid saved physical witness receipt")
                bound._witnesses[key]=w
            if len(bound._witnesses)>2048:
                raise ValueError("Oversized physical witness checkpoint")
            for i in bound._injuries.values():
                if i.attempt in response_ids or ((i.attempt in bound._reactions or i.lost_parts) and
                    (i.attempt not in bound._outcomes or
                     bound._outcomes[i.attempt].result not in ("contact","partial_contact"))):
                    raise ValueError("Saved injury contradicts interaction outcome")
            for k,r in bound._reactions.items():
                if k not in bound._outcomes and (r.minute!=now
                    or bound.routes._origin(r.actor)!=r.place
                    or bound.routes._origin(bound._attempts[k].actor)!=r.place):
                    raise ValueError("Saved unresolved response outside current encounter")
            for raw in packet.get("deaths",[]):
                d=DeathReceipt(**raw)
                if d.actor in bound._deaths:
                    raise ValueError("Duplicate death receipt")
                bound._deaths[d.actor]=d
            for x in packet.get("advancements",[]):
                if (not isinstance(x,dict) or set(x)!={"id","actor","ability","before","after","basis","evidence","practice","minute"}
                    or not _identity(x["id"]) or x["id"] in bound._advancements):
                    raise ValueError("Invalid saved advancement receipt")
                bound._advancements[x["id"]]=copy.deepcopy(x)
            bound._validate_deaths()
            bound._validate_advancements()
            if len(bound._attempts)>512 or len(bound._injuries)>512 or len(bound._reactions)>512:
                raise ValueError("Oversized physical checkpoint")
            return bound
        except Exception:
            bound.close()
            raise

    def close(self):
        with self.world.lock:
            self._closed=True
            self._permit=None
            self._response_permit=None
            self._reflex_dispatch=None
            if self.routes.physical is self:
                self.routes.physical=None


PHYSICAL_REPORT_KEY="OwnPhysicalCondition"


def own_physical_report(world,actor):
    """Read-only native NPC context, never a world effect or a second ledger.
    """
    if actor==world.player_name:
        raise ValueError("Physical decision report is NPC-only")
    return _physical_report(world,actor,controller="world")


def player_physical_report(world):
    """Director's existing player capability projection, not an NPC observation."""
    return _physical_report(world,world.player_name,controller="player")


def _physical_report(world,actor,*,controller):
    """Read the same actual capability, stock and injury binding.

    Resolve the binding at call time (including after cold rehydration and
    checkpoint restore). Concordia evaluates components on worker threads;
    do not block on a world lock which the calling thread might hold.
    """
    lock=world.lock
    if not lock.acquire(blocking=False):
        return "Own physical information temporarily unavailable; do not assume capability or resources."
    try:
        routes=getattr(world,"_edward_route_binding",None)
        bound=getattr(routes,"physical",None)
        if bound is None or bound._closed or bound._broken or actor not in bound._profiles:
            return "Own physical profile unavailable; do not assume capability or resources."
        bound._active()
        if deceased(world,actor):
            return "Actor is retired; no physical action permitted."
        profile=bound._profiles[actor]
        abilities={}
        resource_keys=set()
        for name,ability in sorted(profile["abilities"].items()):
            # Unknown or forbidden powers are not supplied as knowledge.
            if ability["status"] not in ("established","conditional"):
                continue
            resource_keys.update(ability["cost"])
            resource_keys.update(ability.get("requires_stock",{}))
            verdict=bound.eligibility(actor,name,controller)
            abilities[name]={"status":ability["status"],"limits":ability["limits"],
                             "cost":ability["cost"],"requires_stock":ability.get("requires_stock",{}),
                             "requires_body":ability.get("requires_body",[]),
                             "eligibility":verdict["status"],
                             "reason":verdict.get("reason")}
        stock={key:bound.resources.ledger.stock(profile["holder"],key)
               for key in sorted(resource_keys)}
        wounds=[{"blocks":[a for a in i.blocks if a in abilities],"prevents_movement":i.prevents_movement,
                 "kind":i.kind,"lost_parts":list(i.lost_parts),"ordinary_recovery_possible":i.earliest_recovery is not None}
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
    reaction_to:str|None=None
    cue:str|None=None


def _choice_boundary(bound,actor,target,allowed):
    """Call under the original world lock; only the actor's own state."""
    bound._active()
    if actor==bound.world.player_name or actor not in bound._profiles or deceased(bound.world,actor):
        raise ValueError("Expected profiled world-controlled NPC")
    if target is not None and (not bound._exists(target) or target==actor or deceased(bound.world,target)):
        raise ValueError("Invalid encounter target")
    place=bound.routes._origin(actor)
    if place.startswith("edward_transit_") or (
        target is not None and bound.routes._origin(target)!=place):
        raise ValueError("Encounter requires actual shared place")
    eligible=tuple(a for a in allowed
                   if bound.eligibility(actor,a,"world")["status"]=="eligible")
    digest=hashlib.sha256(own_physical_report(bound.world,actor).encode("utf-8")).hexdigest()
    return eligible,place,bound.world.clock_minutes,digest


def propose_npc_physical_attempt(sim,*,id,actor,target,allowed,scope,reaction_to=None,cue=None):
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
    if (reaction_to is None and cue is not None) or (reaction_to is not None and
        (not _identity(reaction_to) or not _text(cue,4000))):
        raise ValueError("Reaction requires a trusted observed cue")
    allowed=tuple(sorted(allowed))
    world=sim.ledger
    with world.lock:
        bound=getattr(getattr(world,"_edward_route_binding",None),"physical",None)
        if not isinstance(bound,PhysicalBinding):
            raise ValueError("No active physical binding")
        if id in bound._attempts or any(r.id==id for r in bound._reactions.values()):
            raise ValueError("Existing attempt requires exact replay, not new NPC deliberation")
        if reaction_to is not None:
            incoming=bound._incoming(reaction_to,actor)
            if target!=incoming.actor or reaction_to in bound._reactions:
                raise ValueError("Invalid or already answered incoming attempt")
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
        if reaction_to is not None:
            scene+=" You perceive the following immediate cue: "+cue+". Choose a response, not the outcome."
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
        if reaction_to is not None:
            bound._incoming(reaction_to,actor)
            if reaction_to in bound._reactions:
                raise ValueError("Incoming attempt already answered")
        return NpcPhysicalProposal(id,actor,target,allowed,eligible,selected,place,minute,digest,bound,reaction_to,cue)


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
        if proposal.reaction_to is not None:
            old=bound._reactions.get(proposal.reaction_to)
            if old is None and _choice_boundary(bound,proposal.actor,proposal.target,proposal.allowed)!=(
                proposal.eligible,proposal.place,proposal.minute,proposal.condition_sha256):
                raise ValueError("Stale physical proposal; no stock spent")
            return bound.respond(incoming=proposal.reaction_to,id=id,actor=proposal.actor,
                ability=selected,controller="world",action=("Attempt technique: "+selected
                if selected is not None else "Decline all listed techniques."),
                cue=proposal.cue,evidence=evidence)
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
