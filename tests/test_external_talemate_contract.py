"""Lightweight tests for the handoff contract, no optional dependency."""
import asyncio
import unittest

from core.context import ContextError
from integrations.talemate_provider import make_handoff, render


class TalemateContractTests(unittest.TestCase):
    def test_live_disabled(self):
        with self.assertRaises(ContextError):
            make_handoff(request_id="integration-test-x", revision=1, passage="test",
                         visible_event_ids=[1], scope="live")

    def test_tampering_rejected_before_provider(self):
        envelope = make_handoff(request_id="integration-test-x", revision=1,
                                passage="A door opens.", visible_event_ids=[1], scope="synthetic")
        envelope["packet"]["passage"] = "A door closes."
        with self.assertRaises(ContextError):
            asyncio.run(render(envelope, narrator=None, isolated_scene=None))
