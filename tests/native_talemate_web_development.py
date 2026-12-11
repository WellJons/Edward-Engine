"""Original Talemate progression from a genuine reviewed native NPC turn."""
import json
import os
from pathlib import Path
import pytest
from talemate.game.focal.schema import Call
from talemate.instance import get_agent
from integrations.adventure_personal_followup import source,suggest

@pytest.mark.asyncio
async def test_personal_development_from_approved_episode(scene,monkeypatch):
    pair=json.loads(Path(os.environ["EDWARD_DEVELOPMENT_PAIR"]).read_text(encoding="utf-8"))
    events=pair["packet"]["turns"][-1]["packet"]["consequences"]
    event=next(e for e in events if e["kind"]=="npc_resolution")
    package=source(pair,actor=event["actor"],source_ids=[event["id"]],reviewer="fixture director",scope="synthetic")
    scene.knowledge_eligibility="perception"
    async def determine(character,*,instructions):
        assert character.name==event["actor"]
        assert scene.history[0].message==event["text"]
        assert "REMOTE_PRIVATE_SESSION_478" not in scene.json
        return [Call(uid="fixture-commitment",name="add_attribute",
            arguments={"name":"commitment: landing repairs"},
            result="Will prioritize checking the landing before evening.",called=True)]
    monkeypatch.setattr(get_agent("world_state"),"determine_character_development",determine)
    proposal=await suggest(pair,package,scene=scene,scope="synthetic")
    assert proposal["packet"]["calls"][0]["uid"]=="fixture-commitment"
    assert not proposal["packet"]["world_changed"]
    Path(os.environ["EDWARD_DEVELOPMENT_OUT"]).write_text(json.dumps({"package":package,"proposal":proposal,
        "actor":event["actor"],"source_id":event["id"]}),encoding="utf-8")
