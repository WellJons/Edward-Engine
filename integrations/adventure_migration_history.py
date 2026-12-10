"""Native Talemate archive of reviewed historical passages, not new events."""
import json
from integrations.canon_migration_history import review_history

def import_history(capture,inventory,review,*,scene,scope,live_supplement=None):
    from talemate.tale_mate import Scene
    from talemate.knowledge.mode import character_knowledge_enabled
    from talemate.knowledge.perspectives import set_source_perspectives,validate_saved_knowledge
    from talemate.scene_message import NarratorMessage
    if scope!="synthetic":
        raise ValueError("Canonical historical archive not activated")
    p=review["packet"]
    if review!=review_history(capture,inventory,viewer=p["viewer"],
            decisions=p["decisions"],reviewer=p["reviewer"],live_supplement=live_supplement):
        raise ValueError("Changed historical perspective review")
    if (not isinstance(scene,Scene) or not character_knowledge_enabled(scene)
        or p["viewer"] not in scene.character_data
        or scene.history or scene.archived_history or scene.layered_history
        or scene.shared_context or scene.agent_settings_link):
        raise ValueError("Fresh isolated native archive required")
    scene._agent_settings_opted_out=True
    # Historical order is reviewed, but calendar dates are not converted
    # into invented elapsed minutes. This is a separate reference archive,
    # not the active new simulation or a replay of past player actions.
    scene.start_ts=scene.ts=0
    for e in p["passages"]:
        marker={k:e[k] for k in ("source_id","source_hash","body_hash","start","end")}
        marker["review_hash"]=review["hash"]
        msg=NarratorMessage(message=e["text"],source="edward-legacy-history",
            meta={"edward_legacy_source":marker},present=[p["viewer"]])
        scene.insert_message_at(len(scene.history),msg)
        set_source_perspectives(scene,"message",msg.id,
            [{"audience":[p["viewer"]],"status":"ready","text":e["text"]}])
    data=json.loads(scene.json)
    validate_saved_knowledge(data)
    if len(data["history"])!=len(p["passages"]):
        raise ValueError("Native archive size differs")
    for e,m in zip(p["passages"],data["history"]):
        views=m.get("knowledge",{}).get("views",[])
        if (m["message"]!=e["text"] or m.get("present")!=[p["viewer"]]
            or len(views)!=1 or views[0]["audience"]!=[p["viewer"]]
            or views[0]["status"]!="ready" or views[0]["text"]!=e["text"]
            or views[0].get("stale",False)):
            raise ValueError("Native historical perspective differs")
    return {"scope":scope,"review":review["hash"],"count":len(p["passages"]),
        "status":"private_native_reference_archive","canonical_activation_allowed":False}
