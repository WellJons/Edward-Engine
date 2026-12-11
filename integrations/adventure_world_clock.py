"""World-clock boundary for one already scheduled native offscreen event.

Time is advanced ONLY after the host explicitly chooses to continue the
world and later independently reviews the fork. The target must be an
existing due native StoryState storylet, never a new artificial deadline,
game chapter finale, forced NPC choice or unchosen human wait.
"""
from __future__ import annotations

import copy
import json
from core.turns import digest


def _seal(p):
    p=copy.deepcopy(p)
    return {"packet":p,"hash":digest(p)}


def due_candidates(world, *, max_jump=60, limit=3):
    """Pure read-only deadline lookup (up to one world day).

    Only the explicitly reviewed timer stage may move the clock, at most
    60 minutes at once. Longer horizon is for preventing a journey from
    skipping an earlier consequence, not for unreviewed fast-forward.
    """
    from integrations.adventure_offscreen import _timed_location
    if (type(max_jump) is not int or not 1<=max_jump<=1440
        or type(limit) is not int or not 1<=limit<=8):
        raise ValueError("Bounded native world clock opportunity required")
    with world.lock:
        if not world.director.active or world.story.ended:
            return []
        now=world.clock_minutes
        result=[]
        for beat in world.story.storylets.values():
            if world.story.fired.get(beat.id,0):
                continue
            spec=_timed_location(world,beat)
            if spec is None:
                continue
            location,due=spec
            if not now<due<=now+max_jump:
                continue
            # Make sure every condition OTHER than the future time gate
            # is true in the present original state. A rumor, a scheduled
            # meeting or a model's forecast cannot manufacture eligibility.
            if not all(world.director.evaluate_condition(c,location_id=location)
                       for c in beat.preconditions if "clock_minute_gte" not in c):
                continue
            result.append({"beat":beat.id,"beat_hash":digest(beat.to_dict()),
                           "location_id":location,"due":due,"minutes":due-now})
        return sorted(result,key=lambda r:(r["due"],r["beat"]))[:limit]


def opportunities(session, *, scope):
    from examples.adventure.adventure_prefab import AdventureSimulation
    if scope!="synthetic" or len(session)!=5 or not isinstance(session[0],AdventureSimulation):
        raise ValueError("One stopped original Adventure session required")
    sim=session[0]
    if sim.is_turn_busy():
        raise ValueError("Native scene is still resolving")
    return due_candidates(sim.ledger)


def stage(base, *, beat, beat_hash, minutes, reviewer, scope, factory=None):
    """Advance the original WorldLedger to an exact timer on a private fork."""
    from integrations.adventure_checkpoint import restore
    from integrations.adventure_turn_review import (
        model_profile,advance_world_step,stage_autonomous)
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    if (scope!="synthetic" or model_profile(base["packet"])!={"mode":"fixture"}
        or not isinstance(reviewer,str) or not 10<=len(reviewer.strip())<=500
        or not isinstance(beat,str) or not isinstance(beat_hash,str)
        or type(minutes) is not int or not 1<=minutes<=60):
        raise ValueError("Independent reviewed native time boundary required")
    session=restore(copy.deepcopy(base),
        factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim=session[0]
        w=sim.ledger
        with w.lock:
            matching=[x for x in due_candidates(w) if
                      x["beat"]==beat and x["beat_hash"]==beat_hash
                      and x["minutes"]==minutes]
            if len(matching)!=1:
                raise ValueError("Native due event or elapsed time was changed")
            before_fired=w.story.fired.get(beat,0)
            before_log=w.get_narrative_log()
            last=before_log[-1]["id"] if before_log else 0
            before_minutes=w.clock_minutes
        step=advance_world_step(sim,minutes=minutes,scope=scope)
        with w.lock:
            actual=[e for e in w.get_narrative_log() if e["id"]>last
                    and e["kind"]=="timed_resolution" and e["actor"]=="StoryDirector"]
            if (w.clock_minutes!=before_minutes+minutes
                or w.story.fired.get(beat,0)!=before_fired+1
                or not any(json.loads(e["text"]).get("beat")==beat
                           for e in actual)):
                raise ValueError("Native due event failed to resolve; discard time advance")
        candidate=stage_autonomous(snapshot(session),base=base,scope=scope)
        if candidate["packet"]["entries"]:
            raise ValueError("Offscreen clock deadline cannot directly narrate to player")
        return _seal({"scope":scope,"base":base["sha256"],
                      "candidate":candidate,"step":step,"beat":beat,
                      "status":"candidate_needs_director_review",
                      "publication_allowed":False})
    finally:
        close(session)
