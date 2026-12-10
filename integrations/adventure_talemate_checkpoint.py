"""Pair existing native world and Talemate snapshots at one stopped boundary.

Talemate owns Scene JSON, perspectives and disclosures. Adventure already
owns the native combined world checkpoint. This module adds only a reviewed
source archive and an integrity-checked envelope; no replacement serializer,
clock engine, memory database or revision implementation.
"""
from __future__ import annotations

import json
from integrations.adventure_checkpoint import validate as validate_world,_digest
from integrations.adventure_talemate_scene import checked_turn,_entry
from core.turns import digest


def _match_world(world_checkpoint,turn):
    """Pinned native ledger location; validate exact source event identity."""
    w=validate_world(world_checkpoint)
    p=checked_turn(turn)
    if w["minute"]!=p["minute"] or w["player"]!=p["viewer"]:
        raise ValueError("World and reviewed turn boundary mismatch")
    gm=w["native_adventure"]["game_masters"]
    # Pinned Adventure component key; no Concordia import on Talemate side.
    ledgers=[m["components"]["context_components"]["__world_ledger__"]
             for m in gm.values() if "__world_ledger__" in m["components"]["context_components"]]
    if len(ledgers)!=1:
        raise ValueError("Expected exactly one native Adventure ledger")
    ledger=ledgers[0]
    if ledger["clock_minutes"]!=w["minute"] or ledger["player_name"]!=w["player"]:
        raise ValueError("Native ledger boundary mismatch")
    indexed={e["id"]:e for e in ledger["narrative_log"]}
    for e in [p["action"],*p["consequences"]]:
        if e["id"] not in indexed or _entry(indexed[e["id"]])!=e:
            raise ValueError("Reviewed source does not match native saved world")
    return p


def archive_reviewed_source(scene, turn, *, scope):
    """Native messages with exact approved text and only the player's view.

    This imports source text, NOT unreviewed narrator drafts. Other present
    characters' views are not guessed. A fresh diagnostic archive only:
    do not append to an arbitrary live Talemate story. No auto-progress.
    """
    if scope!="synthetic":
        raise ValueError("Canonical archive not approved")
    p=checked_turn(turn)
    from talemate.tale_mate import Scene
    from talemate.knowledge.mode import character_knowledge_enabled
    from talemate.knowledge.perspectives import set_source_perspectives
    from talemate.scene_message import NarratorMessage
    if (not isinstance(scene,Scene) or not character_knowledge_enabled(scene)
        or p["viewer"] not in scene.character_data
        or scene.history or scene.archived_history or scene.layered_history
        or scene.shared_context or scene.agent_settings_link):
        raise ValueError("Expected fresh isolated perspective archive")
    # This first archive is anchored to the saved boundary. A real ongoing
    # story must record native TimePassageMessages for later elapsed time.
    scene.start_ts=scene.ts=p["minute"]*60
    scene._agent_settings_opted_out=True
    for e in [p["action"],*p["consequences"]]:
        msg=NarratorMessage(message=e["text"],source="edward-adventure",
            meta={"edward_source":{"run_id":p["run_id"],"entry_id":e["id"],
                   "kind":e["kind"],"source_hash":digest(e),"turn_hash":turn["hash"]}},
            present=[p["viewer"]])
        # Native insertion is intentionally used rather than the auto-
        # progressing push_history signals of a live scene.
        scene.insert_message_at(len(scene.history),msg)
        set_source_perspectives(scene,"message",msg.id,
            [{"audience":[p["viewer"]],"status":"ready","text":e["text"]}])
    return len(scene.history)


def _check_scene_data(data,p,turn_hash):
    if (data.get("knowledge_eligibility")!="perception"
        or data.get("shared_context") or data.get("agent_settings_file")
        or data.get("nodes_filename") or data.get("creative_nodes_filename")
        or not data.get("agent_settings_opted_out")
        or data.get("ts")!=p["minute"]*60 or data.get("start_ts")!=p["minute"]*60):
        raise ValueError("Incompatible native scene boundary or external references")
    history=data["history"]
    expected=[p["action"],*p["consequences"]]
    if len(history)!=len(expected):
        raise ValueError("Unexpected archive history")
    for e,m in zip(expected,history):
        marker=(m.get("meta") or {}).get("edward_source")
        if (marker!={"run_id":p["run_id"],"entry_id":e["id"],"kind":e["kind"],
                     "source_hash":digest(e),"turn_hash":turn_hash}
            or m["message"]!=e["text"] or m.get("present")!=[p["viewer"]]):
            raise ValueError("Archive source identity changed")
        views=m.get("knowledge",{}).get("views",[])
        if (len(views)!=1 or views[0]["audience"]!=[p["viewer"]]
            or views[0]["status"]!="ready" or views[0]["text"]!=e["text"]
            or views[0].get("stale",False)):
            raise ValueError("Archive view differs from reviewed source")
    return data


def pair_checkpoint(world_checkpoint,turn,scene,*,scope):
    """Read both native save formats, without mutating either world."""
    if scope!="synthetic":
        raise ValueError("Canonical pair not approved")
    p=_match_world(world_checkpoint,turn)
    from talemate.tale_mate import Scene
    from talemate.knowledge.perspectives import validate_saved_knowledge
    if not isinstance(scene,Scene):
        raise TypeError("Expected native Talemate scene")
    data=_check_scene_data(json.loads(scene.json),p,turn["hash"])
    validate_saved_knowledge(data)
    payload={"schema":1,"scope":scope,"world":world_checkpoint,"turn":turn,
             "native_scene":data}
    payload=json.loads(json.dumps(payload,ensure_ascii=False,allow_nan=False))
    return {"packet":payload,"sha256":_digest(payload)}


def validate_pair(pair):
    if (not isinstance(pair,dict) or set(pair)!={"packet","sha256"}
        or _digest(pair["packet"])!=pair["sha256"]):
        raise ValueError("Combined checkpoint integrity mismatch")
    data=pair["packet"]
    if data.get("schema")!=1 or data.get("scope")!="synthetic":
        raise ValueError("Unsupported combined checkpoint")
    p=_match_world(data["world"],data["turn"])
    _check_scene_data(data["native_scene"],p,data["turn"]["hash"])
    return data


async def restore_native_scene(pair,*,scene,scope):
    """Use original Talemate loader into a fresh isolated scene.

    Caller must independently restore the matching native world checkpoint.
    This is snapshot restore, not a fork of Talemate's revision database.
    Do not use shared-world references or external memory indexes.
    """
    if scope!="synthetic":
        raise ValueError("Canonical restore not approved")
    data=validate_pair(pair)
    from talemate.tale_mate import Scene
    from talemate.load import load_scene_from_data
    from talemate.knowledge.perspectives import validate_saved_knowledge
    if not isinstance(scene,Scene) or scene.history or scene.shared_context:
        raise ValueError("Expected fresh native scene")
    validate_saved_knowledge(data["native_scene"])
    await load_scene_from_data(scene,data["native_scene"],name="diagnostic-combined.json")
    p=checked_turn(data["turn"])
    _check_scene_data(json.loads(scene.json),p,data["turn"]["hash"])
    return scene
