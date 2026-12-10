"""Bind private source-reviewed encounter decisions to a captured plan."""
import argparse
import json
from pathlib import Path
from integrations.canon_migration_perception import bind_source_draft,bind_encounter
from scripts.native_turn import write_new

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("capture","identities","plan","draft","out"):
        parser.add_argument("--"+key,type=Path,required=True)
    parser.add_argument("--reviewer",required=True)
    a=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    paths=[getattr(a,k).resolve() for k in ("capture","identities","plan","draft","out")]
    if any(v.is_relative_to(root) for v in paths) or paths[-1].exists():
        parser.error("Use private files outside the checkout and a new output")
    capture,identities,plan,draft=[json.loads(v.read_text(encoding="utf-8-sig")) for v in paths[:-1]]
    source,review=bind_source_draft(capture,identities,draft,reviewer=a.reviewer)
    binding=bind_encounter(capture,identities,plan,source,review,scope="synthetic")
    write_new(paths[-1],{"source":source,"binding":binding})
    print(json.dumps({"reviewed_actors":len(review["packet"]["actors"]),
        "protected_identities":len(binding["packet"]["hidden"]),"canonical_activation_allowed":False}))

if __name__=="__main__":
    main()
