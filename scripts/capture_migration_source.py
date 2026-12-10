"""Local private source export, no model requests and no database writes."""
import argparse
import json
from pathlib import Path
from edward_director import connect
from integrations.postgres_migration_source import capture,validate_capture,_status,audit_actor_links
from scripts.native_turn import write_new

def capture_current(expected,*,canon_world):
    """Read-only transaction plus latest stopped boundary verification."""
    with connect() as conn:
        try:
            result=capture(conn,expected=expected,canon_world=canon_world)
            p=validate_capture(result)
            links=audit_actor_links(result)
        finally:
            conn.rollback()
        # A second transaction sees the actual latest runtime, unlike the
        # internally stable repeatable-read snapshot. Refuse stale exports.
        try:
            conn.execute("SET TRANSACTION READ ONLY")
            _status(conn.execute("SELECT engine.live_story_status(%s)",(expected["world"],)).fetchone()[0],expected)
        finally:
            conn.rollback()
    return result,p,links


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary",required=True,type=Path,help="Reviewed current Notion/runtime boundary JSON")
    parser.add_argument("--canon-world",required=True)
    parser.add_argument("--out",required=True,type=Path,help="New private output outside the checkout")
    args=parser.parse_args()
    from scripts.external_engines import ROOT
    target=args.out.resolve()
    if target.is_relative_to(ROOT.resolve()):
        parser.error("Keep private source capture outside the repository")
    if target.exists():
        parser.error("Never overwrite an existing capture")
    expected=json.loads(args.boundary.read_text(encoding="utf-8-sig"))
    result,p,links=capture_current(expected,canon_world=args.canon_world)
    write_new(target,result)
    print(json.dumps({"status":p["status"],"hash":result["hash"],
        "table_count":len(p["sections"]),"row_count":sum(s["count"] for s in p["sections"]),
        "unmapped_table_count":len(p["unmapped_tables"]),"actor_link_audit":links,
        "canonical_activation_allowed":False}))

if __name__=="__main__":
    main()
