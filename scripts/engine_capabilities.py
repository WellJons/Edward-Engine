"""Pinned engine discovery, Astra capability routing and detached technical drafts."""
import argparse
import json
from pathlib import Path
from integrations.engine_capabilities import (catalog,discover,inspect_source,verify_catalog,request,ask_astra,qualify,qualify_selection,research_astra,stage_selected_world_step,stage_selected_macro_report,stage_selected_agenda,NEEDS)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("catalog")
    sub.add_parser("verify")
    d=sub.add_parser("discover")
    d.add_argument("engine",choices=("concordia","talemate"))
    d.add_argument("--prefix",default="")
    d.add_argument("--offset",type=int,default=0)
    d.add_argument("--limit",type=int,default=50)
    i=sub.add_parser("inspect")
    i.add_argument("engine",choices=("concordia","talemate"))
    i.add_argument("path")
    r=sub.add_parser("request")
    r.add_argument("need",choices=NEEDS)
    q=sub.add_parser("qualify")
    q.add_argument("capability")
    q.add_argument("--python")
    q.add_argument("--timeout",type=int,default=300)
    a=sub.add_parser("astra-select")
    a.add_argument("need",choices=NEEDS)
    a.add_argument("--bridge",required=True)
    a.add_argument("--timeout",type=int,default=45)
    a.add_argument("--qualify",action="store_true",help="Run the selected fixed upstream test suite, if registered")
    r=sub.add_parser("astra-research",help="Discover a capability absent from the curated catalog")
    r.add_argument("engine",choices=("concordia","talemate"))
    r.add_argument("--prefix",required=True)
    r.add_argument("--topic",required=True,help="Public technical topic only, never private story context")
    r.add_argument("--offset",type=int,default=0)
    r.add_argument("--bridge",required=True)
    r.add_argument("--timeout",type=int,default=45)
    m=sub.add_parser("astra-draft",help="Draft selected adapter and regression test from pinned discovery")
    m.add_argument("--discovery",required=True,type=Path);m.add_argument("--adapter",required=True)
    m.add_argument("--topic",required=True);m.add_argument("--bridge",required=True,type=Path)
    m.add_argument("--out",required=True,type=Path);m.add_argument("--timeout",type=int,default=45)
    m.add_argument("--allow-credit-use",action="store_true",required=True)
    t=sub.add_parser("stage-draft",help="Stage untrusted Python source in a new detached worktree without running it")
    t.add_argument("--file",required=True,type=Path);t.add_argument("--workspace",required=True,type=Path)
    t=sub.add_parser("qualify-draft",help="Run fixed unit tests in an explicitly installed offline Docker sandbox")
    t.add_argument("--file",required=True,type=Path);t.add_argument("--image",required=True)
    t.add_argument("--out",required=True,type=Path);t.add_argument("--timeout",type=int,default=300)
    t=sub.add_parser("seal-draft",help="Prepare exact inert candidate Git commit after offline unit test; no branch update")
    t.add_argument("--file",required=True,type=Path);t.add_argument("--unit-report",required=True,type=Path);t.add_argument("--out",required=True,type=Path)
    t=sub.add_parser("retain-draft",help="Retain exact inert candidate in a local Git ref; no branch or runtime change")
    for flag in ("file","unit-report","candidate","out"):t.add_argument("--"+flag,required=True,type=Path)
    stage=sub.add_parser("stage-initiative",help="Run one existing adapter on a private fixture fork")
    for field in ("selection","base","world-hash","out"):
        stage.add_argument("--"+field,required=True)
    stage.add_argument("--continue-world",action="store_true",required=True)
    macro=sub.add_parser("stage-macro-report",help="Stage one approved historical macro report on a fixture fork")
    for field in ("selection","base","world-hash","sender","recipient","out"):
        macro.add_argument("--"+field,required=True)
    macro.add_argument("--minutes",type=int,required=True)
    macro.add_argument("--polity")
    macro.add_argument("--authorized-sender")
    macro.add_argument("--continue-world",action="store_true",required=True)
    agenda=sub.add_parser("stage-agenda",help="Private bounded next world opportunity on fixture fork")
    for field in ("selection","base","world-hash","reviewer","out"):
        agenda.add_argument("--"+field,required=True)
    agenda.add_argument("--boundary",required=True,choices=("continue_world","player_decision","successor_choice"))
    args=parser.parse_args()
    if args.command=="catalog": result=catalog()
    elif args.command=="verify": result=verify_catalog()
    elif args.command=="discover": result=discover(args.engine,prefix=args.prefix,offset=args.offset,limit=args.limit)
    elif args.command=="inspect": result=inspect_source(args.engine,args.path)
    elif args.command=="request": result=request(args.need,scope="synthetic")
    elif args.command=="qualify":
        result=qualify(args.capability,scope="synthetic",python=args.python,timeout=args.timeout)
    elif args.command in ("astra-draft","stage-draft","qualify-draft","seal-draft","retain-draft"):
        from integrations import engine_maintenance as maintenance
        from scripts.external_engines import ROOT
        source=args.discovery if args.command=="astra-draft" else args.file
        extra=(args.out,args.bridge) if args.command=="astra-draft" else ((args.workspace,) if args.command=="stage-draft" else (args.out,))
        if args.command in ("seal-draft","retain-draft"):extra=(*extra,args.unit_report)
        if args.command=="retain-draft":extra=(*extra,args.candidate)
        if any(path.resolve().is_relative_to(ROOT) for path in (source,*extra)):
            parser.error("Use private technical paths outside the running checkout")
        if source.stat().st_size>2*1024*1024:parser.error("Technical package exceeds size limit")
        packet=json.loads(source.read_text(encoding="utf-8-sig"))
        if args.command=="stage-draft":
            result=maintenance.stage(packet,args.workspace)
        elif args.command=="retain-draft":
            if args.out.exists() or any(p.stat().st_size>2*1024*1024 for p in (args.unit_report,args.candidate)):parser.error("Use bounded receipts and new output")
            from local_web.review_console import write_private
            result=maintenance.retain_candidate(packet,json.loads(args.unit_report.read_text(encoding="utf-8-sig")),json.loads(args.candidate.read_text(encoding="utf-8-sig")))
            write_private(args.out,result)
        elif args.command=="seal-draft":
            if args.out.exists() or args.unit_report.stat().st_size>2*1024*1024:parser.error("Use a bounded unit receipt and new candidate output")
            from local_web.review_console import write_private
            result=maintenance.seal_candidate(packet,json.loads(args.unit_report.read_text(encoding="utf-8-sig")))
            write_private(args.out,result)
        elif args.command=="qualify-draft":
            if args.out.exists():parser.error("Use a new qualification report path")
            from local_web.review_console import write_private
            report=maintenance.qualify(packet,image=args.image,timeout=args.timeout)
            write_private(args.out,report)
            result={k:report["packet"][k] for k in ("status","draft_hash","unit_process_exit_zero","integration_verified","native_qualified","live_enabled")}
        else:
            if not 0<=args.timeout<=180:parser.error("timeout must be 0..180")
            if args.out.exists():parser.error("Use a new draft output path")
            from providers.astra.client import AstraClient
            from local_web.review_console import write_private
            package=maintenance.request(AstraClient(args.bridge),packet,adapter=args.adapter,topic=args.topic,timeout=args.timeout)
            if package.get("status")=="pending":result=package
            else:
                write_private(args.out,package)
                result={"status":"technical_draft_saved","hash":package["draft"]["hash"],
                    "code_executed":False,"tests_passed":False,"live_enabled":False}
    elif args.command=="stage-agenda":
        from scripts.native_turn import read,write_new
        import contextlib,sys
        with contextlib.redirect_stdout(sys.stderr):
            private=stage_selected_agenda(request("world_agenda",scope="synthetic"),
                read(args.selection),base=read(args.base),world_hash=args.world_hash,
                boundary=args.boundary,reviewer=args.reviewer,scope="synthetic")
        write_new(args.out,private)
        result={"status":private["packet"]["status"],"hash":private["hash"],"live_enabled":False}
    elif args.command=="stage-macro-report":
        from scripts.native_turn import read,write_new
        import contextlib,sys
        with contextlib.redirect_stdout(sys.stderr):
            private=stage_selected_macro_report(request("politics",scope="synthetic"),
                read(args.selection),base=read(args.base),world_hash=args.world_hash,
                boundary="continue_world",scope="synthetic",sender=args.sender,
                recipient=args.recipient,minutes=args.minutes,polity=args.polity,
                authorized_sender=args.authorized_sender)
        write_new(args.out,private)
        result={"status":private["packet"]["status"],"hash":private["hash"],"live_enabled":False}
    elif args.command=="stage-initiative":
        from scripts.native_turn import read,write_new
        import contextlib,sys
        with contextlib.redirect_stdout(sys.stderr):
            private=stage_selected_world_step(request("npc_initiative",scope="synthetic"),
                read(args.selection),base=read(args.base),world_hash=args.world_hash,
                boundary="continue_world",scope="synthetic")
        write_new(args.out,private)
        result={"status":private["packet"]["status"],"hash":private["hash"],"live_enabled":False}
    else:
        from providers.astra.client import AstraClient
        if not 0<=args.timeout<=180: parser.error("timeout must be 0..180")
        client=AstraClient(args.bridge)
        if args.command=="astra-research":
            result=research_astra(client,args.engine,prefix=args.prefix,topic=args.topic,
                offset=args.offset,scope="synthetic",timeout=args.timeout)
        else:
            result=ask_astra(client,args.need,scope="synthetic",timeout=args.timeout)
            if args.qualify and result.get("packet",{}).get("status") in ("existing_adapter","integration_required"):
                result={"selection":result,"qualification":qualify_selection(
                    request(args.need,scope="synthetic"),result)}
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
