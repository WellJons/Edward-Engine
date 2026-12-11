"""Private operator handoff for strict synthetic rehearsals.

Exports one exact review packet per gate. A trusted local reviewer must
inspect it and explicitly attest acceptance. Never accept a model result
merely because it says passed. No browser endpoint, no canonical writes.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
from core.turns import digest
from local_web.store import Store,Conflict
from local_web.jobs import Jobs,sealed

ROOT=Path(__file__).resolve().parents[1]


def snapshot(store,request):
    from local_web.world_review_queue import WorldQueue
    from local_web.planner_queue import PlannerQueue
    from local_web.quality_queue import QualityQueue
    from local_web.native_planner import snapshot as planning_snapshot
    from local_web.native_quality import pending_context
    if not store.quality_required():raise Conflict("Strict synthetic quality rehearsal required")
    job=Jobs(store).current()
    if not job or job["request_id"]!=request:raise Conflict("Exact pending request required")
    previous=store.native_previous()
    base=previous["pair"] if previous else None
    if job["stage"]=="world_review":
        task=WorldQueue(store).current()
        if not task or task["request_id"]!=request or task["stage"]!="passed":
            raise Conflict("No passed world proposal to inspect")
        from local_web.world_review import evidence,validate_report
        material=evidence(job["candidate"],base)
        if validate_report(material,task["report"]["packet"]["response"])!=task["report"]:
            raise ValueError("Saved world report differs from evidence")
        p={"gate":"world","candidate":job["candidate"],"base":base,
            "report":task["report"],"profile":task["profile"],
            "coverage":material["packet"]["unprojected"],
            "omitted_sections":task["report"]["packet"]["omitted_sections"]}
    elif job["stage"]=="narrative_review":
        task=QualityQueue(store).current()
        if task and task["stage"]=="passed":
            row,context,brief=pending_context(store,request,task["inputs"])
            report=task["report"]["proposal"];r=report["packet"]
            if (row!=job or task["original_draft"]!=job["draft"]
                or task["report"]["brief"]!=brief or digest(r)!=report["hash"]
                or r["status"]!="model_pass_proposal" or r["failed"]
                or r["publication_allowed"] is not False or r["world_changed"] is not False
                or r["brief_hash"]!=brief["hash"] or r["draft_hash"]!=digest(job["draft"])):
                raise Conflict("Critic report no longer matches exact pending scene")
            p={"gate":"narrative","context":context,"brief":brief,"draft":job["draft"],
                "inputs":task["inputs"],"plan":task["plan"],"report":report,
                "profile":task["profile"],"attempt":task["attempt"]}
        elif not task or task["stage"]=="repaired" or (task["stage"]=="failed" and task["report"] is None):
            plan=PlannerQueue(store).current()
            if not plan or plan["request_id"]!=request or plan["stage"]!="ready":
                raise Conflict("No ready planning proposal to inspect")
            row,context,world,prev,evidence=planning_snapshot(store,request)
            proposal=plan["proposal"];r=proposal["packet"]
            if (row!=job or prev!=previous or digest(r)!=proposal["hash"]
                or r["evidence_hash"]!=evidence["hash"] or r["draft_hash"]!=digest(job["draft"])):
                raise Conflict("Planner result no longer matches exact pending scene")
            p={"gate":"plan","context":context,"evidence":evidence,"draft":job["draft"],
                "proposal":proposal,"profile":plan["profile"]}
        else:raise Conflict("Critic is not at an acceptance gate")
    else:raise Conflict("No model proposal ready for trusted review")
    if Jobs(store).current()!=job or store.native_previous()!=previous:
        raise Conflict("Scene changed during export")
    packet={"scope":"synthetic","request":request,"base_hash":base["sha256"] if base else None,
        "action":None if job.get("command")=="continue_world" else job["user_text"],"canonical":False,"publication_allowed":False,**p}
    if job.get("command"):packet["command"]=job["command"]
    return {"packet":packet,"hash":digest(packet)}


def verify_export(store,package):
    if (not isinstance(package,dict) or set(package)!={"packet","hash"}
        or digest(package["packet"])!=package["hash"]):
        raise ValueError("Changed review export")
    p=package["packet"]
    if snapshot(store,p["request"])!=package:raise Conflict("Review export is stale; inspect current proposal")
    return p


async def accept(store,package,*,attest,evidence_text,critic_profile=None,scene_factory=None,boundary=None):
    """Apply one explicitly reviewed gate, preserving all underlying validators."""
    if attest is not True:raise ValueError("Explicit trusted attestation required")
    if not isinstance(evidence_text,str) or not 15<=len(evidence_text.strip())<=2000:
        raise ValueError("Describe the actual review performed")
    p=verify_export(store,package);req=p["request"]
    if p["gate"]=="world":
        if critic_profile is not None or scene_factory is not None:raise ValueError("Unexpected world acceptance options")
        from local_web.world_review_queue import WorldQueue
        receipt=WorldQueue(store).accept(req,evidence_text=evidence_text,
            expected_candidate=p["candidate"]["sha256"],expected_report=p["report"]["hash"],**({"boundary":boundary} if boundary is not None else {}))
        return {"status":"world_approved","request":req,"approval_hash":receipt["sha256"],"canonical":False}
    if boundary is not None:raise ValueError("Control boundary applies only to world review")
    if p["gate"]=="plan":
        if not isinstance(critic_profile,dict) or scene_factory is not None:
            raise ValueError("Exact installed critic profile required for plan acceptance")
        from local_web.native_planner import accept as accept_plan
        attempt=accept_plan(store,req,p["proposal"],profile=critic_profile)
        return {"status":"critic_queued","request":req,"attempt":attempt,"canonical":False}
    if p["gate"]!="narrative" or scene_factory is None or critic_profile is not None:
        raise ValueError("Native Talemate runtime required for final review")
    # The operator explicitly attests these exact judgments after inspection.
    # No extra model call, and no arbitrary replacement of the reviewed plan.
    from local_web.native_quality import publish_reviewed
    report=p["report"]["packet"]
    judgment={"brief_hash":p["brief"]["hash"],"draft_hash":digest(p["draft"]),
        "judgment":p["plan"]|{"assessment":report["assessment"],
            "witness_performance":report["witness_performance"],"reviewer":evidence_text}}
    return await publish_reviewed(store,req,p["inputs"],judgment,scene_factory=scene_factory)


def write_private(path,value):
    raw=sealed(value).encode("utf-8")
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"wb") as file:file.write(raw)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,required=True)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("status")
    x=sub.add_parser("export");x.add_argument("--request",required=True);x.add_argument("--out",type=Path,required=True)
    a=sub.add_parser("accept");a.add_argument("--file",type=Path,required=True)
    a.add_argument("--attest-reviewed",action="store_true");a.add_argument("--evidence",required=True)
    a.add_argument("--critic-model")
    a.add_argument("--boundary",choices=("continue_world","player_decision"),help="Explicit next control boundary for a world-only scene")
    start=sub.add_parser("continue-start");start.add_argument("--reviewer",required=True)
    start.add_argument("--continue-world",action="store_true",required=True)
    start.add_argument("--out",required=True,type=Path)
    opt=sub.add_parser("continue-options");opt.add_argument("--session",required=True,type=Path)
    opt.add_argument("--out",required=True,type=Path)
    prop=sub.add_parser("continue-propose");prop.add_argument("--session",required=True,type=Path)
    prop.add_argument("--offer",required=True,type=Path);prop.add_argument("--choice",required=True)
    prop.add_argument("--out",required=True,type=Path)
    rev=sub.add_parser("continue-review");rev.add_argument("--session",required=True,type=Path)
    rev.add_argument("--proposal",required=True,type=Path);rev.add_argument("--world-hash",required=True)
    rev.add_argument("--entry",action="append",default=[])
    rev.add_argument("--boundary",required=True,choices=("continue_world","player_decision","successor_choice"))
    rev.add_argument("--attest-reviewed",action="store_true",required=True)
    rev.add_argument("--evidence",required=True);rev.add_argument("--out",required=True,type=Path)
    se=sub.add_parser("summary-source");se.add_argument("--first",type=int,required=True);se.add_argument("--last",type=int,required=True)
    se.add_argument("--child",action="append",default=[]);se.add_argument("--out",required=True,type=Path)
    sa=sub.add_parser("summary-accept");sa.add_argument("--file",required=True,type=Path);sa.add_argument("--text-file",required=True,type=Path)
    sa.add_argument("--reviewer",required=True);sa.add_argument("--evidence",required=True);sa.add_argument("--attest-reviewed",action="store_true",required=True)
    arc=sub.add_parser("arc-source");arc.add_argument("--out",type=Path,required=True)
    arc=sub.add_parser("arc-accept");arc.add_argument("--file",type=Path,required=True);arc.add_argument("--decision",type=Path,required=True);arc.add_argument("--attest-reviewed",action="store_true",required=True)
    sub.add_parser("arc-replay")
    ps=sub.add_parser("preparation-source");ps.add_argument("--kind",required=True,choices=("creation","psychology"))
    ps.add_argument("--source-id",action="append",type=int,required=True);ps.add_argument("--reviewer",required=True)
    ps.add_argument("--location");ps.add_argument("--role");ps.add_argument("--actor");ps.add_argument("--out",type=Path,required=True)
    pa=sub.add_parser("preparation-accept");pa.add_argument("--kind",required=True,choices=("creation","psychology"))
    pa.add_argument("--file",required=True,type=Path);pa.add_argument("--decision",required=True,type=Path)
    pa.add_argument("--attest-reviewed",action="store_true",required=True)
    n=sub.add_parser("notice-source");n.add_argument("--actor",required=True);n.add_argument("--session",type=Path);n.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    paths=[args.data]+[getattr(args,k) for k in ("out","file","session","offer","proposal","text_file","decision") if hasattr(args,k) and getattr(args,k) is not None]
    if any(v.resolve().is_relative_to(ROOT) for v in paths):parser.error("Use private paths outside checkout")
    if not (args.data/"chat.sqlite3").is_file():parser.error("Existing rehearsal database required")
    store=Store(args.data/"chat.sqlite3")
    if args.command=="preparation-source":
        from local_web.native_preparation import _head
        with store.db() as c:
            c.execute("BEGIN")
            pair=_head(c)
        if args.kind=="creation":
            if args.actor is not None or not args.location or not args.role:parser.error("Creation needs location and role")
            from integrations.adventure_talemate_creator import prepare
            brief=prepare(pair,location=args.location,role=args.role,source_ids=args.source_id,
                reviewer=args.reviewer,scope="synthetic")
        else:
            if args.location is not None or args.role is not None or not args.actor:parser.error("Psychology needs actor")
            from integrations.adventure_personal_followup import source
            brief=source(pair,actor=args.actor,source_ids=args.source_id,reviewer=args.reviewer,scope="synthetic")["packet"]["brief"]
        write_private(args.out,{"pair":pair,"brief":brief,"kind":args.kind,"canonical":False})
        print(json.dumps({"status":"private_native_source_exported","canonical":False}));return
    if args.command=="preparation-accept":
        import contextlib
        from local_web.native_preparation import prepare
        if args.file.stat().st_size>64*1024*1024 or args.decision.stat().st_size>16000:parser.error("Preparation input exceeds limit")
        value=json.loads(args.file.read_text(encoding="utf-8-sig"))
        decision=json.loads(args.decision.read_text(encoding="utf-8-sig"))
        if not isinstance(value,dict) or set(value)!={"brief","proposal"}:parser.error("Exact native brief and proposal required")
        keys={"reviewer"} if args.kind=="creation" else {"reviewer","uid","source_id"}
        if not isinstance(decision,dict) or set(decision)!=keys:parser.error("Exact preparation review decision required")
        with open(os.devnull,"w",encoding="utf-8") as quiet,contextlib.redirect_stdout(quiet):
            result=prepare(store,kind=args.kind,**value,decision=decision|{"attest":args.attest_reviewed})
        print(json.dumps({"status":"private_preparation_retained","kind":args.kind,"canonical":False}));return
    if args.command.startswith("arc-"):
        from local_web import native_arc_catalog as arcs
        if args.command=="arc-source":
            value=arcs.export(store)
            write_private(args.out,value)
            print(json.dumps({"status":"needs_semantic_review","revision":value["packet"]["revision"],"canonical":False}));return
        from talemate.tale_mate import Scene
        if args.command=="arc-replay":
            print(json.dumps({"status":"native_plan_replayed","records":arcs.replay(store,scene_factory=Scene),"canonical":False}));return
        if args.file.stat().st_size>64*1024*1024 or args.decision.stat().st_size>256000:parser.error("Arc review input exceeds limit")
        package=json.loads(args.file.read_text(encoding="utf-8-sig"))
        decision=json.loads(args.decision.read_text(encoding="utf-8-sig"))
        if not isinstance(decision,dict) or set(decision)!={"specs","outcomes","reviewer"}:parser.error("Exact arc review decision required")
        result=arcs.accept(store,package,**decision,attest=args.attest_reviewed,scene=Scene())
        print(json.dumps({"status":"arc_reviewed","revision":result["revision"],"canonical":False}));return
    if args.command=="notice-source":
        import contextlib
        from local_web import native_notice
        session=None
        if args.session is not None:
            if args.session.stat().st_size>64*1024*1024:parser.error("Private continuation input exceeds limit")
            session=json.loads(args.session.read_text(encoding="utf-8-sig"))
        if args.out.exists():parser.error("Use a new private output")
        with open(os.devnull,"w",encoding="utf-8") as quiet,contextlib.redirect_stdout(quiet):
            result=native_notice.export(store,actor=args.actor,session=session)
        write_private(args.out,result)
        print(json.dumps({"status":"delivered_reports_exported","reports":len(result["packet"]["reports"]),"canonical":False,"publication_allowed":False}));return
    if args.command.startswith("continue-"):
        from local_web import native_continuation as continuation
        import contextlib,sys
        def read(path):
            if path.stat().st_size>64*1024*1024:parser.error("Private continuation input exceeds limit")
            return json.loads(path.read_text(encoding="utf-8-sig"))
        if args.out.exists():parser.error("Use a new private output")
        # Native model fixture traces may contain private context; do not
        # print those traces in the public command summary.
        with open(os.devnull,"w",encoding="utf-8") as quiet, contextlib.redirect_stdout(quiet):
            if args.command=="continue-start":
                result=continuation.start(store,boundary="continue_world",reviewer=args.reviewer)
                status=continuation.summary(result)
            elif args.command=="continue-options":
                result=continuation.options(store,read(args.session))
                status={"status":result["packet"]["agenda"]["packet"]["status"],
                        "options":len(result["packet"]["agenda"]["packet"]["options"])}
            elif args.command=="continue-propose":
                result=continuation.propose(store,read(args.session),read(args.offer),choice=args.choice)
                status={"status":result["packet"]["status"]}
            else:
                selected={}
                for item in args.entry:
                    ident,sep,h=item.partition(":")
                    if not sep or not ident.isdecimal() or int(ident) in selected:
                        parser.error("Use unique ID:SHA256 entries")
                    selected[int(ident)]=h
                result=continuation.review(store,read(args.session),read(args.proposal),
                    attest=args.attest_reviewed,world_hash=args.world_hash,selected=selected,
                    boundary=args.boundary,evidence=args.evidence)
                status=continuation.summary(result)
        write_private(args.out,result)
        print(json.dumps(status|{"canonical":False,"publication_allowed":False},ensure_ascii=False));return
    if not store.quality_required():parser.error("Strict quality rehearsal required")
    if args.command in ("summary-source","summary-accept"):
        from local_web import reviewed_summary_catalog as catalog
        if args.command=="summary-source":
            value=catalog.export(store,args.first,args.last,children=args.child)
            write_private(args.out,value)
            print(json.dumps({"status":"needs_semantic_review","hash":value["hash"],"canonical":False}));return
        if args.file.stat().st_size>64*1024*1024 or args.text_file.stat().st_size>64000:parser.error("Summary review input exceeds limit")
        value=catalog.accept(store,json.loads(args.file.read_text(encoding="utf-8-sig")),
            text=args.text_file.read_text(encoding="utf-8-sig").strip(),reviewer=args.reviewer,
            reason=args.evidence,attest=args.attest_reviewed)
        print(json.dumps({"status":"summary_reviewed","hash":value["hash"],"canonical":False}));return
    if args.command=="status":
        print(json.dumps(store.native_status(),ensure_ascii=False,indent=2));return
    if args.command=="export":
        package=snapshot(store,args.request)
        write_private(args.out,package)
        print(json.dumps({"gate":package["packet"]["gate"],"hash":package["hash"],"canonical":False}));return
    if not args.attest_reviewed:parser.error("Inspect the full private export first; explicit --attest-reviewed required")
    if args.file.stat().st_size>64*1024*1024:parser.error("Review export exceeds limit")
    package=json.loads(args.file.read_text(encoding="utf-8-sig"))
    p=verify_export(store,package)
    profile=None;scene=None
    if p["gate"]=="plan":
        if not args.critic_model:parser.error("Specify the installed critic model")
        from integrations.concordia_local import installed_profile
        profile=installed_profile(args.critic_model,args.critic_model)
    elif args.critic_model:parser.error("Critic model applies only to planning gate")
    if p["gate"]=="narrative":
        from talemate.tale_mate import Scene
        scene=Scene
    result=asyncio.run(accept(store,package,attest=True,evidence_text=args.evidence,
        critic_profile=profile,scene_factory=scene,boundary=args.boundary))
    print(json.dumps(result,ensure_ascii=False))

if __name__=="__main__":main()
