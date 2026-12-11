"""Use Concordia Adventure's ORIGINAL FrontierArchitect and RosterManager.

Neither Talemate nor this adapter reimplements native location generation.
The worker expands an *existing adjacent stub* only on a disposable native
world. A newly generated resident's goals and Sub-Minds belong to Concordia.
The candidate awaits independent approval; no player event is fabricated.
"""
from __future__ import annotations

import copy
import json
from core.turns import digest


def _seal(p):
    p=copy.deepcopy(p)
    return {"packet":p,"hash":digest(p)}


def discover(base, *, scope, factory=None):
    """Offer exactly known unexpanded adjacent native locations, no world write."""
    from integrations.adventure_checkpoint import restore
    from integrations.adventure_turn_review import model_profile
    from scripts.native_session_rehearsal import close, factory as fixture_factory
    if scope!="synthetic" or model_profile(base["packet"])!={"mode":"fixture"}:
        raise ValueError("Only a stopped fixture world can expand its frontier")
    session=restore(copy.deepcopy(base),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim=session[0]
        if sim.is_turn_busy():
            raise ValueError("Frontier cannot expand while actor is working")
        w=sim.ledger
        with w.lock:
            origin=w.player_location_id
            stubs=w.unexpanded_adjacent_locations(origin)
            if len(stubs)>8:
                raise ValueError("Review native frontier expansion in bounded batches")
            rows=sorted({x.location_id:x for x in stubs}.values(),key=lambda x:x.location_id)
            return _seal({"scope":scope,"base":base["sha256"],
                "origin":origin, "targets":[{"location_id":x.location_id,"name":x.name} for x in rows],
                "status":"opportunity_only","publication_allowed":False})
    finally:
        close(session)


def stage(base, offer, *, location_id, reviewer, scope, factory=None):
    """Invoke native FrontierArchitectWorker.expand_stub_sync on private fork.

    The native model can propose a location and one resident. A reviewer
    must independently inspect all generated consequences and causal mapping
    before accepting the next checkpoint. No direct canonical creation.
    """
    from integrations.adventure_checkpoint import restore
    from scripts.native_session_rehearsal import close, snapshot, factory as fixture_factory
    from integrations.adventure_turn_review import _native_ledger
    if (scope!="synthetic" or not isinstance(reviewer,str) or not 10<=len(reviewer.strip())<=500
        or not isinstance(location_id,str) or not location_id.strip()):
        raise ValueError("Independent native frontier review required")
    current=discover(base,scope=scope,factory=factory)
    if current!=offer:
        raise ValueError("Stale frontier offer")
    p=offer["packet"]
    if location_id not in {x["location_id"] for x in p["targets"]}:
        raise ValueError("Only an existing adjacent stub may be expanded")
    session=restore(copy.deepcopy(base),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim=session[0]
        w=sim.ledger
        if sim.is_turn_busy():
            raise ValueError("Native scene is still in progress")
        with w.lock:
            before=w.to_dict()
            original_names=set(w.all_npcs())
            choices={node.location_id:node for node in w.unexpanded_adjacent_locations(p["origin"])}
            if w.player_location_id!=p["origin"] or location_id not in choices:
                raise ValueError("Actual native frontier target is no longer eligible")
            # This is the real pinned native generation and spawn path, NOT
            # code that constructs another invented agent or scripted NPC.
            node=sim.frontier_worker.expand_stub_sync(choices[location_id],origin_id=p["origin"])
            if node.location_id!=location_id or not node.expanded:
                raise ValueError("Original native frontier did not expand selected location")
            after=w.to_dict()
            fresh=sorted(set(w.all_npcs())-original_names)
            if len(fresh)>1:
                raise ValueError("One bounded native resident per expansion")
            for name in fresh:
                rec=w.get_npc(name)
                if (rec is None or rec.location_id!=location_id or not rec.goal.strip()
                    or not rec.traits.strip() or not rec.role_summary.strip()
                    or not rec.formative_memories or not rec.sub_minds):
                    raise ValueError("Native generated NPC did not have a coherent individual profile")
            for name in original_names:
                old=before["npcs"][name]
                new=after["npcs"].get(name)
                if new is None or any(new.get(k)!=old.get(k) for k in (
                        "goal","traits","role_summary","relationships","formative_memories",
                        "secret","wound")):
                    raise ValueError("Frontier expansion changed an existing character's identity")
            for field in ("player_name","player_location_id","player_inventory","player_status"):
                if before[field]!=after[field]:
                    raise ValueError("Native frontier unexpectedly changed player-controlled state")
            if [x for x in after["narrative_log"][len(before["narrative_log"]):]
                if x["kind"]=="player_action"]:
                raise ValueError("Frontier inserted an unreviewed player action")
            receipt={"scope":scope,"origin":p["origin"],"location_id":location_id,
                "resident_names":fresh,"location_hash":digest(after["locations"][location_id]),
                "minute":w.clock_minutes,"reviewer":reviewer}
            key="edward.native.frontier."+digest({"origin":p["origin"],"target":location_id})
            if key in after["world_facts"]:
                raise ValueError("Native frontier expansion already recorded")
            w.set_world_fact(key,digest(receipt))
            w.append_narrative_entry(kind="native_frontier_review",actor="StoryDirector",
                text=json.dumps(receipt,sort_keys=True,ensure_ascii=False),location_id=location_id)
        candidate=snapshot(session)
        old_player=_native_ledger(base["packet"])
        new_player=_native_ledger(candidate["packet"])
        if any(old_player[k]!=new_player[k] for k in (
                "player_location_id","player_inventory","player_status")):
            raise ValueError("Captured frontier candidate changed player's position or inventory")
        return _seal({"scope":scope,"base":base["sha256"],"world":candidate,
            "receipt":receipt,"status":"candidate_needs_director_review",
            "publication_allowed":False})
    finally:
        close(session)
