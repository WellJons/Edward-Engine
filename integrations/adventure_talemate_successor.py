"""Open a fresh native Talemate perspective after reviewed successor handoff.

Only the bounded reviewed memory projection from Concordia enters this
process. The full former protagonist archive and native world checkpoint
are deliberately not inputs. No world/controller migration or publishing.
"""
from __future__ import annotations
import re
from core.turns import digest

def seed_perspective(scene,perspective,*,expected_world,expected_handoff,actor,scope):
    from talemate.tale_mate import Scene
    from talemate.character import Character
    from talemate.scene_message import NarratorMessage
    from talemate.knowledge.perspectives import set_source_perspectives
    if (scope!="synthetic" or not isinstance(perspective,dict)
        or set(perspective)!={"packet","hash"} or digest(perspective["packet"])!=perspective["hash"]):
        raise ValueError("Exact reviewed synthetic perspective required")
    p=perspective["packet"]
    if (set(p)!={"scope","world","handoff","actor","minute","memories","status","publication_allowed"}
        or p["scope"]!=scope or p["world"]!=expected_world or p["handoff"]!=expected_handoff
        or not all(isinstance(h,str) and re.fullmatch(r"[a-f0-9]{64}",h)
            for h in (expected_world,expected_handoff))
        or p["actor"]!=actor or not isinstance(actor,str) or not actor.strip()
        or type(p["minute"]) is not int or p["minute"]<0
        or p["status"]!="reviewed_private_perspective" or p["publication_allowed"] is not False
        or not isinstance(p["memories"],list) or len(p["memories"])>12):
        raise ValueError("Perspective does not match exact successor boundary")
    seen=set()
    for item in p["memories"]:
        if (not isinstance(item,dict) or set(item)!={"hash","text"}
            or not isinstance(item["text"],str) or not item["text"].strip()
            or len(item["text"])>2000 or digest(item["text"])!=item["hash"]
            or item["hash"] in seen):
            raise ValueError("Changed or duplicate reviewed recollection")
        seen.add(item["hash"])
    if (not isinstance(scene,Scene) or scene.history or scene.archived_history or scene.layered_history
        or scene.shared_context or scene.agent_settings_link or scene.world_state.suggestions
        or scene.character_data or list(scene.characters)
        or (scene.knowledge and scene.knowledge.disclosures)
        or scene.knowledge_eligibility!="perception"):
        raise ValueError("Expected new isolated successor scene")
    scene._agent_settings_opted_out=True
    scene.start_ts=scene.ts=p["minute"]*60
    character=Character(name=actor,is_player=True)
    scene.character_data={actor:character}
    for item in p["memories"]:
        # Explicitly distinguish recollection from present external truth.
        text="Personal recollection (not a new event): "+item["text"]
        msg=NarratorMessage(message=text,source="edward-successor-memory",
            present=[actor],meta={"edward_successor_memory":item["hash"],
                                  "edward_perspective":perspective["hash"]})
        scene.insert_message_at(len(scene.history),msg)
        set_source_perspectives(scene,"message",msg.id,
            [{"audience":[actor],"status":"ready","text":text}])
    return {"scope":scope,"world":expected_world,"handoff":expected_handoff,
        "actor":actor,"minute":p["minute"],"perspective":perspective["hash"],
        "status":"detached_perspective_seeded","publication_allowed":False}
