"""Private physical source mapping; no model, database or live native writes."""
import argparse
import json
from pathlib import Path
from integrations.canon_migration_physical import prepare_physical,physical_summary
from scripts.native_turn import write_new

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path,required=True)
    parser.add_argument("--identities",type=Path,required=True,help="Existing reviewed identity mapping envelope")
    parser.add_argument("--reviewer",required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    paths=[v.resolve() for v in (args.capture,args.identities,args.out)]
    if any(p.is_relative_to(root) for p in paths):
        parser.error("Keep all private migration inputs and outputs outside the repository")
    if paths[-1].exists():
        parser.error("Never overwrite an existing migration mapping")
    capture,identities=[json.loads(p.read_text(encoding="utf-8-sig")) for p in paths[:2]]
    mapping=prepare_physical(capture,identities,reviewer=args.reviewer)
    write_new(paths[-1],mapping)
    print(json.dumps(physical_summary(mapping),ensure_ascii=False))

if __name__=="__main__":
    main()
