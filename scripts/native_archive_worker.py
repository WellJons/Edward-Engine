"""Talemate-side ORIGINAL Scene archiver for one approved Adventure turn.

Runs in the separately installed pinned Talemate Python environment.
Input source and director approval are immutable and synthetically scoped.
It archives the *reviewed source*, never a narrator guess or private dossier.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path


def _read(path):
    if Path(path).is_symlink():
        raise ValueError("No symbolic-link input for private native archive")
    return json.loads(Path(path).read_text(encoding="utf-8"))


async def archive(candidate,approval,base):
    from talemate.tale_mate import Scene
    from talemate.character import Character
    from integrations.adventure_talemate_checkpoint import (
        restore_native_session,validate_session)
    from integrations.adventure_turn_review import archive_candidate,validate_approval
    data=validate_approval(candidate,approval,base)
    scene=Scene()
    if base is None:
        viewer=data["turn"]["packet"]["viewer"]
        scene.name="Edward synthetic integrated session"
        scene.project_name="edward_synthetic_integrated"
        scene.knowledge_eligibility="perception"
        scene.character_data={viewer:Character(name=viewer,is_player=True)}
        scene._agent_settings_opted_out=True
    else:
        await restore_native_session(base,scene=scene,scope="synthetic")
    paired=archive_candidate(scene,candidate,approval,base=base,scope="synthetic")
    validate_session(paired)
    return paired


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate",required=True)
    parser.add_argument("--approval",required=True)
    parser.add_argument("--base")
    parser.add_argument("--out",required=True)
    args=parser.parse_args()
    base=_read(args.base) if args.base else None
    candidate=_read(args.candidate)
    approval=_read(args.approval)
    paired=asyncio.run(archive(candidate,approval,base))
    from core.native_session_store import _atomic_json
    path=Path(args.out)
    if path.exists():
        if _read(path)!=paired:
            raise ValueError("Refusing to overwrite an existing paired native session")
    else:
        _atomic_json(path,paired,immutable=True)
    print(json.dumps({"scope":"synthetic","status":"paired_source_archived",
                      "sha256":paired["sha256"],
                      "revision":len(paired["packet"]["turns"])},sort_keys=True))


if __name__=="__main__":
    main()
