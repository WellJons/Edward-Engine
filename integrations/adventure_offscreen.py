"""Guard the existing Warm NPC decision and native storylet outcome seam.

Only reviewed authored, actor/locality-specific fact transitions can be
committed as a structured warm candidate. Other free-form NPC intentions
remain private proposals, not physical effects, rumors or target knowledge.
The native world and story director own all state; no extra scheduler.
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping

_ID=re.compile(r"[a-z0-9_-]{1,60}")
_FACT=re.compile(r"edward[.]offscreen[.][a-z0-9_.-]{1,80}")


def _local_actor(world,name,location):
    npc=world.get_npc(name)
    if (npc is None or npc.name!=name or npc.tier.value!="warm"
        or npc.location_id!=location or location==world.player_location_id
        or location.startswith("edward_transit_") or world.get_location(location) is None):
        return None
    return npc


def _allowed(beat,npc):
    """Trusted authored native Storylet, not arbitrary model-supplied effects."""
    if (beat.trigger!="warm" or not beat.once or "edward-offscreen" not in beat.tags
        or not _ID.fullmatch(beat.id) or not beat.effects or len(beat.effects)>8
        or {"npc_present":npc.name} not in beat.preconditions
        or {"location_is":npc.location_id} not in beat.preconditions):
        return False
    return _fact_transitions(beat)


def _fact_transitions(beat):
    expected={}
    for condition in beat.preconditions:
        if not isinstance(condition,Mapping) or len(condition)!=1:
            return False
        if set(condition)=={"fact_is"}:
            pair=condition["fact_is"]
            if isinstance(pair,(list,tuple)) and len(pair)==2 and all(isinstance(s,str) for s in pair):
                if pair[0] in expected:
                    return False
                expected[pair[0]]=pair[1]
    changed=set()
    for effect in beat.effects:
        if not isinstance(effect,Mapping) or set(effect)!={"set_fact"}:
            return False
        pair=effect["set_fact"]
        if (not isinstance(pair,(list,tuple)) or len(pair)!=2
            or not all(isinstance(s,str) and s.strip()==s and 0<len(s)<=120 for s in pair)
            or not _FACT.fullmatch(pair[0]) or pair[0] not in expected
            or pair[0] in changed or pair[1]==expected[pair[0]]):
            return False
        changed.add(pair[0])
    return True


def choose(director,npc):
    from examples.adventure.story_director import WarmMove
    world=director._ledger
    with world.lock:
        current=_local_actor(world,npc.name,npc.location_id)
        if current is None:
            return WarmMove(kind="pursue",call_to_action="No local action available. Reply DEFER NOW.")
        pool=[b for b in director.eligible("warm",location_id=current.location_id,npc_name=current.name)
              if _allowed(b,current)]
        if pool:
            beat=pool[0]
            return WarmMove(kind="storylet",storylet=beat,call_to_action=(
                f"You are {current.name}, alone in your own perspective at {current.location_id}. "
                f"Your goal: {current.goal}. Available local opportunity: {beat.beat} "
                f"Decide freely. Reply exactly EXECUTE {beat.id} or DEFER NOW. "
                "Do not invent the response or knowledge of anyone else."))
        return WarmMove(kind="pursue",call_to_action=(
            f"You are {current.name} at {current.location_id}. Your goal: {current.goal}. "
            "State one local action you intend to attempt, or DEFER NOW. Do not claim its success, "
            "control other people, or assume events elsewhere."))


def resolve(director,name,move,action,location):
    """Commit only an eligible explicit native warm choice on the branch.

    Consumes one native world minute; rechecks after clock listeners run.
    The whole candidate still requires existing director approval.
    Return value is private diagnostic text, never an observation.
    """
    world=director._ledger
    with world.lock:
        npc=_local_actor(world,name,location)
        if npc is None:
            return ""
        world.mark_npc_acted(name)
        world.advance_clock(1)
        npc=_local_actor(world,name,location)
        if npc is None:
            return ""
        # Native ConcatActComponent may prefix the actor name. Permit only
        # that exact framing, not substring matching or inferred consent.
        action=action.strip()
        for prefix in (name+": ",name+" "):
            if action.startswith(prefix):
                action=action[len(prefix):].strip()
                break
        beat=getattr(move,"storylet",None)
        current=world.story.storylets.get(beat.id) if beat is not None else None
        if (getattr(move,"kind",None)=="storylet" and current is not None
            and current==beat and _allowed(current,npc)
            and action.strip()==f"EXECUTE {current.id}"
            and current in director.eligible("warm",location_id=location,npc_name=name)):
            return _commit(director,current,source=name,location=location,kind="offscreen_resolution")
        if action.strip() and action.strip() not in ("DEFER","DEFER NOW"):
            world.append_narrative_entry(kind="offscreen_intention",actor=name,
                location_id=location,text=action.strip()[:1600])
        return ""


def _commit(director,beat,*,source,location,kind):
    world=director._ledger
    before=world.to_dict().get("world_facts",{})
    director.fire_storylet(beat,source=source,is_warm=True)
    after=world.to_dict().get("world_facts",{})
    result=json.dumps({"beat":beat.id,"minute":world.clock_minutes,"changes":[
        {"fact":key,"before":before[key],"after":after[key]}
        for effect in beat.effects for key,_ in [effect["set_fact"]]]},
        ensure_ascii=False,sort_keys=True)
    world.append_narrative_entry(kind=kind,actor=source,location_id=location,text=result)
    return result


def _timed_location(world,beat):
    """Only trusted, location-specific fact transitions, never global endings."""
    if (beat.trigger!="doom" or not beat.once or "edward-timed" not in beat.tags
        or not _ID.fullmatch(beat.id) or not beat.effects or len(beat.effects)>8
        or not _fact_transitions(beat)):
        return None
    conditions={k:[c[k] for c in beat.preconditions if k in c]
                for k in ("location_is","clock_minute_gte","clock_minute_lt")}
    locs,starts,ends=(conditions[k] for k in
                    ("location_is","clock_minute_gte","clock_minute_lt"))
    if (len(locs)!=1 or not isinstance(locs[0],str) or not locs[0]
        or locs[0].startswith("edward_transit_")
        or len(starts)!=1 or type(starts[0]) is not int or starts[0]<0
        or len(ends)>1 or (ends and (type(ends[0]) is not int or ends[0]<=starts[0]))):
        return None
    node=world.get_location(locs[0])
    if node is None or node.location_id!=locs[0]:
        return None
    # Deliberately exclude player-specific progression and hidden-clue
    # predicates. A timer does not confer knowledge or player consent.
    if any(next(iter(c)) not in ("location_is","clock_minute_gte",
            "clock_minute_lt","fact_is","npc_present","npc_absent","npc_tier",
            "fired_count_lt") for c in beat.preconditions):
        return None
    return locs[0],starts[0]


def advance_timed(director):
    """Called by native StoryDirector.on_clock at the actual world boundary.

    No independent clock or persisted schedule. Due state and fired IDs
    live in native StoryState. A large clock jump evaluates the current
    facts, not invented intermediate history. Expired windows are skipped.
    """
    world=director._ledger
    with world.lock:
        if not director.active or world.story.ended:
            return []
        pool=[]
        for beat in world.story.storylets.values():
            if beat.trigger!="doom" or world.story.fired.get(beat.id,0)>0:
                continue
            spec=_timed_location(world,beat)
            if spec is not None and spec[1]<=world.clock_minutes:
                pool.append((spec[1],-beat.weight,beat.id,spec[0]))
        if len(pool)>256:
            raise ValueError("Too many due timed storylets in diagnostic boundary")
        completed=[]
        for _,_,id_,location in sorted(pool):
            beat=world.story.storylets[id_]
            if beat not in director.eligible("doom",location_id=location):
                continue
            _commit(director,beat,source="StoryDirector",location=location,
                    kind="timed_resolution")
            completed.append(id_)
        return completed
