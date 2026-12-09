"""Run with Talemate's own pytest scene fixture, in its own environment."""
from unittest.mock import AsyncMock

import pytest
from talemate import instance
from talemate.agents.narrator import Prompt

from integrations.talemate_provider import make_handoff, render


@pytest.mark.asyncio
async def test_native_narrator_draft_without_history_commit(scene, monkeypatch):
    narrator = instance.get_agent("narrator")
    original = list(scene.history)
    passage = "A lantern stands on the table."
    packet = make_handoff(request_id="integration-test-lantern", revision=0,
                          passage=passage, visible_event_ids=[1], scope="synthetic")
    fake = AsyncMock(return_value=("The lantern rests on the table.",
                                   {"response": "The lantern rests on the table."}))
    monkeypatch.setattr(Prompt, "request", fake)
    result = await render(packet, narrator=narrator, isolated_scene=scene)
    assert result["status"] == "needs_edward_review"
    assert "lantern" in result["draft"].lower()
    assert result["context_hash"] == packet["hash"]
    assert fake.await_args.args[0] == "narrator.paraphrase"
    assert fake.await_args.kwargs["vars"]["text"] == passage
    assert list(scene.history) == original
