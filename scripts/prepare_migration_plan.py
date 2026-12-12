"""Build the private combined migration plan, without native or model work."""
import argparse
import json
from pathlib import Path
from core.archive import ArchiveError


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("capture","identities","geography","physical","placements","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--notion-profiles",type=Path,
        help="Optional sealed Notion actor profile receipt; required to apply canonical character cards")
    parser.add_argument("--player-physical",type=Path,help="Reviewed protagonist physical profile and prior conditions")
    parser.add_argument("--reviewer",required=True)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    names=("capture","identities","geography","physical","placements","out")
    paths=[getattr(args,n).resolve() for n in names]
    if args.notion_profiles is not None:
        notion_path=args.notion_profiles.resolve()
        if notion_path.is_relative_to(root):parser.error("Keep Notion profile receipts outside the repository")
    if any(p.is_relative_to(root) for p in paths):
        parser.error("Keep all private migration inputs and outputs outside the repository")
    if paths[-1].exists():
        parser.error("Never overwrite an existing migration plan")
    try:
        limits={"capture":64*1024*1024,"identities":16*1024*1024,
            "geography":32*1024*1024,"physical":32*1024*1024,"placements":16*1024*1024}
        values={}
        for name,limit in limits.items():
            path=getattr(args,name)
            if path.stat().st_size>limit:parser.error(name+" exceeds its private input budget")
            values[name]=json.loads(path.read_text(encoding="utf-8-sig"))
        from core.turns import digest
        geography=values["geography"]
        if (not isinstance(geography,dict) or set(geography)!={"packet","hash"}
            or not isinstance(geography.get("packet"),dict)
            or digest(geography["packet"])!=geography["hash"]
            or geography["packet"].get("canonical_activation_allowed") is not False):
            raise ValueError("Exact private geography projection required")
        g=geography["packet"]
        if not isinstance(g.get("geography"),dict) or not isinstance(g.get("routes"),dict):
            raise ValueError("Geography bundle lacks exact geography and route projections")
        notion_profiles=None
        if args.notion_profiles is not None:
            if notion_path.stat().st_size>64*1024*1024:
                parser.error("Notion profile receipt exceeds its private input budget")
            notion_profiles=json.loads(notion_path.read_text(encoding="utf-8-sig"))
        player_physical=None
        if args.player_physical is not None:
            path=args.player_physical.resolve()
            if path.is_relative_to(root) or path.stat().st_size>16*1024*1024:
                raise ValueError("Expected bounded private protagonist physical review outside checkout")
            player_physical=json.loads(path.read_text(encoding="utf-8-sig"))
        from integrations.canon_migration_plan import prepare_plan,plan_summary
        from scripts.native_turn import write_new
        plan=prepare_plan(values["capture"],values["identities"],g["geography"],g["routes"],
            values["physical"],placements=values["placements"],reviewer=args.reviewer,
            notion_profiles=notion_profiles,player_physical=player_physical)
        write_new(paths[-1],plan)
        print(json.dumps(plan_summary(plan),ensure_ascii=False,allow_nan=False))
    except (ArchiveError,ValueError,KeyError,TypeError,OSError) as exc:
        parser.error("Native migration plan preparation failed: "+str(exc))


if __name__=="__main__":main()
