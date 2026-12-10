"""Read-only pinned engine discovery and Astra capability routing."""
import argparse
import json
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
