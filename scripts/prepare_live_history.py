"""Seal reviewed local live Notion excerpt documents against a private capture."""
import argparse
import json
from pathlib import Path
from integrations.canon_migration_live_sources import prepare_live_history
from integrations.canon_migration_history import inventory
from scripts.native_turn import write_new

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("capture","documents","out"):
        parser.add_argument("--"+key,type=Path,required=True)
    parser.add_argument("--reviewer",required=True)
    a=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    paths=[v.resolve() for v in (a.capture,a.documents,a.out)]
    if any(v.is_relative_to(root) for v in paths) or paths[-1].exists():
        parser.error("Use new private files outside the repository")
    capture,docs=[json.loads(v.read_text(encoding="utf-8-sig")) for v in paths[:2]]
    # A boundary-bound review draft can also be supplied; reject it if
    # the runtime moved between live source review and local capture.
    if isinstance(docs,dict):
        if set(docs)!={"boundary","documents"} or docs["boundary"]!=capture["packet"]["boundary"]:
            raise ValueError("Live document draft belongs to another stopped boundary")
        docs=docs["documents"]
    supplement=prepare_live_history(capture,documents=docs,reviewer=a.reviewer)
    combined=inventory(capture,live_supplement=supplement)
    write_new(paths[-1],{"supplement":supplement,"inventory":combined})
    print(json.dumps({"supplemented_sources":len(docs),"historical_versions":len(combined["packet"]["versions"]),
        "canonical_activation_allowed":False}))

if __name__=="__main__":
    main()
