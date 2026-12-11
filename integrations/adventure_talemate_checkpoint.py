"""Pair existing native world and Talemate snapshots at one stopped boundary.

Talemate owns Scene JSON, perspectives and disclosures. Adventure already
owns the native combined world checkpoint. This module adds only a reviewed
source archive and an integrity-checked envelope; no replacement serializer,
clock engine, memory database or revision implementation.
"""
from __future__ import annotations

import copy
import json
from integrations.adventure_checkpoint import validate as validate_world,_digest
from integrations.adventure_talemate_scene import checked_turn,_entry,source_entries,first_source_id
from core.turns import digest

# Native Talemate scene segment bound. Full reviewed source history remains
# cumulative until a separate indexed source-store migration is qualified.
MAX_SESSION_TURNS=256
NATIVE_JOURNAL_LIMIT=2000


def _match_world(world_checkpoint,turn,*,historical=False):
    """Pinned native ledger location; validate exact source event identity."""
    w=validate_world(world_checkpoint)
    p=checked_turn(turn)
    if (w["minute"]<p["minute"] or (not historical and w["minute"]!=p["minute"])
        or w["player"]!=p["viewer"]):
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
    for e in source_entries(p):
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
    if (not isinstance(scene,Scene) or not character_knowledge_enabled(scene)
        or p["viewer"] not in scene.character_data
        or scene.history or scene.archived_history or scene.layered_history
        or scene.shared_context or scene.agent_settings_link):
        raise ValueError("Expected fresh isolated perspective archive")
    # This first archive is anchored to the saved boundary. A real ongoing
    # story must record native TimePassageMessages for later elapsed time.
    scene.start_ts=scene.ts=p["minute"]*60
    scene._agent_settings_opted_out=True
    _append_entries(scene,turn,p)
    return len(scene.history)


def _append_entries(scene,turn,p):
    from talemate.knowledge.perspectives import set_source_perspectives
    from talemate.scene_message import NarratorMessage
    for e in source_entries(p):
        msg=NarratorMessage(message=e["text"],source="edward-adventure",
            meta={"edward_source":{"run_id":p["run_id"],"entry_id":e["id"],
                   "kind":e["kind"],"source_hash":digest(e),"turn_hash":turn["hash"]}},
            present=[p["viewer"]])
        # Native insertion is intentionally used rather than the auto-
        # progressing push_history signals of a live scene.
        scene.insert_message_at(len(scene.history),msg)
        set_source_perspectives(scene,"message",msg.id,
            [{"audience":[p["viewer"]],"status":"ready","text":e["text"]}])


def _check_scene_data(data,p,turn_hash):
    if (data.get("knowledge_eligibility")!="perception"
        or data.get("shared_context") or data.get("agent_settings_file")
        or data.get("nodes_filename") or data.get("creative_nodes_filename")
        or not data.get("agent_settings_opted_out")
        or data.get("ts")!=p["minute"]*60 or data.get("start_ts")!=p["minute"]*60):
        raise ValueError("Incompatible native scene boundary or external references")
    history=data["history"]
    expected=source_entries(p)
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
    # Native prepare_scene_data and _prepare_history mutate their input
    # (including popping message IDs/types); never lend the sealed snapshot.
    await load_scene_from_data(scene,copy.deepcopy(data["native_scene"]),name="diagnostic-combined.json")
    p=checked_turn(data["turn"])
    _check_scene_data(json.loads(scene.json),p,data["turn"]["hash"])
    return scene


def _session_turns(turns,*,first_revision=1,limit=MAX_SESSION_TURNS):
    """Bounded diagnostic session, not a second narrative engine."""
    if not isinstance(turns,list) or not turns or (limit is not None and len(turns)>limit):
        raise ValueError("Expected bounded reviewed turn sequence")
    packets=[checked_turn(t) for t in turns]
    first=packets[0]
    if first["revision"]!=first_revision:
        raise ValueError("Session must begin at first approved turn")
    for previous,p in zip(packets,packets[1:]):
        if (p["viewer"]!=first["viewer"] or p["run_id"]!=first["run_id"]
            or p["revision"]!=previous["revision"]+1
            or p["minute"]<previous["minute"]
            or first_source_id(p)<=previous["consequences"][-1]["id"]):
            raise ValueError("Discontinuous reviewed turn sequence")
    return packets


def native_journal(world_checkpoint):
    w=validate_world(world_checkpoint)
    gm=w["native_adventure"]["game_masters"]
    found=[m["components"]["context_components"]["__world_ledger__"]
           for m in gm.values() if "__world_ledger__" in m["components"]["context_components"]]
    if len(found)!=1 or found[0]["clock_minutes"]!=w["minute"] or found[0]["player_name"]!=w["player"]:
        raise ValueError("Invalid native world boundary")
    log=found[0]["narrative_log"]
    if (not isinstance(log,list) or len(log)>NATIVE_JOURNAL_LIMIT
        or any(type(e.get("id")) is not int or e["id"]<1 for e in log)
        or any(b["id"]!=a["id"]+1 for a,b in zip(log,log[1:]))
        or (log and log[0]["id"]!=1 and len(log)!=NATIVE_JOURNAL_LIMIT)):
        raise ValueError("Native journal is not a contiguous retained suffix")
    return w,log


def _match_session_world(world_checkpoint,turns,*,segmented=False):
    packets=_session_turns(turns,limit=None if segmented else MAX_SESSION_TURNS)
    w,log=native_journal(world_checkpoint)
    if not log:
        raise ValueError("Missing native journal")
    first=log[0]["id"]
    indexed={e["id"]:e for e in log}
    for p in packets:
        if p["viewer"]!=w["player"] or p["minute"]>w["minute"]:
            raise ValueError("World and reviewed turn boundary mismatch")
        for e in source_entries(p):
            if e["id"]<first and p is not packets[-1]:
                # Older sources were validated before eviction when archived.
                # This is not authentication of an arbitrary re-sealed save.
                continue
            if e["id"] not in indexed or _entry(indexed[e["id"]])!=e:
                raise ValueError("Reviewed source does not match retained native journal")
    _match_world(world_checkpoint,turns[-1])
    actual=[_entry(e) for e in log if e["kind"]=="player_action"]
    if actual!=[p["action"] for p in packets if p["action"] is not None and p["action"]["id"]>=first]:
        raise ValueError("Unreviewed or missing player turn in retained journal")
    return packets


def match_journal_extension(old,new):
    """Require overlap with the actual prior approved native journal.

    Only front eviction under the original 2000-entry cap is allowed.
    No gap, rewrite, lost new action, or unobserved whole-window rollover.
    """
    if not old or not new:
        raise ValueError("Missing native journal at continuation")
    first,last=new[0]["id"],old[-1]["id"]
    if first>last or new[-1]["id"]<=last or first<old[0]["id"]:
        raise ValueError("Native journal continuity lost")
    retained=[e for e in old if e["id"]>=first]
    if new[:len(retained)]!=retained:
        raise ValueError("Candidate changed approved world journal")
    return [e for e in new if e["id"]>last]


def _time_message(previous,p):
    return f"{p['minute']-previous['minute']} minutes elapsed."


def _check_session_scene(data,turns,*,first_revision=1):
    packets=_session_turns(turns,first_revision=first_revision,limit=MAX_SESSION_TURNS)
    first,last=packets[0],packets[-1]
    if (data.get("knowledge_eligibility")!="perception"
        or data.get("shared_context") or data.get("agent_settings_file")
        or data.get("nodes_filename") or data.get("creative_nodes_filename")
        or not data.get("agent_settings_opted_out")
        or data.get("archived_history") or data.get("layered_history")
        or data.get("start_ts")!=first["minute"]*60
        or data.get("ts")!=last["minute"]*60):
        raise ValueError("Incompatible cumulative native scene")
    history=data["history"]
    cursor=0
    def take():
        nonlocal cursor
        if cursor>=len(history):
            raise ValueError("Missing native session history")
        m=history[cursor]
        cursor+=1
        return m
    def view(m,text,p):
        views=m.get("knowledge",{}).get("views",[])
        if (m.get("message")!=text or m.get("present")!=[p["viewer"]]
            or len(views)!=1 or views[0]["audience"]!=[p["viewer"]]
            or views[0]["status"]!="ready" or views[0]["text"]!=text
            or views[0].get("stale",False)):
            raise ValueError("Native session view differs from reviewed source")
    for i,(turn,p) in enumerate(zip(turns,packets)):
        if i and p["minute"]>packets[i-1]["minute"]:
            m=take()
            if (m.get("typ")!="time" or m.get("ts")!=(p["minute"]-packets[i-1]["minute"])*60
                or (m.get("meta") or {}).get("edward_time")!={
                    "from":turns[i-1]["hash"],"to":turn["hash"]}):
                raise ValueError("Changed native time passage")
            view(m,_time_message(packets[i-1],p),p)
        for e in source_entries(p):
            m=take()
            if (m.get("typ")!="narrator" or (m.get("meta") or {}).get("edward_source")!={
                "run_id":p["run_id"],"entry_id":e["id"],"kind":e["kind"],
                "source_hash":digest(e),"turn_hash":turn["hash"]}):
                raise ValueError("Changed native session source")
            view(m,e["text"],p)
    if cursor!=len(history):
        raise ValueError("Unexpected native session history")
    return data


def append_reviewed_source(scene,previous_turns,turn,*,world_checkpoint,scope,all_turns=None):
    """Continue an isolated, restored native scene; keep prior message IDs.

    Source visibility still requires actual trusted review. A failed
    append must be discarded; callers restore the last approved boundary.
    No unreviewed narrator draft is inserted here.
    """
    if scope!="synthetic":
        raise ValueError("Canonical session not approved")
    from talemate.tale_mate import Scene
    from talemate.scene_message import TimePassageMessage
    from talemate.knowledge.perspectives import set_source_perspectives
    if not isinstance(scene,Scene):
        raise TypeError("Expected original Talemate Scene")
    start=previous_turns[0]["packet"]["revision"]
    _check_session_scene(json.loads(scene.json),previous_turns,first_revision=start)
    turns=[*previous_turns,turn]
    if all_turns is not None and all_turns[-len(turns):]!=turns:raise ValueError("Active segment differs from cumulative sources")
    packets=_match_session_world(world_checkpoint,all_turns if all_turns is not None else turns,segmented=all_turns is not None)
    previous,p=packets[-2:]
    if p["minute"]>previous["minute"]:
        text=_time_message(previous,p)
        msg=TimePassageMessage(message=text,ts=(p["minute"]-previous["minute"])*60,
            source="edward-adventure",meta={"edward_time":{
                "from":previous_turns[-1]["hash"],"to":turn["hash"]}},
            present=[p["viewer"]])
        scene.insert_message_at(len(scene.history),msg)
        set_source_perspectives(scene,"message",msg.id,
            [{"audience":[p["viewer"]],"status":"ready","text":text}])
    _append_entries(scene,turn,p)
    _check_session_scene(json.loads(scene.json),turns,first_revision=start)
    return len(scene.history)


def pair_session_checkpoint(world_checkpoint,turns,scene,*,scope,segment=None):
    """Latest native world + cumulative native Talemate scene, one boundary."""
    if scope!="synthetic":
        raise ValueError("Canonical session not approved")
    from talemate.tale_mate import Scene
    from talemate.knowledge.perspectives import validate_saved_knowledge
    if not isinstance(scene,Scene):
        raise TypeError("Expected original Talemate Scene")
    _match_session_world(world_checkpoint,turns,segmented=segment is not None)
    active=segment_turns(turns,segment)
    data=_check_session_scene(json.loads(scene.json),active,first_revision=active[0]["packet"]["revision"])
    validate_saved_knowledge(data)
    payload={"schema":3 if segment else 2,"scope":scope,"world":world_checkpoint,"turns":turns,"native_scene":data}
    if segment is not None:payload["segment"]=segment
    payload=json.loads(json.dumps(payload,ensure_ascii=False,allow_nan=False))
    return {"packet":payload,"sha256":_digest(payload)}


def validate_session(pair):
    if (not isinstance(pair,dict) or set(pair)!={"packet","sha256"}
        or _digest(pair["packet"])!=pair["sha256"]):
        raise ValueError("Session checkpoint integrity mismatch")
    data=pair["packet"]
    keys={"schema","scope","world","turns","native_scene"}
    if (data.get("schema") not in (2,3) or data.get("scope")!="synthetic"
        or set(data)!=(keys|{"segment"} if data["schema"]==3 else keys)):
        raise ValueError("Unsupported native session checkpoint")
    if data["schema"]==3 and not isinstance(data["segment"],dict):raise ValueError("Missing segment anchor")
    turns=data["turns"]
    _match_session_world(data["world"],turns,segmented=data["schema"]==3)
    active=segment_turns(turns,data.get("segment"))
    _check_session_scene(data["native_scene"],active,first_revision=active[0]["packet"]["revision"])
    return data


def restore_source_archive(pair,*,scene,scope):
    """Restore the narrow synthetic source archive, not a live Talemate game.

    Original Talemate message loader preserves IDs and perspective records.
    No vector database, agent stack, client, or side-effectful scene loader
    is needed to append exact source messages. Full scene restore remains
    available separately for fully initialized native runtimes.
    """
    if scope!="synthetic":
        raise ValueError("Canonical archive restore not approved")
    from talemate.tale_mate import Scene
    from talemate.character import Character
    from talemate.load import _load_history,load_scene_perspectives
    from talemate.knowledge.perspectives import validate_saved_knowledge,bind_perspective_sources
    data=validate_session(pair)
    saved=data["native_scene"]
    if not isinstance(scene,Scene) or scene.history or scene.shared_context or scene.character_data:
        raise ValueError("Expected empty source archive scene")
    if saved.get("active_characters") or saved.get("intro_knowledge") or saved.get("intro") or saved.get("description"):
        raise ValueError("Active Talemate scenes require the full native loader")
    knowledge=validate_saved_knowledge(saved)
    if knowledge and knowledge.disclosures:
        raise ValueError("Disclosures require the full native loader")
    scene.knowledge_eligibility="perception"
    scene._agent_settings_opted_out=True
    scene.name=saved["name"]
    scene.project_name=saved["project_name"]
    scene.id=saved["id"]
    scene.memory_id=saved["memory_id"]
    scene.memory_session_id=saved.get("memory_session_id")
    scene.saved_memory_session_id=saved.get("saved_memory_session_id")
    scene.character_data={name:Character(**copy.deepcopy(character))
                          for name,character in saved["character_data"].items()}
    scene.perspectives=load_scene_perspectives(saved)
    scene.history=_load_history(copy.deepcopy(saved["history"]))
    scene.knowledge=knowledge
    scene.start_ts=saved["start_ts"]
    scene.fix_time()
    bind_perspective_sources(scene)
    active=segment_turns(data["turns"],data.get("segment"))
    restored=json.loads(scene.json)
    _check_session_scene(restored,active,first_revision=active[0]["packet"]["revision"])
    validate_saved_knowledge(restored)
    if restored["history"]!=saved["history"] or restored["knowledge"]!=saved["knowledge"]:
        raise ValueError("Source archive restore changed message or knowledge records")
    return scene


async def restore_native_session(pair,*,scene,scope):
    """Original Talemate loader; restore the corresponding world separately."""
    if scope!="synthetic":
        raise ValueError("Canonical session not approved")
    from talemate.tale_mate import Scene
    from talemate.load import load_scene_from_data
    from talemate.knowledge.perspectives import validate_saved_knowledge
    data=validate_session(pair)
    if not isinstance(scene,Scene) or scene.history or scene.shared_context:
        raise ValueError("Expected fresh isolated native scene")
    validate_saved_knowledge(data["native_scene"])
    # Native prepare_scene_data and _prepare_history mutate their input
    # (including popping message IDs/types); never lend the sealed snapshot.
    await load_scene_from_data(scene,copy.deepcopy(data["native_scene"]),name="diagnostic-session.json")
    active=segment_turns(data["turns"],data.get("segment"))
    _check_session_scene(json.loads(scene.json),active,first_revision=active[0]["packet"]["revision"])
    return scene


def segment_turns(turns,segment):
    """The native scene contains only this segment; source history stays full."""
    if segment is None:
        _session_turns(turns,limit=MAX_SESSION_TURNS)
        return turns
    if not isinstance(segment,dict) or set(segment)!={"first_revision","previous_pair","previous_turn","previous_minute","prefix_hash"}:
        raise ValueError("Invalid native segment anchor")
    import re
    first=segment["first_revision"]
    if (type(first) is not int or first<=1 or first>len(turns)
        or (first-1)%MAX_SESSION_TURNS!=0
        or not isinstance(segment["previous_pair"],str) or not re.fullmatch(r"[a-f0-9]{64}",segment["previous_pair"])):
        raise ValueError("Invalid native segment boundary")
    prefix=turns[:first-1];last=prefix[-1]
    if (segment["previous_turn"]!=last["hash"] or segment["previous_minute"]!=last["packet"]["minute"]
        or segment["prefix_hash"]!=digest(prefix)):
        raise ValueError("Changed prior segment source anchor")
    active=turns[first-1:]
    _session_turns(active,first_revision=first,limit=MAX_SESSION_TURNS)
    return active


def next_segment(base):
    """Return exact next anchor and rollover decision from approved predecessor."""
    if base is None:return None,False
    data=validate_session(base)
    turns=data["turns"];segment=data.get("segment")
    if len(segment_turns(turns,segment))<MAX_SESSION_TURNS:return segment,False
    return {"first_revision":len(turns)+1,"previous_pair":base["sha256"],
        "previous_turn":turns[-1]["hash"],"previous_minute":turns[-1]["packet"]["minute"],
        "prefix_hash":digest(turns)},True


def validate_segment_extension(pair,base):
    data=validate_session(pair)
    expected,rollover=next_segment(base)
    if data.get("segment")!=expected:raise ValueError("Segment not bound to approved predecessor")
    previous=base["packet"]["turns"] if base is not None else []
    if len(data["turns"])!=len(previous)+1 or data["turns"][:-1]!=previous:
        raise ValueError("Changed cumulative reviewed source prefix")
    if base is not None and not rollover:
        old=base["packet"]["native_scene"]["history"]
        if data["native_scene"]["history"][:len(old)]!=old:
            raise ValueError("Previous native scene messages changed")
    return data
