"""Original native progression suggestion on actual Adventure source."""
import copy
import json
import os
from pathlib import Path
from unittest.mock import AsyncMock
import pytest
from talemate.game.focal.schema import Call
from talemate.instance import get_agent
from talemate.world_state import WorldState
from integrations.adventure_talemate_progression import propose

@pytest.mark.asyncio
async def test_native_progression_stays_private_and_does_not_grant_power(scene,monkeypatch):
    data=json.loads(Path(os.environ["EDWARD_PROGRESSION_INPUT"]).read_text(encoding="utf-8"))
    scene.knowledge_eligibility="perception"
    agent=get_agent("world_state")
    async def determine(character,*,instructions):
        assert character.name=="Tarin"
        assert character.base_attributes["ability: watch"].startswith("established")
        assert "immortality" in instructions
        assert "nearby vibrations" in scene.history[0].message
        assert "UNRELATED_PRIVATE_PROFILE_976" not in scene.json
        return [Call(uid="fixture-sense",name="add_attribute",arguments={"name":"ability: vibration sense",
            "instructions":"Reviewed nearby vibration exercise."},result="Sense local vibrations.",called=True),
            Call(uid="fixture-confidence",name="update_attribute",arguments={"name":"confidence"},
                result="More willing to try the technique.",called=True)]
    monkeypatch.setattr(agent,"determine_character_development",determine)
    before=copy.deepcopy(data)
    result=await propose(data["world"],data["brief"],scene=scene,scope="synthetic")
    assert result["packet"]["status"]=="proposal_only"
    assert not result["packet"]["world_changed"] and not result["packet"]["publication_allowed"]
    assert data==before
    assert "ability: vibration sense" not in scene.character_data["Tarin"].base_attributes
    saved=WorldState.model_validate_json(scene.world_state.model_dump_json())
    assert [c.uid for c in saved.suggestions[0].proposals]==["fixture-sense","fixture-confidence"]
    assert len(scene.character_data)==1
    assert "UNRELATED_PRIVATE_PROFILE_976" not in json.dumps(result)
    Path(os.environ["EDWARD_PROGRESSION_PROPOSAL"]).write_text(json.dumps(result),encoding="utf-8")

@pytest.mark.asyncio
async def test_wrong_source_and_empty_proposals(scene,monkeypatch):
    data=json.loads(Path(os.environ["EDWARD_PROGRESSION_INPUT"]).read_text(encoding="utf-8"))
    scene.knowledge_eligibility="perception"
    determine=AsyncMock(return_value=[])
    monkeypatch.setattr(get_agent("world_state"),"determine_character_development",determine)
    changed=copy.deepcopy(data["brief"])
    changed["packet"]["actor"]="Mera"
    with pytest.raises(ValueError):
        await propose(data["world"],changed,scene=scene,scope="synthetic")
    determine.assert_not_awaited()
    result=await propose(data["world"],data["brief"],scene=scene,scope="synthetic")
    assert result["packet"]["calls"]==[]
    assert scene.world_state.suggestions==[]
