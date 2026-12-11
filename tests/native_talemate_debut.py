"""Use original Talemate Character Creator types with a private Adventure origin."""
import copy
import json
import os
from pathlib import Path
import pytest
from talemate.instance import get_agent
from talemate.agents.creator.character import (
    CharacterGenerationRequest, CharacterGenerationResult)
from integrations.adventure_talemate_debut import propose


@pytest.mark.asyncio
async def test_native_character_creator_produces_private_reviewable_debut(scene, monkeypatch):
    data=json.loads(Path(os.environ["EDWARD_DEBUT_INPUT"]).read_text(encoding="utf-8"))
    before=copy.deepcopy(data)
    scene.knowledge_eligibility="perception"
    creator=get_agent("creator")
    async def generation(request):
        assert isinstance(request,CharacterGenerationRequest)
        assert request.unified is True
        assert request.fill_misses is True
        assert request.content_role=="text"
        assert set(request.aspects)=={"name","description","attributes",
                                      "dialogue_instructions","example_dialogue"}
        assert "vanished river patrol" in request.content
        assert "PRIVATE_UNRELATED_NPC_SECRET_592" not in request.content
        assert "Tarin" in request.content
        assert "Generate an individual" in request.content
        return CharacterGenerationResult(
            name="Kesra",
            description="A young courier with torn gloves and tired eyes.",
            attributes={"goal":"Find the missing courier before the ferry closes.",
                        "memory_1":"I learned to navigate the river as a child.",
                        "memory_2":"I once delivered a message during a flood.",
                        "secret":"I concealed a letter after a fire.",
                        "wound":"I fear failing those who rely on me."},
            dialogue_instructions="Speaks softly but insists on precise answers.",
            example_dialogue=["Kesra: Did anyone see my missing courier?"])
    monkeypatch.setattr(creator,"generate_character_aspects",generation)
    proposal=await propose(data["world"],data["brief"],scene=scene,scope="synthetic")
    p=proposal["packet"]
    assert p["status"]=="proposal_only"
    assert p["native"]["name"]=="Kesra"
    assert p["world_changed"] is False
    assert p["publication_allowed"] is False
    assert data==before
    assert not scene.history and not scene.character_data
    assert "PRIVATE_UNRELATED_NPC_SECRET_592" not in json.dumps(proposal)
    Path(os.environ["EDWARD_DEBUT_PROPOSAL"]).write_text(
        json.dumps(proposal,ensure_ascii=False),encoding="utf-8")


@pytest.mark.asyncio
async def test_generation_rejects_stale_world_and_dirty_native_scene(scene, monkeypatch):
    data=json.loads(Path(os.environ["EDWARD_DEBUT_INPUT"]).read_text(encoding="utf-8"))
    scene.knowledge_eligibility="perception"
    creator=get_agent("creator")
    async def fail_if_called(request):
        raise AssertionError("Native generator must not see a stale input")
    monkeypatch.setattr(creator,"generate_character_aspects",fail_if_called)
    changed=copy.deepcopy(data["brief"])
    changed["packet"]["source"]["text"]="Invented new arrival"
    with pytest.raises(ValueError):
        await propose(data["world"],changed,scene=scene,scope="synthetic")
    scene.shared_context="UNRELATED_PRIVATE_SCENE_DATA"
    with pytest.raises(ValueError):
        await propose(data["world"],data["brief"],scene=scene,scope="synthetic")
