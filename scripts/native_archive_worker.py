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
import tempfile


def _read(path):
    if Path(path).is_symlink():
        raise ValueError("No symbolic-link input for private native archive")
    return json.loads(Path(path).read_text(encoding="utf-8"))


async def archive(candidate,approval,base,*,local_data=None):
    from talemate.tale_mate import Scene
    from talemate.character import Character
    import talemate.instance as instance
    import talemate.config.state as state
    from talemate.config.schema import Config
    from talemate.agents.memory import MemoryAgent
    from integrations.adventure_talemate_checkpoint import (
        restore_native_session,validate_session)
    from integrations.adventure_turn_review import archive_candidate,validate_approval

    class SourceOnlyMemory(MemoryAgent):
        """Use native agent interface, but never open the user's vector DB.

        Upstream load_scene_from_data requires an instantiated memory agent
        even when restoring a source-only scene. Like the upstream native
        persistence fixture, this archive worker has no retrieval backend:
        the native saved knowledge/perspectives are authoritative.
        """
        async def set_db(self):
            return None

        async def add(self, *args, **kwargs):
            return True

        async def add_many(self, *args, **kwargs):
            return None

        async def rebuild_audience_index(self, *args, **kwargs):
            return None

        def close_db(self, *args, **kwargs):
            return None

    data=validate_approval(candidate,approval,base) if local_data is None else None
    if local_data is not None and (base is None or approval is not None):
        raise ValueError("Restored local archive requires a base and its embedded projection")
    old_agents=dict(instance.AGENTS)
    old_config,old_file=state.CONFIG,state.CONFIG_FILE
    old_scenes_dir=Scene.__dict__.get("scenes_dir")
    with tempfile.TemporaryDirectory(prefix="edward-talemate-archive-") as private:
        state.CONFIG_FILE=Path(private)/"config.yaml"
        state.CONFIG=Config()
        Scene.scenes_dir=classmethod(lambda cls: private)
        instance.AGENTS.clear()
        try:
            instance.AGENTS["memory"]=SourceOnlyMemory()
            scene=Scene()
            if local_data is not None:
                from integrations.adventure_migration_history import archive_local_projection
                folder=Path(local_data)
                return await archive_local_projection(base,candidate,
                    capture=_read(folder/"capture.json"),identities=_read(folder/"identities.json"),
                    source=_read(folder/"encounter_review.json")["source"],scene=scene,scope="synthetic")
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
        finally:
            instance.AGENTS.clear()
            instance.AGENTS.update(old_agents)
            state.CONFIG,state.CONFIG_FILE=old_config,old_file
            if old_scenes_dir is not None:
                Scene.scenes_dir=old_scenes_dir


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate",required=True)
    parser.add_argument("--approval")
    parser.add_argument("--local-data",type=Path,help="Use existing restored migration projection instead of synthetic turn approval")
    parser.add_argument("--base")
    parser.add_argument("--out",required=True)
    args=parser.parse_args()
    base=_read(args.base) if args.base else None
    candidate=_read(args.candidate)
    if (args.local_data is None)==(args.approval is None):
        parser.error("Choose exact approval or restored local data")
    approval=_read(args.approval) if args.approval else None
    paired=asyncio.run(archive(candidate,approval,base,local_data=args.local_data))
    from core.native_session_store import _atomic_json
    path=Path(args.out)
    if path.exists():
        if _read(path)!=paired:
            raise ValueError("Refusing to overwrite an existing paired native session")
    else:
        _atomic_json(path,paired,immutable=True)
    if args.local_data is not None:
        print(json.dumps({"scope":"synthetic","status":"restored_local_source_archived",
            "hash":paired["hash"],"message_count":len(paired["packet"]["native_scene"]["history"])},sort_keys=True))
        return
    print(json.dumps({"scope":"synthetic","status":"paired_source_archived",
                      "sha256":paired["sha256"],
                      "revision":len(paired["packet"]["turns"])},sort_keys=True))


if __name__=="__main__":
    main()
