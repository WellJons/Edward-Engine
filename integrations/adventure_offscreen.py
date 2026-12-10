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
    expected={}
    for condition in beat.preconditions:
        if set(condition)=={"fact_is"}:
            pair=condition["fact_is"]
            if isinstance(pair,(list,tuple)) and len(pair)==2 and all(isinstance(s,str) for s in pair):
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
            before=world.to_dict().get("world_facts",{})
            director.fire_storylet(current,source=name,is_warm=True)
            after=world.to_dict().get("world_facts",{})
            result=json.dumps({"beat":current.id,"changes":[
                {"fact":key,"before":before[key],"after":after[key]}
                for effect in current.effects for key,_ in [effect["set_fact"]]]},
                ensure_ascii=False,sort_keys=True)
            world.append_narrative_entry(kind="offscreen_resolution",actor=name,
                location_id=location,text=result)
            return result
        if action.strip() and action.strip() not in ("DEFER","DEFER NOW"):
            world.append_narrative_entry(kind="offscreen_intention",actor=name,
                location_id=location,text=action.strip()[:1600])
        return ""
