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
@pytest.mark.parametrize("kind",["practice","transformation"])
async def test_native_progression_stays_private_and_does_not_grant_power(scene,monkeypatch,kind):
    suffix="" if kind=="practice" else "_TRANSFORMATION"
    data=json.loads(Path(os.environ["EDWARD_PROGRESSION_INPUT"+suffix]).read_text(encoding="utf-8"))
    subject=data["brief"]["packet"]["actor"]
    ability="vibration sense" if kind=="practice" else "sky stride"
    scene.knowledge_eligibility="perception"
    agent=get_agent("world_state")
    async def determine(character,*,instructions):
        assert character.name==subject
        assert character.base_attributes["ability: "+("watch" if kind=="practice" else "walk")].startswith("established")
        assert "immortality" in instructions
        if kind=="practice":
            assert character.base_attributes["own traits"]
            assert character.base_attributes["own goal"]
            assert "belief:" in instructions
        assert ("nearby vibrations" if kind=="practice" else "mode of flight") in scene.history[0].message
        if kind=="transformation":
            assert "Persistent fever." in instructions
        assert "UNRELATED_PRIVATE_PROFILE_976" not in scene.json
        return [Call(uid="fixture-sense",name="add_attribute",arguments={"name":"ability: "+ability,
            "instructions":"Reviewed personal consequence."},result="Proposed limited technique.",called=True),
            Call(uid="fixture-confidence",name="update_attribute",arguments={"name":"belief: technique"},
                result="More willing to try the technique.",called=True)]
    monkeypatch.setattr(agent,"determine_character_development",determine)
    before=copy.deepcopy(data)
    result=await propose(data["world"],data["brief"],scene=scene,scope="synthetic")
    assert result["packet"]["status"]=="proposal_only"
    assert not result["packet"]["world_changed"] and not result["packet"]["publication_allowed"]
    assert data==before
    assert "ability: "+ability not in scene.character_data[subject].base_attributes
    saved=WorldState.model_validate_json(scene.world_state.model_dump_json())
    assert [c.uid for c in saved.suggestions[0].proposals]==["fixture-sense","fixture-confidence"]
    assert len(scene.character_data)==1
    assert "UNRELATED_PRIVATE_PROFILE_976" not in json.dumps(result)
    Path(os.environ["EDWARD_PROGRESSION_PROPOSAL"+suffix]).write_text(json.dumps(result),encoding="utf-8")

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
