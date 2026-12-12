"""Preserve original Adventure WorldLedger.spawn_npc delta requests across save.

WorldLedger.pop_spawn_requests() is original native API, but the queue is
not serialized by its to_dict/checkpoint. Consume only on a disposable
resolved NPC turn, bind to the exact native resolution and retain a private
fact + journal receipt. Do NOT create or publish the requested character.
"""
from __future__ import annotations

import json
from core.turns import digest
from integrations.adventure_talemate_scene import _entry

KIND="npc_cast_review"
KEY="edward.npc.cast."


def _cast_key(receipt):
    return KEY+digest({"source_id":receipt["source_id"],
                      "name":receipt["name"].casefold()})


def capture_resolved(sim, *, actor, after_id, scope, optional=False):
    """Called after native NPC resolution and before snapshot, on a fork."""
    from examples.adventure.adventure_prefab import AdventureSimulation
    if (scope!="synthetic" or not isinstance(sim,AdventureSimulation)
        or not isinstance(actor,str) or not actor.strip()
        or type(after_id) is not int or after_id<0):
        raise ValueError("Exact noncanonical native resolution boundary required")
    w=sim.ledger
    with w.lock:
        requested=w.pop_spawn_requests()
        if not requested:
            return []
        if not isinstance(requested,list) or len(requested)>3:
            if optional:return []
            raise ValueError("More than three native cast requests; discard branch")
        sources=[_entry(e) for e in w.get_narrative_log()
                 if e["id"]>after_id and e["actor"]==actor
                 and e["kind"] in ("npc_resolution","offscreen_resolution","scene_resolution")]
        if len(sources)!=1:
            if optional:return []
            raise ValueError("No unique actual native consequence for new casting")
        source=sources[0]
        if actor==w.player_name:
            raise ValueError("Director must not invent a player request")
        facts=w.to_dict()["world_facts"]
        existing={name.casefold() for name in w.all_npcs()}|{w.player_name.casefold()}
        seen=set()
        records=[]
        for req in requested:
            if not isinstance(req,dict):
                if optional:continue
                raise ValueError("Native casting request is not a map")
            name=req.get("name")
            loc=req.get("location_id",source["location_id"])
            if (not isinstance(name,str) or not 1<=len(name.strip())<=120
                or name!=name.strip() or name.casefold()=="all"
                or name.casefold() in existing or name.casefold() in seen
                or not isinstance(loc,str) or loc!=source["location_id"]
                or w.get_location(loc) is None):
                if optional:continue
                raise ValueError("Unestablished new NPC identity or origin")
            seen.add(name.casefold())
            receipt={"name":name,"source_id":source["id"],
                "source_hash":digest(source),"location_id":loc,
                "actor":actor,"minute":w.clock_minutes,
                "status":"pending_independent_npc_generation"}
            key=_cast_key(receipt)
            if key in facts:
                if optional:continue
                raise ValueError("Casting request already persisted")
            records.append(receipt)
        for receipt in records:
            w.set_world_fact(_cast_key(receipt),digest(receipt))
            w.append_narrative_entry(kind=KIND,actor=actor,
                text=json.dumps(receipt,sort_keys=True,ensure_ascii=False),
                location_id=receipt["location_id"])
        return records


def pending(world, *, scope):
    """Eligible native cast requests from validated private retained ledger.

    Repeated discovery does not consume an offer. The original source
    must remain in the native journal. No public audience sees these receipts.
    """
    if scope!="synthetic":
        raise ValueError("Native casting cannot publish into canon")
    w=world
    with w.lock:
        log=w.get_narrative_log()
        sources={e["id"]:_entry(e) for e in log
                 if e["kind"] in ("npc_resolution","offscreen_resolution","scene_resolution")}
        accepted={(r["source_id"],r["name"].casefold())
                  for e in log if e["kind"]=="npc_debut_review"
                  for r in [json.loads(e["text"])]}
        facts=w.to_dict()["world_facts"]
        rows=[]
        for e in log:
            if e["kind"]!=KIND:
                continue
            receipt=json.loads(e["text"])
            if (not isinstance(receipt,dict)
                or set(receipt)!={"name","source_id","source_hash",
                                  "location_id","actor","minute","status"}
                or receipt["status"]!="pending_independent_npc_generation"
                or type(receipt["source_id"]) is not int
                or not isinstance(receipt["name"],str)
                or not 1<=len(receipt["name"].strip())<=120
                or facts.get(_cast_key(receipt))!=digest(receipt)):
                raise ValueError("Unverified original native cast receipt")
            source=sources.get(receipt["source_id"])
            if (source is None or digest(source)!=receipt["source_hash"]
                or source["actor"]!=receipt["actor"]
                or source["location_id"]!=receipt["location_id"]):
                raise ValueError("Native casting no longer has a retained causal source")
            if (receipt["source_id"],receipt["name"].casefold()) in accepted:
                continue
            if any(name.casefold()==receipt["name"].casefold() for name in w.all_npcs()):
                raise ValueError("Native cast identity occupied without source review")
            rows.append(receipt)
        if len(rows)>16:
            raise ValueError("Regional casting requires bounded backlog review")
        return rows
