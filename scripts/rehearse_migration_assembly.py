"""Run stopped native structural assembly and retain a private rehearsal receipt.

The result is NOT an Adventure simulation checkpoint and cannot be played.
No model/provider requests, source writes or invented world progression.
"""
import argparse
import json
from pathlib import Path
from core.turns import digest
from integrations.adventure_migration_assembly import assemble
from integrations.canon_migration_plan import plan_summary
from scripts.native_turn import write_new

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("capture","identities","geography","physical","plan","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    paths=[getattr(args,n).resolve() for n in ("capture","identities","geography","physical","plan","out")]
    if any(p.is_relative_to(root) for p in paths):
        parser.error("Keep all private migration inputs and outputs outside the repository")
    if paths[-1].exists():
        parser.error("Never overwrite an existing rehearsal")
    capture,identities,geography,physical,plan=[json.loads(p.read_text(encoding="utf-8-sig")) for p in paths[:5]]
    if (set(geography)!={"packet","hash"} or digest(geography["packet"])!=geography["hash"]
        or geography["packet"]["canonical_activation_allowed"] is not False):
        raise ValueError("Exact private geography projection required")
    g=geography["packet"]
    world,guard,resources=assemble(capture,identities,g["geography"],g["routes"],physical,plan,scope="synthetic")
    try:
        # Resource snapshot owns a copy of the exact native WorldLedger.
        # Keep a single source of local world state in this private receipt.
        state=resources.snapshot()
        packet={"schema":1,"scope":"synthetic","capture":capture["hash"],"plan":plan["hash"],
            "status":"detached_native_assembly_rehearsed","resources":state,
            "routes":guard.snapshot_routes(),"physical":guard.physical.snapshot() if guard.physical else None,
            "summary":plan_summary(plan),"playable":False,"canonical_activation_allowed":False}
        write_new(paths[-1],{"packet":packet,"hash":digest(packet)})
        print(json.dumps({"status":packet["status"],"summary":packet["summary"],
            "playable":False,"canonical_activation_allowed":False},ensure_ascii=False))
    finally:
        guard.close()
        resources.close()
        world.bus.close()

if __name__=="__main__":
    main()
