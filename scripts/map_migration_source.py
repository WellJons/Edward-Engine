"""Build the private actor migration manifest from an existing capture.

No model calls, database access or native world changes. Output is
restricted to a new file outside the repository. Review identity mapping
explicitly: this CLI never invents names or merges duplicate identities.
"""
import argparse
import json
from pathlib import Path
from integrations.canon_migration_mapping import prepare_mapping,mapping_summary
from scripts.native_turn import write_new

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path,required=True)
    parser.add_argument("--identities",type=Path,required=True,
        help="Private JSON object mapping every old actor ID to a reviewed native name")
    parser.add_argument("--reviewer",required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    paths=[args.capture.resolve(),args.identities.resolve(),args.out.resolve()]
    if any(p.is_relative_to(root) for p in paths):
        parser.error("Keep all private migration inputs and outputs outside the repository")
    if paths[-1].exists():
        parser.error("Never overwrite an existing mapping")
    capture=json.loads(paths[0].read_text(encoding="utf-8-sig"))
    identities=json.loads(paths[1].read_text(encoding="utf-8-sig"))
    m=prepare_mapping(capture,identities=identities,reviewer=args.reviewer)
    write_new(paths[-1],m)
    print(json.dumps(mapping_summary(m),ensure_ascii=False))

if __name__=="__main__":
    main()
