"""One-time preparation of the real stopped Chronicles for native migration.

Reuse existing private review archive, Notion memory and read-only capture.
No game turn, model call, canonical write or native-world activation.
"""
import argparse
import getpass
import json
import os
from pathlib import Path
from zipfile import ZipFile

from local_web import canon_memory
from integrations.notion_canon_reader import NotionCanonReader
from scripts.capture_migration_source import capture_current
from scripts.prepare_migration_bundle import read_drafts, projections
from scripts.native_turn import write_new


def read_config(archive):
    with ZipFile(archive) as z:
        rows=[i for i in z.infolist() if i.filename=="notion_config.json"]
        if len(rows)!=1 or rows[0].file_size>16000:
            raise ValueError("Expected private resume kit with notion_config.json")
        config=json.loads(z.read(rows[0]))
    required={"runbook","protocol","v5","narrative_package","current_point","canon_world"}
    if not isinstance(config,dict) or set(config)!=required:
        raise ValueError("Invalid private resume configuration")
    if any(not isinstance(v,str) or not v.strip() for v in config.values()):
        raise ValueError("Missing resume configuration value")
    return config


def prepare_resume(archive,target,*,reader,reviewer,api_query=None,existing_capture=None):
    archive=Path(archive).resolve();target=Path(target).resolve()
    root=Path(__file__).resolve().parents[1]
    if archive.is_relative_to(root) or target.is_relative_to(root) or target.exists():
        raise ValueError("Keep the resume kit and new output directory outside checkout")
    if not isinstance(reviewer,str) or not reviewer.strip():
        raise ValueError("Migration reviewer required")
    boundary,docs,encounter=read_drafts(archive)
    config=read_config(archive)
    canon_world=config.pop("canon_world")
    memory=canon_memory.prepare(reader,**config,current_scene=boundary["source_id"])
    scene=memory["packet"]["story"]["packet"]["current_scene"]
    if (scene["id"]!=boundary["source_id"] or
        canon_memory._scene_order(scene)!=boundary["source_scene"] or
        scene["properties"].get("Статус")!="Текущая" or
        scene["properties"].get("Конечная секунда")!=boundary["endpoint"]):
        raise ValueError("Resume kit no longer matches the current Notion scene")
    if existing_capture is not None:
        from integrations.postgres_migration_source import validate_capture,audit_actor_links
        source=Path(existing_capture).resolve()
        if source.is_relative_to(root):raise ValueError("Keep the private capture outside checkout")
        capture=json.loads(source.read_text(encoding="utf-8-sig"))
        p=validate_capture(capture)
        if p["canon_world"]!=canon_world:raise ValueError("Capture canonical world differs")
        links=audit_actor_links(capture)
    elif api_query is None:
        capture,p,links=capture_current(boundary,canon_world=canon_world)
    else:
        from integrations.postgres_migration_api import capture_api
        capture,p,links=capture_api(api_query,expected=boundary,canon_world=canon_world)
    if p["boundary"]!=boundary:
        raise ValueError("Captured database differs from private resume kit")
    target.mkdir(mode=0o700,parents=True,exist_ok=False)
    # Keep private data outside source control. The same cache can be used
    # by the prepared-context path; no second refresh or export required.
    canon_memory._save(target/"notion-memory",memory)
    write_new(target/"capture.json",capture)
    report=projections(capture,docs,encounter,reviewer=reviewer,
        emit=lambda name,value:write_new(target/name,value),notion_memory=memory)
    report["actor_link_audit"]=links
    write_new(target/"report.json",report)
    return {"status":"private_resume_prepared","source_scene":boundary["source_scene"],
        "actor_count":links["actor_count"],"stages":{k:v["status"] for k,v in report["stages"].items()},
        "canonical_activation_allowed":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kit",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--reviewer",default="Existing reviewed source kit; local preparation")
    source=p.add_mutually_exclusive_group()
    source.add_argument("--supabase-project",help="Use read-only Management API instead of PostgreSQL password")
    source.add_argument("--capture",type=Path,help="Reuse existing sealed private SQL capture; refresh Notion directly")
    a=p.parse_args()
    token=os.environ.get("EDWARD_NOTION_TOKEN") or getpass.getpass("Notion integration token (local): ")
    if not token:p.error("Notion token required")
    api_query=None
    if a.supabase_project:
        from integrations.postgres_migration_api import management_query
        access=os.environ.get("SUPABASE_ACCESS_TOKEN") or getpass.getpass("Supabase access token (local, read only): ")
        api_query=management_query(a.supabase_project,access)
    # Initial migration loads whole source pages, including long scenes and
    # method documents. Use the existing reader's full supported budgets,
    # not its smaller interactive-context defaults. Nothing is truncated.
    reader=NotionCanonReader.from_token(token,max_pages=256,max_blocks=10000,
        max_depth=16,max_bytes=20_000_000,max_relation_pages=32)
    result=prepare_resume(a.kit,a.out,reader=reader,reviewer=a.reviewer,api_query=api_query,existing_capture=a.capture)
    print(json.dumps(result,ensure_ascii=False))


if __name__=="__main__":
    main()
