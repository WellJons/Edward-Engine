"""Read-only pinned engine discovery and Astra capability routing."""
import argparse
import json
from integrations.engine_capabilities import (catalog,discover,inspect_source,verify_catalog,request,ask_astra,NEEDS)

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
    a=sub.add_parser("astra-select")
    a.add_argument("need",choices=NEEDS)
    a.add_argument("--bridge",required=True)
    a.add_argument("--timeout",type=int,default=45)
    args=parser.parse_args()
    if args.command=="catalog": result=catalog()
    elif args.command=="verify": result=verify_catalog()
    elif args.command=="discover": result=discover(args.engine,prefix=args.prefix,offset=args.offset,limit=args.limit)
    elif args.command=="inspect": result=inspect_source(args.engine,args.path)
    elif args.command=="request": result=request(args.need,scope="synthetic")
    else:
        from providers.astra.client import AstraClient
        if not 0<=args.timeout<=180: parser.error("timeout must be 0..180")
        result=ask_astra(AstraClient(args.bridge),args.need,scope="synthetic",timeout=args.timeout)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
