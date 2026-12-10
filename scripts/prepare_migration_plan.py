"""Build the private combined migration plan, without native or model work."""
import argparse
import json
from pathlib import Path
from integrations.canon_migration_plan import prepare_plan,plan_summary
from scripts.native_turn import write_new

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("capture","identities","geography","physical","placements","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--reviewer",required=True)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    paths=[getattr(args,n).resolve() for n in ("capture","identities","geography","physical","placements","out")]
    if any(p.is_relative_to(root) for p in paths):
        parser.error("Keep all private migration inputs and outputs outside the repository")
    if paths[-1].exists():
        parser.error("Never overwrite an existing migration plan")
    capture,identities,geography,physical,placements=[json.loads(p.read_text(encoding="utf-8-sig")) for p in paths[:5]]
    from core.turns import digest
    if (set(geography)!={"packet","hash"} or digest(geography["packet"])!=geography["hash"]
        or geography["packet"]["canonical_activation_allowed"] is not False):
        raise ValueError("Exact private geography projection required")
    g=geography["packet"]
    plan=prepare_plan(capture,identities,g["geography"],g["routes"],physical,
        placements=placements,reviewer=args.reviewer)
    write_new(paths[-1],plan)
    print(json.dumps(plan_summary(plan),ensure_ascii=False))

if __name__=="__main__":
    main()
