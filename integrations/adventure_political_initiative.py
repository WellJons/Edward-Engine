"""Existing native political actors may independently choose their next move.

Reuses Concordia's WARM StoryDirector storylets, the reviewed political
resolver and original faction state. There is no second government,
voting mechanic, coup engine or automatic political result. The host can
offer a genuine local opportunity to an established remote actor; only
the original actor chooses EXECUTE vs DEFER, then a separate reviewer
decides whether to retain the proposed world fork.
"""
from __future__ import annotations

import copy
import json
from core.turns import digest

POLITICAL_KINDS = frozenset({
    "succession", "agreement_offer", "agreement_answer", "agreement_repudiation",
    "treaty_dispatch", "treaty_reaction", "report_relay",
    "control_handover", "control_displacement", "road_order",
    "diplomatic_stance",
})


def rank_offers(offers, *, limit=4):
    """Pure deterministic fairness; native actor's *decision* is not ranked."""
    if type(limit) is not int or not 1 <= limit <= 8 or not isinstance(offers, list):
        raise ValueError("Bounded political initiative candidates required")
    seen=set()
    out=[]
    for item in offers:
        if (not isinstance(item,dict) or set(item) !=
            {"actor","location_id","last_active_tick","offers_hash","kinds"}
            or not isinstance(item["actor"],str) or not item["actor"].strip()
            or item["actor"] in seen or not isinstance(item["location_id"],str)
            or not item["location_id"] or type(item["last_active_tick"]) is not int
            or item["last_active_tick"] < 0
            or not isinstance(item["offers_hash"],str) or len(item["offers_hash"])!=64
            or not isinstance(item["kinds"],list) or not item["kinds"]
            or any(kind not in POLITICAL_KINDS for kind in item["kinds"])):
            raise ValueError("Only grounded, distinct native political actors")
        seen.add(item["actor"])
        out.append(copy.deepcopy(item))
    out.sort(key=lambda i:(i["last_active_tick"],i["actor"]))
    return out[:limit]


def opportunities(sim, *, scope, limit=4):
    """See what *already exists* in each active remote NPC's native world."""
    from examples.adventure.adventure_prefab import AdventureSimulation
    from examples.adventure.world_ledger import NpcTier
    from integrations.adventure_offscreen import _allowed, _political_plan
    from integrations.adventure_physical import deceased
    if (scope!="synthetic" or not isinstance(sim,AdventureSimulation)
        or sim.is_turn_busy() or type(limit) is not int or not 1<=limit<=8):
        raise ValueError("Stopped synthetic native political session required")
    w=sim.ledger
    with w.lock:
        if w.story.ended:
            return []
        rows=[]
        for npc in w.npcs_in_tier(NpcTier.WARM):
            if (npc.location_id==w.player_location_id
                or npc.location_id.startswith("edward_transit_")
                or w.get_location(npc.location_id) is None
                or deceased(w,npc.name) or sim.roster.get_live_entity(npc.name) is None):
                continue
            authored=[]
            for beat in w.director.eligible("warm",
                    location_id=npc.location_id,npc_name=npc.name):
                if not _allowed(beat,npc):
                    continue
                planned=_political_plan(w,beat,npc.name,npc.location_id)
                if (not isinstance(planned,dict)
                    or planned.get("kind") not in POLITICAL_KINDS):
                    continue
                authored.append({"id":beat.id,
                                 "hash":digest(beat.to_dict()),
                                 "kind":planned["kind"]})
            if not authored:
                continue
            authored=sorted(authored,key=lambda i:i["id"])[:4]
            rows.append({"actor":npc.name,"location_id":npc.location_id,
                "last_active_tick":npc.last_active_tick,
                "offers_hash":digest(authored),
                "kinds":[x["kind"] for x in authored]})
        return rank_offers(rows,limit=limit)


def _political_receipts(log, *, actor, after_id):
    """Extract authentic original resolved results, never imagined intentions."""
    out=[]
    for entry in log:
        if (entry["id"]<=after_id or entry["kind"]!="offscreen_resolution"
            or entry["actor"]!=actor):
            continue
        try:
            payload=json.loads(entry["text"])
        except (ValueError,TypeError) as exc:
            raise ValueError("Malformed native political resolution") from exc
        if not isinstance(payload,dict):
            raise ValueError("Malformed native resolution payload")
        plan=payload.get("political")
        if plan is None:
            continue
        if (not isinstance(plan,dict) or plan.get("kind") not in POLITICAL_KINDS
            or not isinstance(payload.get("beat"),str)):
            raise ValueError("Unrecognized native political resolution")
        out.append({"entry_id":entry["id"],"entry_hash":digest(entry),
                    "kind":plan["kind"],"actor":actor,"beat":payload["beat"],
                    "result_hash":digest(plan)})
    return out


def stage(base, *, actor, offers_hash, reviewer, scope, factory=None):
    """Run the original live actor decision on an isolated restored world."""
    from integrations.adventure_checkpoint import restore
    from integrations.adventure_turn_review import (
        model_profile, advance_world_step, stage_autonomous)
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    if (scope!="synthetic" or model_profile(base["packet"])!={"mode":"fixture"}
        or not isinstance(actor,str) or not actor.strip()
        or not isinstance(offers_hash,str) or len(offers_hash)!=64
        or not isinstance(reviewer,str) or not 10<=len(reviewer.strip())<=500):
        raise ValueError("Independent source-bound native political review required")
    session=restore(copy.deepcopy(base),
        factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim=session[0]
        with sim.ledger.lock:
            choices=opportunities(sim,scope=scope)
            if not any(x["actor"]==actor and x["offers_hash"]==offers_hash
                       for x in choices):
                raise ValueError("Native political opportunity was revoked or changed")
            before=sim.ledger.get_narrative_log()
            last=before[-1]["id"] if before else 0
        # The actor can accept, reject, defer or attempt something unrelated.
        # The existing original StoryDirector/resolver, not this adapter,
        # owns ALL world/faction changes.
        step=advance_world_step(sim,actor=actor,scope=scope)
        with sim.ledger.lock:
            receipts=_political_receipts(sim.ledger.get_narrative_log(),
                                         actor=actor,after_id=last)
            for record in receipts:
                if not sim.ledger.story.fired.get(record["beat"],0):
                    raise ValueError("Political effect has no fired original storylet")
        candidate=stage_autonomous(snapshot(session),base=base,scope=scope)
        if candidate["packet"]["entries"]:
            raise ValueError("Remote political outcome cannot become player knowledge")
        packet={"scope":scope,"base":base["sha256"],
                "actor":actor,"offers_hash":offers_hash,"step":step,
                "political_receipts":receipts,"candidate":candidate,
                "status":"candidate_needs_director_review",
                "publication_allowed":False}
        return {"packet":packet,"hash":digest(packet)}
    finally:
        close(session)


def private_history(world, *, scope, limit=20):
    """Auditable *historical* politics; never a player-facing news channel.

    Original native StoryState is the sole authority for the current ruler,
    mandate, standing and control. This index retains only original fired
    political outcomes whose exact native receipts remain in the journal.
    No expected future coup is counted as a completed event.
    """
    if (scope!="synthetic" or type(limit) is not int or not 1<=limit<=100):
        raise ValueError("Private bounded native political history required")
    with world.lock:
        log=world.get_narrative_log()
        records=[]
        for entry in log:
            if entry["kind"]!="offscreen_resolution":
                continue
            try:
                payload=json.loads(entry["text"])
            except (TypeError,ValueError) as exc:
                raise ValueError("Invalid native offscreen political record") from exc
            if not isinstance(payload,dict) or payload.get("political") is None:
                continue
            plan=payload["political"]
            beat=payload.get("beat")
            if (not isinstance(plan,dict)
                or plan.get("kind") not in POLITICAL_KINDS
                or not isinstance(beat,str) or not beat
                or world.story.fired.get(beat,0)<1
                or not any(f["storylet_id"]==beat and f["source"]==entry["actor"]
                           for f in world.story.fired_log)):
                raise ValueError("Unfired political history claim")
            records.append({
                "actor":entry["actor"],"location_id":entry["location_id"],
                "kind":plan["kind"],"source_id":entry["id"],
                "source_hash":digest(entry), "world_minute":payload["minute"],
                "outcome_hash":digest(plan),
                "historical_not_current":True})
        # The private history contains no automatic courier, global event
        # broadcast or direct statement of a present political regime.
        records.sort(key=lambda x:x["source_id"],reverse=True)
        return records[:limit]
