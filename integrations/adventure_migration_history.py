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


async def archive_local_projection(base,candidate,*,capture,identities,source,scene,scope):
    """Append a restored local turn to the original isolated Talemate Scene.

    The native journal and director projection remain distinct: a translated
    or redacted passage is not passed off as the raw event. The archive is
    tied to the exact candidate checkpoint and is still noncanonical.
    """
    import copy
    from core.turns import digest
    from integrations.adventure_migration_perception import review_visible_local,_local
    from integrations.adventure_talemate_checkpoint import match_journal_extension
    from integrations.adventure_talemate_scene import _entry
    from talemate.character import Character
    from talemate.load import load_scene_from_data
    from talemate.scene_message import NarratorMessage,TimePassageMessage
    from talemate.knowledge.perspectives import set_source_perspectives,validate_saved_knowledge
    if (scope!="synthetic" or candidate.get("status")!="native_restored_local_candidate"
        or candidate["previous_checkpoint"]!=base["checkpoint"]["hash"]
        or candidate["plan"]!=base["plan"] or candidate["encounter_binding"]!=base["encounter_binding"]):
        raise ValueError("Expected matching restored local candidate and base")
    plan=candidate["plan"];binding=candidate["encounter_binding"]
    previous,old=_local(base["checkpoint"],plan,scope)
    current,new=_local(candidate["checkpoint"],plan,scope)
    projection=candidate["projection"];q=projection["packet"]
    if projection!=review_visible_local(base["checkpoint"],candidate["checkpoint"],capture,identities,plan,
            source,binding,decisions=q["decisions"],reviewer=q["reviewer"],scope=scope):
        raise ValueError("Changed restored director projection")
    viewer=current["player"]
    archived=base.get("talemate")
    if archived is None:
        if base["status"]!="native_restored_initial_session":
            raise ValueError("Prior local step must have a matching Talemate archive")
        scene.name="Edward restored local rehearsal"
        scene.project_name="edward_restored_local"
        scene.knowledge_eligibility="perception"
        scene.character_data={viewer:Character(name=viewer,is_player=True)}
        scene._agent_settings_opted_out=True
        scene.start_ts=scene.ts=previous["minute"]*60
    else:
        p=archived["packet"]
        if (digest(p)!=archived["hash"] or p["checkpoint"]!=base["checkpoint"]["hash"]
            or p["viewer"]!=viewer or p["minute"]!=previous["minute"]
            or p["status"]!="private_restored_talemate_archive"):
            raise ValueError("Prior Talemate archive differs from restored checkpoint")
        validate_saved_knowledge(p["native_scene"])
        await load_scene_from_data(scene,copy.deepcopy(p["native_scene"]),name="restored-local.json")
        actual=json.loads(scene.json)
        if actual["history"]!=p["native_scene"]["history"] or actual["ts"]!=previous["minute"]*60:
            raise ValueError("Native Talemate restore changed prior local messages")
    before=len(scene.history)
    appended=[]
    def add(msg,text,marker):
        scene.insert_message_at(len(scene.history),msg)
        set_source_perspectives(scene,"message",msg.id,
            [{"audience":[viewer],"status":"ready","text":text}])
        appended.append((text,marker))
    delta=current["minute"]-previous["minute"]
    if delta>0:
        text=f"Прошло {delta} мин."
        marker={"checkpoint":candidate["checkpoint"]["hash"],"kind":"elapsed"}
        add(TimePassageMessage(message=text,ts=delta*60,source="edward-restored",
            meta={"edward_restored":marker},present=[viewer]),text,marker)
    prior=old["narrative_log"]
    added=match_journal_extension(prior,new["narrative_log"]) if prior else new["narrative_log"]
    for raw in added:
        if raw["kind"]!="player_action":continue
        e=_entry(raw)
        if e["actor"]!=viewer or e["text"]!=candidate["step"].get("action"):
            raise ValueError("Native local action differs from human input")
        text="Действие Эда (намерение): "+e["text"]
        marker={"checkpoint":candidate["checkpoint"]["hash"],"entry_id":e["id"],
            "source_hash":digest(e),"kind":"player_intent"}
        add(NarratorMessage(message=text,source="edward-restored",
            meta={"edward_restored":marker},present=[viewer]),text,marker)
    for d in q["decisions"]:
        if d["channel"]=="omit":continue
        text=d["text"]
        marker={"checkpoint":candidate["checkpoint"]["hash"],"entry_id":d["id"],
            "source_hash":d["hash"],"projection_hash":projection["hash"],"kind":"director_projection"}
        add(NarratorMessage(message=text,source="edward-restored",
            meta={"edward_restored":marker},present=[viewer]),text,marker)
    native=json.loads(scene.json)
    validate_saved_knowledge(native)
    if (native["ts"]!=current["minute"]*60 or len(native["history"])!=before+len(appended)
        or native.get("knowledge_eligibility")!="perception" or native.get("shared_context")
        or native.get("agent_settings_file") or native.get("nodes_filename") or native.get("creative_nodes_filename")):
        raise ValueError("Native restored Talemate archive boundary differs")
    for m,(text,marker) in zip(native["history"][before:],appended):
        views=m.get("knowledge",{}).get("views",[])
        if (m["message"]!=text or m.get("present")!=[viewer]
            or m.get("meta",{}).get("edward_restored")!=marker or len(views)!=1
            or views[0]["audience"]!=[viewer] or views[0]["text"]!=text
            or views[0]["status"]!="ready" or views[0].get("stale",False)):
            raise ValueError("Restored archive changed projected source or audience")
    p={"status":"private_restored_talemate_archive","checkpoint":candidate["checkpoint"]["hash"],
        "projection":projection["hash"],"viewer":viewer,"minute":current["minute"],
        "native_scene":native,"canonical_activation_allowed":False}
    return {"packet":p,"hash":digest(p)}
