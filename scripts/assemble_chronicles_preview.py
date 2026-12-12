"""Assemble the actual stopped encounter using existing private projections.

No model calls, no world tick, no write to Notion/SQL. This is a structural
preview, not a playable canonical checkpoint. Unknown inventory/costs and
offscreen locations are left unresolved rather than guessed.
"""
import argparse
import json
from pathlib import Path
from core.turns import digest
from integrations.canon_migration_geography import review_route_durations
from integrations.canon_migration_physical import review_profile,review_condition
from integrations.canon_migration_plan import prepare_plan,plan_summary
from integrations.canon_migration_perception import bind_encounter
from integrations.canon_migration_mapping import material_candidates
from scripts.native_turn import write_new


def build_preview(directory,*,notion_profiles=None):
    directory=Path(directory).resolve()
    root=Path(__file__).resolve().parents[1]
    if directory.is_relative_to(root):
        raise ValueError("Keep the private migration directory outside checkout")
    def load(name):
        return json.loads((directory/(name+".json")).read_text(encoding="utf-8-sig"))
    capture,identities,geography,physical=(load(k) for k in ("capture","identities","geography","physical"))
    encounter=load("encounter_review")
    actors={x["actor"]:x for x in identities["packet"]["actors"]}
    positions={x["actor"]:x for x in geography["packet"]["positions"]}
    player=next(x for x in actors.values() if x["controller"]=="player")
    reviewer="Structural preview of reviewed stopped encounter; not canonical approval"
    # Exact original location IDs; no invented durations or edges.
    routes=review_route_durations(capture,geography,
        locations={x["id"]:x["id"] for x in geography["packet"]["places"]},reviews=[],reviewer=reviewer)
    placements=[]
    for row in encounter["review"]["packet"]["actors"]:
        if row["access"] not in ("same_room","adjacent_visible"):continue
        aid=row["actor"]
        a=actors[aid]
        pos=positions[aid]
        if not pos["native_placement_allowed"] or a["source_location"]!=player["source_location"]:
            raise ValueError("Encounter location does not match exact runtime")
        material=material_candidates(capture,identities,actor=aid)
        # Exact personal grounding and already-confirmed personal claim
        # access only. This selection is for the stopped diagnostic, not
        # an authorization to expose a private NPC profile to a shared LLM.
        placements.append({"actor":aid,"card_hash":a["card_hash"],"location":routes["packet"]["locations"][a["source_location"]],
            "claim_hashes":[digest(x) for x in a["known_claim_candidates"]],
            "material_hashes":list(dict.fromkeys(digest(x) for x in material["packet"]["candidates"])),
            "profile":None,"conditions":[],"evidence":row["evidence"]})
    if not placements:raise ValueError("No reviewed NPCs in current encounter")
    # Keep the verified current injury; no invented recovery time, body
    # loss, movement prohibition or energy cost. No capability is enabled.
    pa=next(x for x in physical["packet"]["conditions"] if x["actor"]==player["actor"])
    conditions=[]
    value=pa["physical_fields"].get("injuries")
    if isinstance(value,str) and value.strip():
        source={"actor":player["actor"],"field":"injuries","value":value,"actor_hash":pa["actor_hash"]}
        conditions.append(review_condition(capture,identities,physical,actor=player["actor"],field="injuries",
            source_hash=digest(source),blocks=[],prevents_movement=False,min_recovery_minutes=None,
            evidence="Existing stopped runtime injury; no new duration or specific prohibition established",reviewer=reviewer))
    profile=review_profile(capture,identities,physical,actor=player["actor"],holder="preview:player",
        reviews=[],reviewer=reviewer)
    plan=prepare_plan(capture,identities,geography,routes,physical,placements=placements,reviewer=reviewer,
        player_physical={"profile":profile,"conditions":conditions},notion_profiles=notion_profiles)
    binding=bind_encounter(capture,identities,plan,encounter["source"],encounter["review"],scope="synthetic")
    return (capture,identities,geography,routes,physical,plan),binding


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--astra-bridge",type=Path,help="Construct a native restored session, not only a detached ledger")
    parser.add_argument("--resume-session",type=Path,help="Advance an existing stopped restored session on a disposable branch")
    parser.add_argument("--talemate-python",type=Path,help="Use the already installed Talemate environment to archive the step")
    choice=parser.add_mutually_exclusive_group()
    choice.add_argument("--action",help="Exactly one voluntary human action")
    choice.add_argument("--world-step",action="store_true",help="Advance one actual local NPC without taking a human action")
    parser.add_argument("--allow-shared-director",action="store_true",help="Allow Astra to receive fictional director/NPC context in a shared chat; not isolated")
    a=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    target=a.out.resolve()
    if target.is_relative_to(root) or target.exists():
        parser.error("Use a new private output file outside checkout")
    if a.resume_session is not None:
        if a.astra_bridge is None or not a.allow_shared_director or (a.action is None and not a.world_step):
            parser.error("Resuming requires explicit Astra director and one action or world-step")
        if a.resume_session.resolve().is_relative_to(root):parser.error("Keep session outside checkout")
    elif a.action is not None or a.world_step or a.talemate_python is not None:parser.error("Use --resume-session to play an existing checkpoint")
    if a.talemate_python is not None and not a.talemate_python.is_file():parser.error("Existing Talemate Python not found")
    profiles_path=a.data/"notion_profiles.json"
    notion_profiles=json.loads(profiles_path.read_text(encoding="utf-8-sig")) if profiles_path.is_file() else None
    args,binding=build_preview(a.data,notion_profiles=notion_profiles)
    if a.astra_bridge is not None:
        if not a.allow_shared_director:parser.error("Explicit shared director opt-in required")
        if a.astra_bridge.resolve().is_relative_to(root):parser.error("Keep bridge outside checkout")
        if a.resume_session is not None:
            return advance_session(a.data,target,args,binding,notion_profiles,bridge=a.astra_bridge,
                previous=a.resume_session,action=a.action,talemate_python=a.talemate_python)
        return initialize_session(a.data,target,args,binding,notion_profiles,bridge=a.astra_bridge)
    if a.allow_shared_director:parser.error("Shared director requires --astra-bridge")
    from integrations.adventure_migration_assembly import assemble
    world,guard,resources=assemble(*args,scope="synthetic",notion_profiles=notion_profiles)
    try:
        # Store only in the private local file, never print the hidden
        # identities or personal state to the terminal.
        saved={"status":"private_structural_preview","plan":args[-1],"routes":args[3],
            "encounter_binding":binding,"world":world.to_dict(),
            "physical":guard.physical.snapshot(),"canonical_activation_allowed":False}
        write_new(target,saved)
        print(json.dumps({"status":"native_structural_assembly_ok","source_scene":args[-1]["packet"]["boundary"]["source_scene"],
            "registered_places":len(saved["world"]["locations"]),"local_npcs":len(saved["world"]["npcs"]),
            "player_conditions":len(guard.physical.injuries(args[-1]["packet"]["player"])),
            "clock_minutes":world.clock_minutes,"model_calls":0,"plan_summary":plan_summary(args[-1]),
            "canonical_activation_allowed":False},ensure_ascii=False))
    finally:
        guard.close();resources.close();world.bus.close()


def initialize_session(data,target,args,binding,profiles,*,bridge):
    """Build the existing original Adventure session from automatic sources.

    This produces a stopped initial native checkpoint with human and NPC
    components, not a played scene and not a new game engine.
    """
    from local_web import canon_memory
    from integrations.canon_migration_player import resume_from_sources
    from integrations.adventure_migration_session import open_rehearsal,snapshot_local,close_rehearsal
    if profiles is None:raise ValueError("Prepare actual Notion profiles first")
    memory=canon_memory.load(data/"notion-memory")
    player=json.loads((data/"player_source.json").read_text(encoding="utf-8-sig"))
    review=json.loads((data/"encounter_review.json").read_text(encoding="utf-8-sig"))
    plan=args[-1]
    resume=resume_from_sources(args[0],plan,player,memory,reviewer="Recovered local boundary",scope="synthetic")
    director={"bridge":str(Path(bridge).resolve()),"request":"resume-init-"+plan["hash"][:40],
        "allow_shared_director":True}
    def no_input(_):raise RuntimeError("Initial checkpoint must not consume a player action")
    session=open_rehearsal(*args,resume,input_reader=no_input,model=None,scope="synthetic",
        encounter={"source":review["source"],"binding":binding},notion_profiles=profiles,
        astra_director=director,notion_memory=memory)
    try:
        checkpoint=snapshot_local(session,scope="synthetic")
        saved={"status":"native_restored_initial_session","plan":plan,"routes":args[3],
            "encounter_binding":binding,"resume":resume,"checkpoint":checkpoint,
            "canonical_activation_allowed":False}
        write_new(target,saved)
        print(json.dumps({"status":saved["status"],"source_scene":plan["packet"]["boundary"]["source_scene"],
            "local_npcs":len(plan["packet"]["seeds"]),"clock_minutes":checkpoint["packet"]["minute"],
            "notion_profiles_applied":True,"inventory_complete":False,
            "model":"astra_shared_director","isolated_context":False,
            "canonical_activation_allowed":False},ensure_ascii=False))
    finally:close_rehearsal(session)



def scene_followup_actor(sim,projection):
    """Use an optional actor handoff from the existing NPC inference.

    No planning call and no forced crowd reaction. The native actor still
    chooses their own action from approved personal observations.
    """
    from integrations.adventure_physical import deceased
    decisions=projection["packet"]["decisions"]
    if not decisions or decisions[-1]["channel"] not in ("direct","nonverbal"):return None
    ids={d["id"] for d in decisions}
    events=[e for e in sim.ledger.get_narrative_log() if e["id"] in ids and e["kind"]=="npc_resolution"]
    if not events or events[-1]["id"]!=decisions[-1]["id"]:return None
    source=events[-1]
    npc=sim.roster.get_live_entity(source["actor"])
    flow=getattr(npc,"_edward_scene_flow",None)
    if not isinstance(flow,dict) or not isinstance(flow.get("action"),str):return None
    norm=lambda text:" ".join(text.split())
    if norm(source["text"]) not in (norm(flow["action"]),norm(source["actor"]+" "+flow["action"])):return None
    name=flow.get("next_actor")
    if not isinstance(name,str) or name in {e["actor"] for e in events}:return None
    w=sim.ledger
    if name==w.player_name or deceased(w,w.player_name):return None
    rec=w.get_npc(name)
    if rec is None or rec.location_id!=w.player_location_id or rec.tier.value!="hot":return None
    if sim.roster.get_live_entity(name) is None or deceased(w,name):return None
    if not sim.observation_queue.get_all().get(name):return None
    return name


def pending_interpreter(sim,projection):
    """Select an established available interpreter only for a new utterance."""
    inbox=getattr(sim,"_edward_reviewed_observations",None)
    if inbox is None:return None
    decisions=projection["packet"]["decisions"]
    translated={d["translated_from"] for d in decisions if d["channel"]=="translation"}
    utterance=next((d for d in reversed(decisions) if d["channel"]=="untranslated" and d["id"] not in translated),None)
    if utterance is None:return None
    event=next((e for e in sim.ledger.get_narrative_log() if e["id"]==utterance["id"]),None)
    if event is None:return None
    actors=inbox.policy["review"]["packet"]["actors"]
    source=next((a for a in actors if a["native_name"]==event["actor"]),None)
    if source is None:return None
    from integrations.adventure_physical import deceased
    queued=sim.observation_queue.get_all()
    available=[]
    for a in actors:
        name=a["native_name"]
        if (source["actor"] in a["translation_sources"] and a["access"]=="same_room"
            and a["comprehension"]=="direct" and name!=event["actor"]
            and sim.roster.get_live_entity(name) is not None and not deceased(sim.ledger,name)
            and queued.get(name)):
            available.append(name)
    return available[0] if len(available)==1 else None


def advance_session(data,target,args,binding,profiles,*,bridge,previous,action,talemate_python=None):
    """Advance exactly one local step using the existing native session.

    Output is a private candidate on the same origin. The previous checkpoint
    is immutable. No SQL or Notion writes, no automatic canon promotion.
    """
    from local_web import canon_memory
    from integrations.adventure_migration_session import restore_local,close_rehearsal,advance_local_player
    from integrations.adventure_turn_review import advance_world_step
    from integrations.adventure_migration_perception import project_with_astra
    from providers.astra.client import AstraClient
    if profiles is None:raise ValueError("Prepare actual Notion profiles first")
    memory=canon_memory.load(data/"notion-memory")
    review=json.loads((data/"encounter_review.json").read_text(encoding="utf-8-sig"))
    old=json.loads(previous.read_text(encoding="utf-8-sig"))
    plan=args[-1]
    if (old.get("status") not in ("native_restored_initial_session","native_restored_local_candidate")
        or old["plan"]!=plan or old["encounter_binding"]!=binding or old["routes"]!=args[3]):
        raise ValueError("Session differs from restored source; do not rebuild mid-story")
    if action is not None:
        action=action.strip()
        if not action or len(action)>16000:raise ValueError("Explicit nonempty human action required")
    base=old["checkpoint"]
    pending=target.with_name(target.name+".pending")
    if talemate_python is not None and pending.is_file():
        saved=json.loads(pending.read_text(encoding="utf-8-sig"))
        if (saved.get("previous_checkpoint")!=base["hash"] or saved.get("plan")!=plan
            or saved.get("step",{}).get("action")!=action):
            raise ValueError("Existing pending archive belongs to another step")
        return finish_local_archive(data,target,previous,saved,talemate_python)
    request="resume-step-"+digest([base["hash"],action])[:48]
    director={"bridge":str(Path(bridge).resolve()),"request":request,"allow_shared_director":True}
    consumed=[]
    def read_action(_):
        if action is None or consumed:raise RuntimeError("Unexpected human input request")
        consumed.append(action)
        return action
    print("[phase] restore native session",flush=True)
    session=restore_local(base,*args,old["resume"],input_reader=read_action,model=None,scope="synthetic",
        encounter={"source":review["source"],"binding":binding},notion_profiles=profiles,
        astra_director=director,notion_memory=memory)
    try:
        # The same Notion source cache is authoritative for the resumed
        # scene. Optional live archive retrieval uses the configured token,
        # not a user-authored context document or another model.
        print("[phase] Notion historical recall",flush=True)
        recalled=recall_local_history(data,memory,plan,action)
        print("[phase] Notion recall complete: "+recalled["status"],flush=True)
        session[0]._edward_director_history=recalled["excerpts"]
        session[0]._edward_director_rules=director_source_rules(memory,action)
        print("[phase] native action resolution",flush=True)
        if action is None:
            step=advance_world_step(session[0],local_initiative=True,story_initiative=True,scope="synthetic")
        else:
            step=advance_local_player(session,action,scope="synthetic")
            if consumed!=[action]:raise ValueError("Human action was not consumed once")
        if action is not None:
            from integrations.adventure_local_cast import install_cast
            from integrations.adventure_turn_review import _native_ledger
            log=_native_ledger(base["packet"])["narrative_log"]
            model=getattr(session[0],"_edward_director_model",None)
            newcomer=install_cast(session[0],getattr(model,"generated_cast",None),log[-1]["id"] if log else 0,binding["packet"])
            if newcomer:step["generated_npc"]=newcomer
            from integrations.adventure_local_threads import apply_director_thread
            if apply_director_thread(session[0],getattr(model,"thread_proposal",None),log[-1]["id"] if log else 0):
                step["private_thread_updated"]=True
        client=AstraClient(bridge,allow_shared_director=True)
        print("[phase] project observations",flush=True)
        checkpoint,projection=project_with_astra(session,base,args[0],args[1],plan,
            review["source"],binding,client=client,request=request,scope="synthetic",inline_action=action)
        # A player sentence must not require another browser message just to
        # hear the addressed NPC reply. Deliver approved personal observations
        # first, then reuse the existing native local-response scheduler.
        if action is not None:
            from scripts.native_turn import complete_local_response
            print("[phase] native NPC reply",flush=True)
            if complete_local_response(session[0]):
                # Preserve the first public projection; only review new NPC
                # events and newly queued observations.
                checkpoint,projection=project_with_astra(session,base,args[0],args[1],plan,
                    review["source"],binding,client=client,request=request+"-reply",scope="synthetic",prior_view=projection)
                step["minute"]=checkpoint["packet"]["minute"]
                step["npc_response_completed"]=True
        interpreter=pending_interpreter(session[0],projection)
        # One optional conversational handoff, only if the previous NPC
        # requested it and no outstanding translation already needs a turn.
        # This is not a mandatory extra generation for every reply.
        if interpreter is None:
            followup=scene_followup_actor(session[0],projection)
            if followup is not None:
                print("[phase] natural NPC interaction",flush=True)
                advance_world_step(session[0],actor=followup,story_initiative=True,scope="synthetic")
                checkpoint,projection=project_with_astra(session,base,args[0],args[1],plan,
                    review["source"],binding,client=client,request=request+"-interaction",scope="synthetic",prior_view=projection)
                step["minute"]=checkpoint["packet"]["minute"]
                step["npc_interaction_completed"]=True
                interpreter=pending_interpreter(session[0],projection)
        if interpreter is not None:
            print("[phase] complete established interpreter reply",flush=True)
            advance_world_step(session[0],actor=interpreter,foreground_response=True,translation_reply=True,scope="synthetic")
            checkpoint,projection=project_with_astra(session,base,args[0],args[1],plan,
                review["source"],binding,client=client,request=request+"-translation",scope="synthetic",prior_view=projection)
            step["minute"]=checkpoint["packet"]["minute"]
            step["interpreter_response_completed"]=True
        saved={"status":"native_restored_local_candidate","plan":plan,"routes":args[3],
            "encounter_binding":binding,"resume":old["resume"],"checkpoint":checkpoint,
            "previous_checkpoint":base["hash"],"step":step,"projection":projection,
            "notion_recall":{"status":recalled["status"],"excerpt_count":len(recalled["excerpts"])},
            "canonical_activation_allowed":False}
        if talemate_python is not None:
            from core.native_session_store import _atomic_json
            _atomic_json(pending,saved,immutable=True)
            return finish_local_archive(data,target,previous,saved,talemate_python)
        write_new(target,saved)
        print(json.dumps({"status":saved["status"],"minute":checkpoint["packet"]["minute"],
            "human_steps":step["human_steps"],"visible":projection["packet"]["visible"],
            "notion_recall":saved["notion_recall"],
            "model":"astra_shared_director","canonical_activation_allowed":False},ensure_ascii=False))
    finally:close_rehearsal(session)



def director_source_rules(memory,action):
    """Select actual Notion methodology/world source passages without a model.

    Keep rules distinct from past events and private personal memories.
    Existing cached source pages were read directly from Notion; no hand
    written character/scenario files are required.
    """
    from core.retrieval import split_sources,retrieve
    p=memory["packet"]
    groups=(("methodology",p["methodology"]),("world",p["related_world"]))
    result=[]
    cue=(action or "Самостоятельные действия персонажей")[:1000]
    for kind,pages in groups:
        sources=[{"id":page["id"],"rank":i+1,"hash":page["source_hash"],
            "body":json.dumps(page,ensure_ascii=False,sort_keys=True,indent=2)} for i,page in enumerate(pages)]
        query=cue+(" правила рассказчик персонаж действие реакция диалог бой" if kind=="methodology" else "")
        rows=retrieve(split_sources(sources,max_chars=1800),query,limit=3)
        result.extend(dict(row,source_kind=kind) for row in rows)
    return result

def recall_local_history(data,memory,plan,action):
    """Reuse the existing Notion recall, without sending secrets to NPCs."""
    import os
    import time
    from core.archive import ArchiveError,ArchivePending
    from local_web import canon_memory
    from integrations.notion_canon_reader import NotionCanonReader
    from integrations.notion_stage import NotionHTTP
    boundary=plan["packet"]["boundary"]
    cue=action or "Самостоятельные действия участников текущей сцены"
    token=os.environ.get("EDWARD_NOTION_TOKEN","").strip()
    status="cached_sources"
    # Routine dialogue uses the imported source first. A simple greeting or
    # gesture does not need another round trip to Notion. Explicit historical
    # cues still permit bounded live recall.
    import re
    historical_cue=bool(re.search(r"\b(?:помн\w*|вспом\w*|раньше|тогда|прошл\w*|истори\w*|когда|прежде\s+чем\s+мы)\b",cue,re.I))
    if token and historical_cue:
        # Historical lookups are optional: do not make a bedside dialogue
        # wait on dozens of Notion pagination requests. The verified current
        # scene, cast, and methodology remain available regardless.
        try:
            http=NotionHTTP(token,timeout=4,deadline=time.monotonic()+12)
            reader=NotionCanonReader(http,max_pages=256,max_blocks=10000,
                max_depth=16,max_bytes=20_000_000,max_relation_pages=32)
            result=canon_memory.recall_for_scene(data/"notion-memory",reader,
                source_id=boundary["source_id"],source_scene=boundary["source_scene"],
                player_input=cue,events=[],max_new=1)
            if result["excerpts"]:
                return {"status":result["status"],"excerpts":result["excerpts"][:4]}
            status="cached_sources_after_"+result["status"]
        except (ArchiveError,ArchivePending,TimeoutError,OSError):
            # Historical lookup is optional evidence, not permission to
            # replace an already verified current scene. Report fallback.
            status="cached_after_live_lookup_error"
    pages=canon_memory.validate(memory)
    earlier={p["id"] for p in pages if p["properties"].get("Статус")=="Канон"
        and canon_memory._scene_order(p) is not None
        and canon_memory._scene_order(p)<boundary["source_scene"]}
    rows=canon_memory.excerpts(memory,cue[:2000],limit=16)["excerpts"]
    return {"status":status,"excerpts":[r for r in rows if r["id"] in earlier][:4]}


def finish_local_archive(data,target,previous,saved,talemate_python):
    """Reuse the existing isolated native archive worker; no model replay."""
    print("[phase] Talemate archive",flush=True)
    import os
    import subprocess
    from scripts.native_session import ALLOWED_ENV
    from core.native_session_store import _atomic_json
    pending=target.with_name(target.name+".pending")
    archive=target.with_name(target.name+".talemate")
    root=Path(__file__).resolve().parents[1]
    python=Path(talemate_python).resolve()
    env={k:v for k,v in os.environ.items() if k.upper() in ALLOWED_ENV and k.upper()!="OLLAMA_HOST"}
    env.update(PYTHONUTF8="1",PYTHONHASHSEED="0",PYTHONPATH=str(root))
    if not archive.is_file():
        subprocess.run([str(python),"-m","scripts.native_archive_worker",
            "--candidate",str(pending.resolve()),"--base",str(Path(previous).resolve()),
            "--local-data",str(Path(data).resolve()),"--out",str(archive.resolve())],
            cwd=python.parents[2],env=env,check=True,timeout=180)
    pair=json.loads(archive.read_text(encoding="utf-8-sig"))
    p=pair["packet"]
    if (digest(p)!=pair["hash"] or p["checkpoint"]!=saved["checkpoint"]["hash"]
        or p["projection"]!=saved["projection"]["hash"]
        or p["status"]!="private_restored_talemate_archive"):
        raise ValueError("Talemate archive belongs to another native step")
    saved=saved|{"talemate":pair}
    _atomic_json(target,saved,immutable=True)
    print(json.dumps({"status":saved["status"],"minute":saved["checkpoint"]["packet"]["minute"],
        "human_steps":saved["step"]["human_steps"],"visible":saved["projection"]["packet"]["visible"],
        "notion_recall":saved["notion_recall"],"talemate_messages":len(p["native_scene"]["history"]),
        "model":"astra_shared_director","canonical_activation_allowed":False},ensure_ascii=False))

if __name__=="__main__":
    main()
