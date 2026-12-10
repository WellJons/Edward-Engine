"""Private geography and reviewed route projection from a local source capture."""
import argparse
import json
from pathlib import Path
from core.turns import digest
from integrations.canon_migration_geography import prepare_geography,review_route_durations,geography_summary
from scripts.native_turn import write_new

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path,required=True)
    parser.add_argument("--locations",type=Path,required=True,help="Reviewed old place ID to unique native slug")
    parser.add_argument("--route-reviews",type=Path,required=True,help="Explicit reviewed duration records; [] means none")
    parser.add_argument("--reviewer",required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    paths=[v.resolve() for v in (args.capture,args.locations,args.route_reviews,args.out)]
    if any(p.is_relative_to(root) for p in paths):
        parser.error("Keep all private migration inputs and outputs outside the repository")
    if paths[-1].exists():
        parser.error("Never overwrite a migration projection")
    capture,locations,reviews=[json.loads(p.read_text(encoding="utf-8-sig")) for p in paths[:3]]
    mapping=prepare_geography(capture,reviewer=args.reviewer)
    routes=review_route_durations(capture,mapping,locations=locations,reviews=reviews,reviewer=args.reviewer)
    p={"geography":mapping,"routes":routes,"canonical_activation_allowed":False}
    write_new(paths[-1],{"packet":p,"hash":digest(p)})
    print(json.dumps(geography_summary(mapping)|{"reviewed_routes":len(routes["packet"]["native_routes"])},
        ensure_ascii=False))

if __name__=="__main__":
    main()
