"""Use original Talemate template rendering; stub only model response and
fixture-level context dependencies, not Prompt.request or NarratorAgent.
"""
import copy
import json
import os
from pathlib import Path
from unittest.mock import Mock

import pytest
from integrations.adventure_talemate_scene import draft_turn,checked_turn
from .test_narrator_templates import (
    narrator_agent,setup_agents,active_context,mock_editor_agent,
    mock_conversation_agent,mock_narrator_agent_for_registry,
)
from .conftest import mock_llm_client
from .helpers import create_scene_with_characters,create_mock_character
from talemate.scene_message import NarratorMessage


@pytest.fixture
def mock_scene():
    scene=create_scene_with_characters(
        characters=[create_mock_character(name="Diagnostic traveler",is_player=True,
                                          description="A traveler at a river crossing.")],
        context="Grounded fantasy. Describe only what the player can perceive.",
        description="A river crossing.",intro="",outline="",title="Diagnostic crossing")
    scene.context_history=Mock(return_value=[])
    scene.last_message_of_type=Mock(return_value=None)
    scene.perspectives.default="Second person limited to sensory observations. Do not choose for the player."
    return scene


def load_packet():
    return json.loads(Path(os.environ["EDWARD_SCENE_HANDOFF"]).read_text(encoding="utf-8"))


@pytest.mark.asyncio
async def test_real_native_prompt_for_reviewed_adventure_turn(active_context,mock_scene):
    narrator=active_context
    envelope=load_packet()
    p=checked_turn(envelope)
    narrator.client.send_prompt.return_value="The corroded fittings resist before revealing a stamped cipher."
    original=list(mock_scene.history)
    result=await draft_turn(envelope,narrator=narrator,isolated_scene=mock_scene,scope="synthetic")
    assert result["player_action"]=="Look at the ferry gate."
    assert result["status"]=="needs_review"
    assert result["history_committed"] is False
    assert result["world_changed"] is False
    assert list(mock_scene.history)==original
    assert len(result["blocks"])==len(p["consequences"])
    calls=narrator.client.send_prompt.call_args_list
    assert len(calls)==len(p["consequences"])
    for call,e in zip(calls,p["consequences"]):
        text=str(call.args[0])
        assert e["text"] in text
        assert "OFFSCREEN_PRIVATE_871" not in text
        assert "repair_disagreement" not in text
        assert "Look at the ferry gate." not in text
    assert result["blocks"][0]["text"]


@pytest.mark.asyncio
async def test_reject_dirty_scene_and_changed_packet_before_generation(active_context,mock_scene):
    narrator=active_context
    envelope=load_packet()
    changed=copy.deepcopy(envelope)
    changed["packet"]["action"]["text"]="Invented player choice."
    with pytest.raises(ValueError):
        await draft_turn(changed,narrator=narrator,isolated_scene=mock_scene,scope="synthetic")
    mock_scene.history.append(NarratorMessage(message="PRIVATE_OTHER_SCENE"))
    with pytest.raises(ValueError):
        await draft_turn(envelope,narrator=narrator,isolated_scene=mock_scene,scope="synthetic")
    narrator.client.send_prompt.assert_not_called()
