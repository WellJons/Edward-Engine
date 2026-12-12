"""Local persistent worker for synthetic native rehearsal.

No automatic approval, no canonical writes, no external provider by default.
Run beside the web server; SQLite retains private artifacts and exact stages.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import threading
from core.turns import digest
from integrations.adventure_talemate_scene import action_text
from integrations.adventure_turn_review import WorldContinuationRequiresReview
from local_web.store import Store,Conflict
from local_web.jobs import Jobs,sealed
from local_web.server import process_lock

ROOT=Path(__file__).resolve().parents[1]
def policy(*,python,model=None,embedding=None,bridge=None,astra_world=False,astra_story_play=False,combat_catalog=None):
    if astra_story_play and not astra_world:raise ValueError("Story play requires Astra world")
    if (model is None)!=(embedding is None):raise ValueError("Configure both model and embedding, or neither")
    if any(v is not None and (not isinstance(v,str) or not v.strip() or len(v)>200) for v in (model,embedding)):
        raise ValueError("Invalid model configuration")
    if astra_world and (not bridge or model is not None or embedding is not None):
        raise ValueError("Astra world requires the bridge and no local model")
    config={"schema":1,"scope":"synthetic","python":str(Path(python).absolute()),
        "model":model,"embedding":embedding,"narrator":"astra" if bridge else "source_only",
        "bridge":str(Path(bridge).resolve()) if bridge else None,"narrator_style":2}
    if astra_world:config["astra_world"]=True
    if astra_story_play:config.update(astra_story_play=True,story_context_version=2,story_delivery="native")
    if combat_catalog is not None:
        if not astra_story_play:raise ValueError("Combat catalog requires synthetic story play")
        from integrations.adventure_combat_catalog import decode_catalog
        path=Path(combat_catalog).resolve()
        if path.is_relative_to(ROOT) or not path.is_file() or path.stat().st_size>512*1024:
            raise ValueError("Expected local synthetic combat catalog outside checkout")
        data=json.loads(path.read_text(encoding="utf-8-sig"))
        decode_catalog(data)
        # Freeze the actual data in the existing job policy, not a mutable path.
        config["combat_catalog"]=data
    return config

def propose_local(row,base,config,*,timeout=300,preparation=None):
    from scripts.native_session import worker_env
    from integrations.adventure_turn_review import validate_candidate
    action=None if row.get("command")=="continue_world" else row["user_text"]
    root=Path(config["python"])
    if not root.is_file():raise ValueError("Native Python interpreter not found")
    with tempfile.TemporaryDirectory(prefix="edward-web-proposal-") as directory:
        folder=Path(directory);inp=folder/"input.json";out=folder/"candidate.json"
        request={"action":action,"base":base,"model":config["model"],"embedding_model":config["embedding"]}
        if config.get("astra_world"):
            request["astra_bridge"]=config["bridge"]
            request["astra_request"]=row["request_id"]
            if config.get("story_context_version") in (1,2):request["story_context_version"]=config["story_context_version"]
            if config.get("style_profile") is not None:request["style_profile"]=config["style_profile"]
            if config.get("arc_anchors"):request["arc_anchors"]=config["arc_anchors"]
        if config.get("astra_story_play") and action is not None:
            from local_web.story_routes import resolve
            route=resolve(base,action)
            if route is not None:request["destination"]=route["id"]
            if config.get("combat_catalog") is not None:request["combat_catalog"]=config["combat_catalog"]
        if preparation is not None:request["preparation"]=preparation
        inp.write_text(sealed(request),encoding="utf-8")
        env=worker_env(os.pathsep.join(map(str,(ROOT,ROOT/"vendor"/"concordia"))))
        subprocess.run([str(root),"-m","local_web.native_worker_child","--input",str(inp),"--out",str(out)],
            cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=timeout)
        if out.stat().st_size>64*1024*1024:raise ValueError("Native output too large")
        candidate=json.loads(out.read_text(encoding="utf-8"))
    if isinstance(candidate,dict) and set(candidate)=={"proposal_blocked"} and action is None:
        raise WorldContinuationRequiresReview(candidate["proposal_blocked"])
    if isinstance(candidate,dict) and set(candidate)=={"proposal_rejected"}:
        reason=candidate["proposal_rejected"]
        if reason in ("physical_state_requires_review","map_change_requires_review","movement_not_authorized","remote_player_state_forbidden","reserved_facts_forbidden","invalid_elapsed_time","native_guard_rejected"):
            print("Native proposal rejected: "+reason,flush=True)
        raise ValueError("Native guard rejected candidate; no world committed")
    p=validate_candidate(candidate,base)
    if p["action"]!=action or p.get("preparation")!=preparation:raise ValueError("Native proposal action or preparation changed")
    return candidate

def narrative_local(row,base,config,*,source_plan=None):
    from integrations.adventure_narrative_context import export_context
    context=export_context(row["candidate"],row["approval"],base=base)
    from local_web.fast_play import EVIDENCE,exact_draft
    if config.get("astra_world") and row["approval"]["packet"]["evidence"]==EVIDENCE:
        if config.get("astra_story_play") and config.get("story_delivery")!="native":
            from local_web.astra_narrator import draft_from_context
            from providers.astra.client import ProviderError,ProviderPending
            try:
                return draft_from_context(context,bridge=config["bridge"],style_version=3)
            except ProviderPending:
                # The durable drafting timestamp survives a worker restart.
                # Do not resubmit a different request if a late result arrives.
                from datetime import datetime,timezone
                if row.get("stage")!="drafting" or not row.get("updated_at"):
                    raise
                elapsed=(datetime.now(timezone.utc)-datetime.fromisoformat(row["updated_at"])).total_seconds()
                if elapsed<240:raise
                print("Story prose timeout; publishing unchanged native source.",flush=True)
            except ProviderError:
                print("Story prose unavailable; publishing unchanged native source.",flush=True)
        return exact_draft(context)
    if config["narrator"]=="astra":
        from local_web.astra_narrator import draft_from_context
        return draft_from_context(context,bridge=config["bridge"],source_plan=source_plan,style_version=config.get("narrator_style",1))
    p=context["packet"];t=p["turn"]["packet"]
    return {"scope":"synthetic","run_id":t["run_id"],"revision":t["revision"],
        "context_hash":p["turn"]["hash"],"player_action":action_text(t),
        "history_hash":digest(p["prior"]),
        "blocks":[{"id":e["id"],"kind":e["kind"],"text":e["text"],"verbatim":e["kind"]=="npc_resolution"} for e in t["consequences"]],
        "status":"needs_review","world_changed":False,"history_committed":False}

def restored_step(store,config,*,timeout=1800):
    """Drive the same existing web queue using the migrated native session."""
    from core.native_session_store import _atomic_json
    from scripts.native_session import ALLOWED_ENV
    jobs=Jobs(store);row=jobs.current()
    if row is None:return "idle"
    req=row["request_id"];stage=row["stage"]
    if row["policy"] is not None and row["policy"]!=config:return "configuration_mismatch"
    if stage not in (None,"retry_proposal","proposing"):return stage
    revision,base=store.restored_base()
    folder=store.path.parent/"restored-work"/req
    folder.mkdir(parents=True,exist_ok=True)
    inp=folder/"base.json";out=folder/"result.json"
    pending=out.with_name(out.name+".pending")
    if stage=="proposing" and not out.is_file() and not pending.is_file():
        jobs.move(req,"proposing","failed",error_code="proposal_interrupted")
        return "failed"
    if stage is None and not jobs.begin(req,config):return "changed"
    if stage=="retry_proposal" and not jobs.consume_retry(req):return "changed"
    try:
        _atomic_json(inp,base,immutable=True)
        if not out.is_file():
            python=Path(config["python"])
            env={k:v for k,v in os.environ.items() if k.upper() in ALLOWED_ENV}
            env.update(PYTHONUTF8="1",PYTHONHASHSEED="0",PYTHONPATH=os.pathsep.join(map(str,(ROOT,python.parents[2]/"vendor"/"concordia"))))
            token=os.environ.get("EDWARD_NOTION_TOKEN")
            if token:env["EDWARD_NOTION_TOKEN"]=token
            cmd=[str(python),"-m","scripts.assemble_chronicles_preview","--data",config["restored_data"],
                "--out",str(out),"--resume-session",str(inp),"--astra-bridge",config["bridge"],
                "--allow-shared-director","--talemate-python",config["talemate_python"]]
            if row.get("command")=="continue_world":cmd.append("--world-step")
            else:cmd.extend(["--action="+row["user_text"]])
            # Keep raw engine output in the private work directory, not HTTP.
            with (folder/"worker.log").open("ab") as log:
                subprocess.run(cmd,cwd=ROOT,env=env,stdout=log,stderr=log,check=True,timeout=timeout)
        saved=json.loads(out.read_text(encoding="utf-8-sig"))
        store.restored_publish(req,saved)
        return "idle"
    except Conflict:return "changed"
    except Exception:
        # Preserve the actual error, including failures outside the child
        # process. Do not log the subprocess arguments or secret environment.
        import traceback
        with (folder/"worker.log").open("a",encoding="utf-8") as log:
            traceback.print_exc(file=log)
        jobs.move(req,"proposing","failed",error_code="proposal_failed")
        return "failed"


def step(store,config,*,timeout=300):
    """Advance at most one expensive stage, with durable before/after state."""
    from providers.astra.client import ProviderPending
    if config.get("restored_data"):return restored_step(store,config,timeout=timeout)
    jobs=Jobs(store);row=jobs.current()
    if row is None:return "idle"
    req=row["request_id"];stage=row["stage"]
    if row["policy"] is not None and "style_profile" in row["policy"]:
        # Freeze the existing request's feedback even if later votes change.
        from providers.astra.style_feedback import validated_profile
        config=config|{"style_profile":validated_profile(row["policy"]["style_profile"])}
    elif row["policy"] is None and config.get("astra_story_play"):
        profile=store.story_style_profile()
        if profile is not None:config=config|{"style_profile":profile}
    if row["policy"] is not None and "arc_anchors" in row["policy"]:
        from providers.astra.native_storycraft import checked_anchor_refs
        config=config|{"arc_anchors":checked_anchor_refs(row["policy"]["arc_anchors"])}
    elif row["policy"] is None and config.get("astra_story_play"):
        refs=store.story_arc_anchors()
        if refs:
            from providers.astra.native_storycraft import checked_anchor_refs
            config=config|{"arc_anchors":checked_anchor_refs(refs)}
    if row["policy"] is not None and row["policy"]!=config:
        # Resume older pending jobs with their original prompt version.
        # All other model/bridge/interpreter settings must still match.
        legacy_delivery={k:v for k,v in config.items() if k!="story_delivery"}
        legacy={k:v for k,v in legacy_delivery.items() if k!="story_context_version"}
        older={k:v for k,v in legacy.items() if k!="narrator_style"}
        prior_story=legacy_delivery|{"story_context_version":1} if config.get("story_context_version")==2 else None
        if row["policy"]==legacy_delivery or row["policy"]==legacy or row["policy"]==prior_story or (row["policy"]==older and config.get("narrator_style")==2):
            config=row["policy"]
        else:return "configuration_mismatch"
    try:
        if stage is None or stage=="retry_proposal":
            if stage is None:
                if not jobs.begin(req,config):return "changed"
            elif not jobs.consume_retry(req):return "changed"
            try:
                from local_web.native_preparation import for_request
                base=store.native_base();preparation=for_request(store,req,base)
                candidate=propose_local(row,base,config,timeout=timeout,**({"preparation":preparation} if preparation is not None else {}))
            except WorldContinuationRequiresReview as exc:
                jobs.move(req,"proposing","failed",error_code=exc.code)
                return "failed"
            except Exception:
                jobs.move(req,"proposing","failed",error_code="proposal_failed")
                return "failed"
            return jobs.move(req,"proposing","world_review",artifact=candidate)
        if stage=="proposing":
            # A prior process disappeared after marking the expensive step.
            # Do not silently run it again; operator may explicitly retry.
            jobs.move(req,"proposing","failed",error_code="proposal_interrupted")
            return "failed"
        if stage in ("approved","drafting"):
            from local_web.source_direction import enabled,saved
            base=store.native_base();source_plan=None
            if enabled(store):
                if config["narrator"]!="astra":return "configuration_mismatch"
                from integrations.adventure_narrative_context import export_context
                context=export_context(row["candidate"],row["approval"],base=base)
                try:source_plan=saved(store,req,context)
                except Conflict:return stage
            if stage=="approved":jobs.move(req,"approved","drafting")
            try:
                draft=narrative_local(row,base,config,source_plan=source_plan) if source_plan is not None else narrative_local(row,base,config)
            except ProviderPending:return "drafting"
            except Exception:
                jobs.move(req,"drafting","failed",error_code="draft_failed")
                return "failed"
            jobs.move(req,"drafting","narrative_review",artifact=draft)
            return "narrative_review"
        return stage
    except Conflict:
        # A browser cancelled the request or the trusted operator advanced it.
        # The disposable result must never attach to a new human action.
        return "changed"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,default=Path.home()/".edward-local")
    p.add_argument("--concordia-python",type=Path,required=True)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixture",action="store_true");mode.add_argument("--model");mode.add_argument("--astra-world",action="store_true")
    p.add_argument("--embedding-model");p.add_argument("--astra-bridge",type=Path)
    p.add_argument("--astra-story-play",action="store_true")
    p.add_argument("--combat-catalog",type=Path,help="Local synthetic authored encounter catalog")
    p.add_argument("--restored-data",type=Path)
    p.add_argument("--restored-talemate-python",type=Path)
    p.add_argument("--timeout",type=int,default=300);p.add_argument("--once",action="store_true")
    a=p.parse_args()
    if a.data.resolve().is_relative_to(ROOT):p.error("Keep private data outside checkout")
    if a.astra_bridge and a.astra_bridge.resolve().is_relative_to(ROOT):p.error("Keep bridge outside checkout")
    if not a.concordia_python.is_file():p.error("Native Python interpreter not found")
    if not 1<=a.timeout<=1800:p.error("Invalid timeout")
    try:config=policy(python=a.concordia_python,model=a.model,embedding=a.embedding_model,bridge=a.astra_bridge,astra_world=a.astra_world,astra_story_play=a.astra_story_play,combat_catalog=a.combat_catalog)
    except (ValueError,OSError) as exc:p.error(str(exc))
    if a.restored_data is not None:
        if (not a.astra_world or not a.astra_bridge or a.restored_talemate_python is None
            or not a.restored_talemate_python.is_file() or a.restored_data.resolve().is_relative_to(ROOT)
            or not a.restored_data.is_dir() or a.astra_story_play or a.combat_catalog):
            p.error("Restored mode requires Astra-only, existing sources and Talemate environment")
        config.update(restored_data=str(a.restored_data.resolve()),talemate_python=str(a.restored_talemate_python.resolve()))
    elif a.restored_talemate_python is not None:p.error("Restored Talemate requires restored data")
    if a.astra_bridge:print("Astra narrator: shared context, possible credit use. Disable tools in separate test chat.",flush=True)
    with process_lock(a.data/"native-worker.lock"):
        store=Store(a.data/"chat.sqlite3")
        status=store.native_status()
        if status["mode"]!="native_rehearsal":p.error("Enable native rehearsal first")
        if status.get("restored_local",False)!=bool(a.restored_data):p.error("Worker mode must match the saved timeline")
        jobs=Jobs(store);stop=threading.Event();health=["starting"]
        def pulse():
            while not stop.is_set():
                try:jobs.heartbeat(health[0])
                except Exception:pass
                stop.wait(2)
        heartbeat=threading.Thread(target=pulse,daemon=True);heartbeat.start()
        last=None
        try:
            while True:
                health[0]="working"
                status=step(store,config,timeout=a.timeout)
                health[0]=status if status!="proposing" else "working"
                jobs.heartbeat(health[0])
                if status!=last:print(status,flush=True);last=status
                if a.once:return
                time.sleep(1)
        except KeyboardInterrupt:pass
        finally:
            stop.set();heartbeat.join(5);jobs.heartbeat("offline")

if __name__=="__main__":main()
