"""Local private source export, no model requests and no database writes."""
import argparse
import json
from pathlib import Path
from edward_director import connect
from integrations.postgres_migration_source import capture,validate_capture,_status,audit_actor_links
from scripts.native_turn import write_new

def capture_current(expected,*,canon_world,notion_memory=None,world=None):
    """Read-only transaction plus latest stopped boundary verification."""
    with connect() as conn:
        try:
            if notion_memory is not None:
                from local_web.canon_memory import reviewed_resume_boundary
                conn.execute("SET TRANSACTION READ ONLY")
                current=conn.execute("SELECT engine.live_story_status(%s)",(world,)).fetchone()[0]
                expected=reviewed_resume_boundary(notion_memory,current)
                conn.rollback()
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
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--boundary",type=Path,help="Reviewed current Notion/runtime boundary JSON")
    source.add_argument("--notion-data",type=Path,help="Private refreshed Notion director memory; derive exact matching boundary")
    parser.add_argument("--world",help="Existing stopped runtime world, required with --notion-data")
    parser.add_argument("--canon-world",required=True)
    parser.add_argument("--out",required=True,type=Path,help="New private output outside the checkout")
    args=parser.parse_args()
    from scripts.external_engines import ROOT
    target=args.out.resolve()
    if target.is_relative_to(ROOT.resolve()):
        parser.error("Keep private source capture outside the repository")
    if target.exists():
        parser.error("Never overwrite an existing capture")
    if args.notion_data is not None:
        if not args.world:parser.error("--notion-data requires --world")
        from local_web.canon_memory import load
        result,p,links=capture_current(None,canon_world=args.canon_world,
            notion_memory=load(args.notion_data),world=args.world)
    else:
        if args.world:parser.error("--world is only used with --notion-data")
        expected=json.loads(args.boundary.read_text(encoding="utf-8-sig"))
        result,p,links=capture_current(expected,canon_world=args.canon_world)
    write_new(target,result)
    print(json.dumps({"status":p["status"],"hash":result["hash"],
        "table_count":len(p["sections"]),"row_count":sum(s["count"] for s in p["sections"]),
        "unmapped_table_count":len(p["unmapped_tables"]),"actor_link_audit":links,
        "canonical_activation_allowed":False}))

if __name__=="__main__":
    main()
