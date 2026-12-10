"""Actual native Talemate suggestion path on an independent Adventure source."""
import json
import os
from pathlib import Path
from unittest.mock import AsyncMock
import pytest
from _world_state_helpers import make_actor
from talemate.game.focal.schema import Call
from talemate.instance import get_agent
from talemate.world_state import WorldState
from integrations.adventure_talemate_progression import propose

@pytest.mark.asyncio
async def test_native_progression_suggests_only_earned_new_ability(scene,monkeypatch):
    brief=json.loads(Path(os.environ["EDWARD_PROGRESSION_REQUEST"]).read_text(encoding="utf-8"))
    actor=make_actor(scene,brief["packet"]["actor"])
    agent=get_agent("world_state")
    limits="Observe familiar terrain at night; requires usable eyes and available light."
    calls=[
        Call(uid="earned",name="add_attribute",arguments={"name":"ability:night_watch"},result=limits,called=True),
        Call(uid="overwrite",name="add_attribute",arguments={"name":"ability:watch"},result="Unlimited vision.",called=True),
        Call(uid="healing",name="update_description",arguments={},result="Immortal and invulnerable.",called=True),
    ]
    determine=AsyncMock(return_value=calls)
    monkeypatch.setattr(agent,"determine_character_development",determine)
    result=await propose(brief,agent=agent,character=actor,scope="synthetic")
    assert result["packet"]["status"]=="proposals_need_review"
    assert [x["ability"] for x in result["packet"]["proposals"]]==["night_watch"]
    assert "Practice observing the landing" in determine.call_args.kwargs["instructions"]
    assert "REMOTE_PRIVATE_SESSION_478" not in determine.call_args.kwargs["instructions"]
    assert "night_watch" not in actor.base_attributes
    assert result["packet"]["publication_allowed"] is False
    saved=WorldState.model_validate_json(scene.world_state.model_dump_json())
    assert [c.uid for c in saved.suggestions[0].proposals]==["earned"]
    Path(os.environ["EDWARD_PROGRESSION_PROPOSAL"]).write_text(json.dumps(result,ensure_ascii=False),encoding="utf-8")
    # Reusing a scene with existing pending suggestions is not an isolated request.
    with pytest.raises(ValueError,match="Fresh isolated"):
        await propose(brief,agent=agent,character=actor,scope="synthetic")
