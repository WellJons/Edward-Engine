"""Prepare private reviewed links from legacy runtime actors to Notion character cards."""
from core.archive import ArchiveError
import argparse
import json
from pathlib import Path

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,default=Path.home()/".edward-local")
    sub=parser.add_subparsers(dest="command",required=True)
    index=sub.add_parser("index",help="Index character cards already in the private Notion cache")
    index.add_argument("--out",required=True,type=Path)
    prepare=sub.add_parser("prepare",help="Create explicit actor-to-Notion-card source mapping")
    for name in ("capture","identities","manifest","out"):
        prepare.add_argument("--"+name,required=True,type=Path)
    prepare.add_argument("--reviewer",required=True)
    a=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    paths=[a.data.resolve(),a.out.resolve()]
    if a.command=="prepare":paths.extend(x.resolve() for x in (a.capture,a.identities,a.manifest))
    if any(x.is_relative_to(root) for x in paths) or a.out.exists():
        parser.error("Use private files and a new output outside checkout")
    try:
        from local_web import canon_memory
        from integrations.canon_migration_notion_profiles import (
            character_index,prepare_notion_profiles,profile_summary)
        from scripts.native_turn import write_new
        memory=canon_memory.load(a.data)
        if a.command=="index":
            result=character_index(memory)
            write_new(a.out,result)
            p=result["packet"]
            summary={"status":"private_character_card_index_saved","card_count":len(p["cards"]),
                "current_scene_id":p["current_scene_id"],"canonical_activation_allowed":False}
        else:
            for path,limit in ((a.capture,64*1024*1024),(a.identities,16*1024*1024),(a.manifest,4*1024*1024)):
                if path.stat().st_size>limit:parser.error("Private input exceeds its file budget")
            capture=json.loads(a.capture.read_text(encoding="utf-8-sig"))
            identities=json.loads(a.identities.read_text(encoding="utf-8-sig"))
            manifest=json.loads(a.manifest.read_text(encoding="utf-8-sig"))
            if not isinstance(manifest,dict) or set(manifest)!={"mappings"}:
                parser.error("Manifest must contain only a mappings array")
            result=prepare_notion_profiles(capture,identities,memory,
                mappings=manifest["mappings"],reviewer=a.reviewer)
            write_new(a.out,result)
            summary=profile_summary(result)
        print(json.dumps(summary,ensure_ascii=False,allow_nan=False))
    except (ArchiveError,ValueError,KeyError,TypeError,OSError) as exc:
        parser.error("Notion profile source preparation failed: "+str(exc))

if __name__=="__main__":main()
