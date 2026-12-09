"""Run with Talemate's own pytest scene fixture, in its own environment."""
from unittest.mock import AsyncMock

import pytest
from talemate import instance
from talemate.agents.narrator import Prompt

from integrations.talemate_provider import make_handoff, make_visible_handoff, render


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



@pytest.mark.asyncio
async def test_native_narrator_only_observed_receipts(scene, monkeypatch):
    narrator = instance.get_agent("narrator")
    original = list(scene.history)
    viewer = "integration-test-dialogue-merchant"
    packet = make_visible_handoff(
        request_id="integration-test-dialogue-turn", viewer=viewer, scope="synthetic",
        event_ids=[11, 12], scene_packet={"actor": {"id": viewer, "secret": "PRIVATE"},
            "revision": 9, "events": [
                {"id": 11, "payload": {"actor": viewer, "report": "Предлагаю три монеты за доставку.",
                                       "internal_reason": "HIDDEN_MOTIVE"}},
                {"id": 12, "payload": {"actor": "integration-test-dialogue-guard", "report": "Согласен."}},
                {"id": 13, "payload": {"report": "UNRELATED"}},
            ]})
    fake = AsyncMock(return_value=("Они договорились.", {"response": "Они договорились."}))
    monkeypatch.setattr(Prompt, "request", fake)
    result = await render(packet, narrator=narrator, isolated_scene=scene)
    text = fake.await_args.kwargs["vars"]["text"]
    assert "Предлагаю три монеты за доставку." in text
    assert "Согласен." in text
    assert all(value not in text for value in ("PRIVATE", "HIDDEN_MOTIVE", "UNRELATED"))
    assert result["status"] == "needs_edward_review"
    assert list(scene.history) == original
