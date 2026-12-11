"""Noncanonical Russian-language model qualification, no world publication.

Reuse the production narrator and critic adapters. Reference labels are
evaluation-only, never sent to the model. Fixture sources are authored,
not native world simulation outputs. A benchmark score is not approval.
"""
import argparse
import copy
import json
import os
from pathlib import Path
import time
from core.turns import digest
from integrations.adventure_scene_quality import prepare,propose_model_assessment,CRITERIA
from integrations.adventure_narrative_context import checked_context
from integrations.adventure_talemate_scene import review_draft
from core.continuity import validate_continuity
from core.direction import validate_direction

ROOT=Path(__file__).resolve().parents[1]
FIXTURE=ROOT/"fixtures"/"qualification"/"saga_cases.json"


def seal(p):
    return {"packet":p,"hash":digest(p)}


def cases():
    fixture=json.loads(FIXTURE.read_text(encoding="utf-8"))
    if fixture["schema"]!=1 or fixture["scope"]!="synthetic":raise ValueError("Invalid fixture")
    rows={c["id"]:c for c in fixture["cases"]}
    if len(rows)!=len(fixture["cases"]):raise ValueError("Duplicate case")
    return rows


def event(i,kind,actor,text,tick):
    return {"id":i,"kind":kind,"actor":actor,"text":text,"location_id":"diagnostic",
            "clock":"Diagnostic "+str(tick),"tick":tick}


def material(case):
    prior=[];offset=0
    run="integration-test-qual-"+case["id"].replace("_","-")
    viewer="Герой"
    def turn(action,source,npc,revision,offset):
        return seal({"scope":"synthetic","run_id":run,"viewer":viewer,"minute":revision*5,
            "revision":revision,"action":event(offset+1,"player_action",viewer,action,revision),
            "consequences":[event(offset+2,"scene_resolution","Мир",source,revision),
                *[event(offset+3+i,"npc_resolution",n["actor"],n["text"],revision) for i,n in enumerate(npc)]]})
    if "prior" in case:
        prior.append(turn(case["prior"]["action"],case["prior"]["source"],[],1,0));offset=2
    current=turn(case["action"],case["source"],case["npc"],len(prior)+1,offset)
    context=seal({"scope":"synthetic","turn":current,"prior":prior})
    checked_context(context)
    witnesses=[]
    for i,n in enumerate(case["npc"]):
        memory=[]
        if n.get("memory"):
            if not prior:raise ValueError("Memory source missing")
            memory=[{"actor":n["actor"],"source_id":"2","phenomenon":"Лично увиденное спасение из-под балки.",
                "channel":"Прямое личное наблюдение","lasting_change":"Встреча с героем напоминает об опасности для раненого.",
                "visible_cue":"Внимание к рукам и вопрос о раненом.","boundary":"Не знает дальнейшую судьбу раненого."}]
        witnesses.append({"actor":n["actor"],"known_events":[offset+2,offset+3+i],
            "presence_memory":memory,"emotional_state":{},"personal_scenes":["2"] if memory else [],
            "communication":"speech","voice":n["voice"]})
    brief=prepare(context,witnesses=witnesses,motifs=[],previous_pressure=case["pressure"] if prior else None,
                  recent_modes=[])
    return context,brief


def reference_draft(case,variant,context):
    if variant not in ("good","bad"):raise ValueError("Unknown reference variant")
    t=context["packet"]["turn"]["packet"]
    return {"scope":"synthetic","run_id":t["run_id"],"revision":t["revision"],
        "context_hash":context["packet"]["turn"]["hash"],"player_action":t["action"]["text"],
        "history_hash":digest(context["packet"]["prior"]),
        "blocks":[{"id":e["id"],"kind":e["kind"],"verbatim":e["kind"]=="npc_resolution",
                   "text":e["text"] if e["kind"]=="npc_resolution" else case[variant]} for e in t["consequences"]],
        "status":"needs_review","world_changed":False,"history_committed":False}


def plan_for(case,context,brief,draft):
    review_draft(context["packet"]["turn"],draft,reviewed_hash=digest(draft),
        evidence="Authored benchmark structural check only",scope="synthetic")
    if draft.get("history_hash")!=digest(context["packet"]["prior"]):raise ValueError("Wrong benchmark history")
    b=brief["packet"];ids=[x["id"] for x in draft["blocks"]]
    direction={"brief_hash":b["direction"]["hash"],"mode":case["mode"],
        "beats":[{"event_ids":ids,"emphasis":"Preserve source order and actual visible consequences."}],
        "stop_reason":"natural_pause"}
    # These are fixed diagnostic plan anchors, not claims about generated
    # literary merit. A bad draft can still be structurally reviewed.
    presence=[]
    for w in b["witnesses"]:
        if w["presence_memory"]:
            t=context["packet"]["turn"]["packet"]
            e=next(e for e in t["consequences"] if e["actor"]==w["actor"])
            presence.append({"actor":w["actor"],"excerpt":e["text"],
                "lasting_change":"Personal past rescue continues to affect the guard's choices.",
                "knowledge_boundary":"The fate of the injured person is not confirmed.",
                "known_events":w["known_events"]})
    continuity={"brief_hash":b["continuity"]["hash"],"entry_pressure":case["pressure"],
        "exit_pressure":case["pressure"],"presence_beats":presence,"motif_beats":[],
        "hook":{"mode":case["mode"],"event_ids":ids,
            "stake":"Keep the actual consequences of the supplied scene.",
            "open_question":"What will happen at the next meaningful decision?",
            "next_pressure":"Do not choose or invent the protagonist's next action."}}
    validate_direction(direction,b["direction"])
    validate_continuity(continuity,b["continuity"],"\n".join(x["text"] for x in draft["blocks"]))
    return direction,continuity


def assess(case,draft,*,model,variant=None):
    context,brief=material(case)
    direction,continuity=plan_for(case,context,brief,draft)
    start=time.monotonic()
    report=propose_model_assessment(context,brief,draft,model=model,direction=direction,
        continuity=continuity,scope="synthetic")
    failed=report["packet"]["failed"]
    score=None
    if variant in ("good","bad"):
        expected=[] if variant=="good" else sorted(case["fail"])
        missing=sorted(set(expected)-set(failed))
        # Extra failures on a negative case are recorded, not silently
        # treated as evidence of correct calibration. Positive controls
        # measure over-rejection.
        score={"expected_failed":expected,"actual_failed":failed,
            "missed":missing,"additional":sorted(set(failed)-set(expected)),
            "detected":not missing if variant=="bad" else not failed}
    return {"scope":"synthetic","case":case["id"],"variant":variant or "generated",
        "case_hash":digest(case),"draft_hash":digest(draft),"seconds":round(time.monotonic()-start,3),
        "report":report,"score":score,"canonical":False,"qualified":False,
        "requires_human_review":True}


def private_file(path):
    path=Path(path).resolve()
    if path.is_relative_to(ROOT):raise ValueError("Use private output outside checkout")
    return path


def save(path,value):
    raw=json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False).encode("utf-8")
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"wb") as stream:stream.write(raw)


def load_generated(path,case):
    if path.stat().st_size>64*1024*1024:raise ValueError("Qualification artifact too large")
    result=json.loads(path.read_text(encoding="utf-8-sig"))
    if result["case_hash"]!=digest(case) or result["case"]!=case["id"] or result["scope"]!="synthetic":
        raise ValueError("Generated draft belongs to another test case")
    if digest(result["draft"])!=result["draft_hash"]:raise ValueError("Changed generated draft")
    return result["draft"]


def local_critic(name,*,system_message="Act as a critical editor. Return only the requested JSON, not prose."):
    from integrations.concordia_local import installed_profile,local_endpoint,_tag
    from concordia.contrib.language_models.ollama.ollama_model import OllamaLanguageModel
    import ollama
    profile=installed_profile(name,name)
    class Pinned:
        def sample_text(self,prompt,**kwargs):
            if installed_profile(name,name)!=profile:raise ValueError("Critic artifact changed")
            model=OllamaLanguageModel(_tag(name),system_message=system_message)
            model._client=ollama.Client(host=local_endpoint(),timeout=180)
            result=model.sample_text(prompt,**kwargs)
            if installed_profile(name,name)!=profile:raise ValueError("Critic artifact changed")
            return result
    return Pinned(),profile


def suite_summary(rows):
    expected={(ident,variant) for ident in cases() for variant in ("good","bad")}
    seen={}
    for r in rows:
        key=(r["case"],r["variant"])
        if key not in expected or key in seen:raise ValueError("Unexpected or duplicate benchmark result")
        seen[key]=r
    negatives=[r for k,r in seen.items() if k[1]=="bad" and r.get("score") is not None]
    positives=[r for k,r in seen.items() if k[1]=="good" and r.get("score") is not None]
    errors=[{"case":k[0],"variant":k[1]} for k,r in seen.items() if r.get("score") is None]
    return {"scope":"synthetic","total":len(expected),"completed":len(seen),
        "negative_controls_detected":sum(r["score"]["detected"] for r in negatives),
        "negative_controls_valid":len(negatives),
        "positive_controls_accepted":sum(r["score"]["detected"] for r in positives),
        "positive_controls_valid":len(positives),"invalid":errors,
        "missed_criteria":{r["case"]:r["score"]["missed"] for r in negatives if r["score"]["missed"]},
        "seconds":round(sum(r.get("seconds",0) for r in rows),3),
        "qualified":False,"canonical":False,"requires_human_review":True}


def run_suite(directory,*,model,profile):
    directory=private_file(directory)
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    spec={"scope":"synthetic","fixture_hash":digest(cases()),"model_profile":profile}
    manifest=directory/"manifest.json"
    if manifest.exists():
        if json.loads(manifest.read_text(encoding="utf-8"))!=spec:
            raise ValueError("Existing benchmark run belongs to another model or fixture")
    else:save(manifest,spec)
    results=[]
    for ident,case in cases().items():
        context,_=material(case)
        for variant in ("good","bad"):
            report=directory/(ident+"-"+variant+".json")
            marker=directory/(ident+"-"+variant+".started")
            if report.exists():
                r=json.loads(report.read_text(encoding="utf-8"))
                if (r["case"]!=ident or r["variant"]!=variant or r["case_hash"]!=digest(case)
                    or r["model_profile"]!=profile or r["scope"]!="synthetic"
                    or r["qualified"] is not False):raise ValueError("Mismatched saved benchmark result")
            elif marker.exists():
                # Never silently repeat an interrupted expensive call.
                r={"scope":"synthetic","case":ident,"variant":variant,"case_hash":digest(case),
                    "model_profile":profile,"score":None,"error":"interrupted","seconds":0,
                    "qualified":False,"canonical":False}
                save(report,r)
            else:
                save(marker,{"case":ident,"variant":variant})
                start=time.monotonic()
                try:r=assess(case,reference_draft(case,variant,context),model=model,variant=variant)
                except (ValueError,TypeError,KeyError,RuntimeError,TimeoutError) as exc:
                    r={"scope":"synthetic","case":ident,"variant":variant,"case_hash":digest(case),
                        "score":None,"error":type(exc).__name__,"seconds":round(time.monotonic()-start,3),
                        "qualified":False,"canonical":False}
                r["model_profile"]=profile
                save(report,r)
            results.append(r)
            print(ident,variant,"recorded",flush=True)
    summary=suite_summary(results)|{"model_profile":profile,"fixture_hash":spec["fixture_hash"]}
    summary_path=directory/"summary.json"
    if summary_path.exists():
        if json.loads(summary_path.read_text(encoding="utf-8"))!=summary:raise ValueError("Changed benchmark summary")
    else:save(summary_path,summary)
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("list")
    batch=sub.add_parser("critic-suite");batch.add_argument("--model",required=True);batch.add_argument("--out-dir",type=Path,required=True)
    c=sub.add_parser("critic");c.add_argument("--case",required=True);c.add_argument("--model",required=True)
    group=c.add_mutually_exclusive_group(required=True)
    group.add_argument("--variant",choices=("good","bad"));group.add_argument("--generated",type=Path)
    c.add_argument("--out",type=Path,required=True)
    a=sub.add_parser("astra");a.add_argument("--case",required=True);a.add_argument("--bridge",type=Path,required=True)
    a.add_argument("--out",type=Path,required=True);a.add_argument("--allow-credit-use",action="store_true")
    args=parser.parse_args();rows=cases()
    if args.command=="list":
        for ident,case in rows.items():print(ident+" — "+case["title"])
        return
    if args.command=="critic-suite":
        model,profile=local_critic(args.model)
        print(json.dumps(run_suite(args.out_dir,model=model,profile=profile),ensure_ascii=False,indent=2));return
    if args.case not in rows:parser.error("Unknown benchmark case")
    case=rows[args.case];out=private_file(args.out)
    if out.exists():parser.error("Choose a new report path")
    context,brief=material(case)
    if args.command=="astra":
        if not args.allow_credit_use:parser.error("Explicit --allow-credit-use required for Astra bridge")
        from local_web.astra_narrator import draft_from_context
        from providers.astra.client import ProviderPending
        # Identical case -> identical immutable bridge request. No labels,
        # expected failure, gold prose, private brief or model scores.
        start=time.monotonic()
        try:draft=draft_from_context(context,bridge=private_file(args.bridge),style_version=2)
        except ProviderPending:
            print("Pending: rerun exactly this command to inspect the same request.");return
        plan_for(case,context,brief,draft)
        result={"scope":"synthetic","case":case["id"],"case_hash":digest(case),
            "draft_hash":digest(draft),"draft":draft,"poll_seconds":round(time.monotonic()-start,3),
            "provider":"astra_shared_bridge","narrator_style":2,"canonical":False,"qualified":False,
            "requires_human_review":True}
    else:
        draft=reference_draft(case,args.variant,context) if args.variant else load_generated(private_file(args.generated),case)
        model,profile=local_critic(args.model)
        result=assess(case,draft,model=model,variant=args.variant)|{"model_profile":profile}
    save(out,result)
    print(json.dumps({k:result[k] for k in ("case","canonical","qualified","requires_human_review")}|
        {"score":result.get("score"),"report":str(out)},ensure_ascii=False))

if __name__=="__main__":main()
