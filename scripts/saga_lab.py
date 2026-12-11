"""Sequential qualification lab for the existing native local application.

No Chronicle DB, live canon, model downloads, paid API, or automatic approvals.
Astra is optional and requires explicit credit consent. Results are private,
resumable, bound to the exact installed artifacts and diagnostic code.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time
from core.turns import digest
from local_web.server import process_lock
from scripts.saga_qualification import (
    ROOT,cases,material,plan_for,assess,run_suite,local_critic,private_file,save,
)
from scripts.saga_world_qualification import CASES as WORLD_CASES,run as run_world

CODE_PATHS=(
    "scripts/saga_lab.py","scripts/saga_qualification.py","scripts/saga_world_qualification.py",
    "scripts/native_turn.py","scripts/native_session_rehearsal.py","scripts/native_session.py",
    "integrations/adventure_checkpoint.py","integrations/adventure_talemate_checkpoint.py",
    "integrations/adventure_narrative_context.py","integrations/adventure_talemate_scene.py",
    "core/turns.py","core/direction.py","core/continuity.py","providers/astra/client.py",
    "integrations/adventure_scene_quality.py","integrations/adventure_emotions.py",
    "integrations/adventure_turn_review.py","integrations/concordia_local.py",
    "local_web/world_review.py","local_web/source_direction.py","local_web/astra_narrator.py",
    "fixtures/adventure/frontier_station.json","fixtures/qualification/saga_cases.json",
)


def code_identity():
    return {path:hashlib.sha256((ROOT/path).read_bytes()).hexdigest() for path in CODE_PATHS}


def read(path):
    if path.stat().st_size>64*1024*1024:raise ValueError("Lab artifact exceeds limit")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def manifest(directory,spec):
    path=directory/"lab-manifest.json"
    if path.exists():
        if read(path)!=spec:raise ValueError("Lab configuration, code or installed artifacts changed; use a new run directory")
    else:save(path,spec)


def sealed_result(path,identity):
    row=read(path)
    if (set(row)!={"identity","result","hash"} or row["identity"]!=identity
        or digest({"identity":row["identity"],"result":row["result"]})!=row["hash"]):
        raise ValueError("Saved lab result does not match exact stage")
    return row["result"]


def record(path,identity,result):
    packet={"identity":identity,"result":result}
    save(path,packet|{"hash":digest(packet)})
    return result


def error_result(status,seconds=0):
    return {"status":status,"seconds":round(seconds,3),"qualified":False,"canonical":False}


def once(directory,name,identity,call):
    """Persist before a non-idempotent model call, never silently replay."""
    out=directory/(name+".json");marker=directory/(name+".started")
    if out.exists():return sealed_result(out,identity)
    if marker.exists():
        if read(marker)!=identity:raise ValueError("Interrupted stage belongs to another configuration")
        return record(out,identity,error_result("interrupted"))
    save(marker,identity)
    start=time.monotonic()
    try:result=call()
    except Exception as exc:
        # Keep the error class; raw provider errors can contain private text.
        result=error_result("error_"+type(exc).__name__,time.monotonic()-start)
    return record(out,identity,result)


def source_plan(case,model):
    from local_web.source_direction import propose
    ctx,_=material(case);start=time.monotonic()
    plan=propose(ctx,model=model)
    return {"status":"valid_plan","plan":plan,"seconds":round(time.monotonic()-start,3),
            "canonical":False,"qualified":False}


def astra_step(directory,case,plan,bridge,identity):
    """Reuse the original immutable bridge ID, including across interrupted polls."""
    from hashlib import sha256
    from local_web.astra_narrator import _plan,draft_from_context
    from local_web.astra import AstraSandbox
    from providers.astra.client import ProviderPending
    name="astra-"+case["id"];out=directory/(name+".json");marker=directory/(name+".started")
    ctx,brief=material(case)
    _,_,_,prompt=_plan(ctx,source_plan=plan,style_version=2)
    ident="web-narr-"+sha256((ctx["hash"]+"\n"+prompt).encode("utf-8")).hexdigest()
    identity=identity|{"request_id":ident,"source_plan_hash":digest(plan)}
    if out.exists():return sealed_result(out,identity)
    client=AstraSandbox(bridge).client
    if marker.exists():
        start=read(marker)
        if start["identity"]!=identity:raise ValueError("Astra request identity changed")
    else:
        start={"identity":identity,"started_at":time.time(),"initial_bridge_state":client.status(ident)}
        save(marker,start)
    try:
        draft=draft_from_context(ctx,bridge=bridge,source_plan=plan,style_version=2)
        plan_for(case,ctx,brief,draft)
    except ProviderPending:
        return {"status":"pending","canonical":False,"qualified":False}
    except Exception as exc:
        return record(out,identity,error_result("error_"+type(exc).__name__,time.time()-start["started_at"]))
    result={"status":"generated","draft":draft,"draft_hash":digest(draft),
        "elapsed_since_first_poll":round(max(0,time.time()-start["started_at"]),3),
        "initial_bridge_state":start["initial_bridge_state"],
        "independent_new_request":start["initial_bridge_state"]=="new",
        "canonical":False,"qualified":False}
    return record(out,identity,result)


def run(directory,*,spec,critic,planner,world_reviewer,bridge=None,world_call=run_world,astra_call=astra_step):
    directory=private_file(directory)
    with process_lock(directory/"lab.lock"):
        manifest(directory,spec)
        critic_summary=run_suite(directory/"critic",model=critic,profile=spec["profiles"]["critic"])
        lab_hash=digest(spec)
        planner_results={};world_results={};astra_results={};generated_reviews={}
        def identity(stage,case):
            return {"lab_hash":lab_hash,"stage":stage,"case_hash":digest(case)}
        for ident,case in cases().items():
            planner_results[ident]=once(directory,"planner-"+ident,identity("planner",case),
                lambda:source_plan(case,planner))
            print("planner",ident,planner_results[ident]["status"],flush=True)
        for ident,case in WORLD_CASES.items():
            def calculate():
                p=spec["profiles"]["world"]
                return world_call(ident,model_name=p["model"],embedding_model=p["embedding_model"],reviewer=world_reviewer)
            world_results[ident]=once(directory,"world-"+ident,identity("world",case),calculate)
            print("world",ident,world_results[ident]["status"],flush=True)
        # One shared Astra conversation: at most one outstanding lab request.
        # A pending response is polled on the next explicit launch; no
        # autonomous submission of later requests or extra retries.
        if bridge is not None:
            waiting=False
            for ident,case in cases().items():
                p=planner_results[ident]
                if p["status"]!="valid_plan":
                    astra_results[ident]={"status":"blocked_by_plan"}
                    continue
                if waiting:
                    astra_results[ident]={"status":"not_submitted"}
                    continue
                a=astra_call(directory,case,p["plan"],bridge,identity("astra",case))
                astra_results[ident]=a
                if a["status"]=="pending":waiting=True
                if a["status"]=="generated":
                    generated_reviews[ident]=once(directory,"generated-review-"+ident,
                        identity("generated-review",case)|{"draft_hash":digest(a["draft"])},
                        lambda:assess(case,a["draft"],model=critic))
                print("astra",ident,a["status"],flush=True)
        summary={"scope":"synthetic","lab_hash":lab_hash,"profiles":spec["profiles"],
            "critic":critic_summary,
            "planner":{k:{"status":v["status"],"seconds":v.get("seconds")} for k,v in planner_results.items()},
            "world":{k:{"status":v["status"],"timing":v.get("timing")} for k,v in world_results.items()},
            "astra":{k:{"status":v["status"],"elapsed_since_first_poll":v.get("elapsed_since_first_poll"),
                        "independent_new_request":v.get("independent_new_request")} for k,v in astra_results.items()},
            "generated_reviews":{k:{"status":v.get("status",v.get("report",{}).get("packet",{}).get("status")),
                                    "failed":v.get("report",{}).get("packet",{}).get("failed"),
                                    "seconds":v.get("seconds")} for k,v in generated_reviews.items()},
            "astra_enabled":bridge is not None,
            "pending":any(v["status"]=="pending" for v in astra_results.values()),
            "qualified":False,"canonical":False,"requires_human_review":True}
        # Immutable summary snapshots: resuming with new results produces a
        # different file, unchanged runs do not overwrite or duplicate one.
        name="summary-"+digest(summary)[:16]+".json"
        path=directory/name
        if not path.exists():save(path,summary)
        elif read(path)!=summary:raise ValueError("Changed lab summary")
        return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir",type=Path,required=True)
    parser.add_argument("--world-model",required=True);parser.add_argument("--embedding-model",required=True)
    parser.add_argument("--critic-model",required=True);parser.add_argument("--planner-model",required=True)
    parser.add_argument("--world-reviewer-model",required=True)
    parser.add_argument("--astra-bridge",type=Path);parser.add_argument("--allow-credit-use",action="store_true")
    parser.add_argument("--preflight",action="store_true",help="Only inspect installed local artifacts, no inference or writes")
    args=parser.parse_args()
    directory=private_file(args.out_dir)
    bridge=private_file(args.astra_bridge) if args.astra_bridge else None
    if bridge and (directory.is_relative_to(bridge) or bridge.is_relative_to(directory)):
        parser.error("Use separate lab and Astra bridge directories")
    if bridge and not args.allow_credit_use and not args.preflight:parser.error("Explicit Astra credit consent required")
    if args.allow_credit_use and bridge is None:parser.error("Credit consent requires a bridge")
    from integrations.concordia_local import installed_profile
    profiles={"world":installed_profile(args.world_model,args.embedding_model),
        **{role:installed_profile(model,model) for role,model in (
            ("critic",args.critic_model),("planner",args.planner_model),("world_reviewer",args.world_reviewer_model))}}
    spec={"scope":"synthetic","schema":1,"code":code_identity(),"profiles":profiles,
        "cases_hash":digest(cases()),"world_cases_hash":digest(WORLD_CASES),"bridge":str(bridge) if bridge else None}
    if args.preflight:
        print(json.dumps({"profiles":profiles,"world_reviewer_distinct_artifact":
            profiles["world"]["model_digest"]!=profiles["world_reviewer"]["model_digest"],
            "critic_planner_distinct_artifact":profiles["critic"]["model_digest"]!=profiles["planner"]["model_digest"],
            "astra_configured":bridge is not None,"inference_started":False,
            "qualified":False,"canonical":False},ensure_ascii=False,indent=2));return
    critic,cp=local_critic(args.critic_model)
    planner,pp=local_critic(args.planner_model,system_message="Plan exact visible source emphasis. Return JSON only.")
    world_reviewer,wp=local_critic(args.world_reviewer_model,system_message="Review exact private world evidence. Return JSON only.")
    if (cp,pp,wp)!=(profiles["critic"],profiles["planner"],profiles["world_reviewer"]):
        raise ValueError("Installed artifacts changed during initialization")
    def pinned_world(case_id,**kw):
        if installed_profile(args.world_model,args.embedding_model)!=profiles["world"]:raise ValueError("World model artifact changed")
        result=run_world(case_id,**kw)
        if installed_profile(args.world_model,args.embedding_model)!=profiles["world"]:raise ValueError("World model artifact changed")
        return result
    summary=run(directory,spec=spec,critic=critic,planner=planner,world_reviewer=world_reviewer,
                bridge=bridge,world_call=pinned_world)
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
