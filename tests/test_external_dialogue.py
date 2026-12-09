"""Real Concordia conversational prefab; deterministic model only in CI."""
import importlib.util
import json
import os
import unittest
from unittest.mock import Mock, patch

from core.context import ContextError
from core.dialogue import dialogue_context
from integrations.concordia_dialogue import checked_context, propose_dialogue
from integrations.postgres_native_dialogues import resolve_native_turn, prepare_visible_narration
from integrations.talemate_provider import make_visible_handoff

A = "integration-test-dialogue-merchant"
B = "integration-test-dialogue-guard"
C = "integration-test-dialogue-absent"
CONV = "integration-test-dialogue-pair"
REQUEST = "integration-test-dialogue-turn"
OFFER = {"action": "offer_payment", "speech": "Предлагаю три монеты за доставку.",
         "payer": A, "coins": 3}
ACCEPT = {"action": "accept_payment", "speech": "Согласен."}


def pair(actor=A, turn=1, revision=7, offer=None):
    other = B if actor == A else A
    return dialogue_context({
        "dialogue": CONV, "actor": actor, "turn": turn, "revision": revision,
        "own_context": {"id": actor, "own_profile": {"goal": "secure a fair deal",
            "secret_context": "PRIVATE_MERCHANT_196" if actor == A else "PRIVATE_GUARD_278"},
            "canon_grounding": {"presence_memory": "DIRECTOR_ONLY_512"}},
        "voice_context": {"style": "practical"},
        "counterparty": {"id": other, "persona": {"name": other}},
        "pending_offer": offer,
        "transcript": [] if offer is None else [{"turn": 1, "actor": A,
            "kind": "agent_offer_payment", "report": OFFER["speech"], "coins": 3}],
        "allowed_actions": ["say", "offer_payment", "accept_payment", "reject_payment", "close"],
    }, actor, "pair", [A, B])


def projection(viewer=A):
    return {"actor": {"id": viewer}, "revision": 9, "events": [
        {"id": 11, "payload": {"actor": A, "report": OFFER["speech"], "hidden": "SECRET"}},
        {"id": 12, "payload": {"actor": B, "report": ACCEPT["speech"]}},
        {"id": 13, "payload": {"actor": C, "report": "Unrelated event."}}
    ]}


class ContractTests(unittest.TestCase):
    def test_native_scope_and_hash(self):
        c = pair()
        self.assertEqual(checked_context(c)["actor"], A)
        with self.assertRaises(ContextError):
            propose_dialogue(c, model=None, embedder=None, scope="live")
        c["packet"]["turn_packet"]["own_context"]["id"] = B
        with self.assertRaises(ContextError):
            checked_context(c)

    def test_viewer_projection(self):
        packet = make_visible_handoff(request_id=REQUEST, viewer=A, scene_packet=projection(),
                                      event_ids=[12,11], scope="synthetic")
        self.assertEqual(packet["packet"]["visible_event_ids"], [11,12])
        self.assertIn(OFFER["speech"], packet["packet"]["passage"])
        self.assertNotIn("SECRET", packet["packet"]["passage"])
        self.assertNotIn("Unrelated", packet["packet"]["passage"])
        for viewer, ids in [(C,[11]), (A,[14])]:
            with self.assertRaises(ContextError):
                make_visible_handoff(request_id=REQUEST, viewer=viewer,
                                     scene_packet=projection(), event_ids=ids, scope="synthetic")

    def test_existing_resolver_handoff(self):
        conn = Mock()
        conn.execute.return_value.fetchone.return_value = ("turn_open", REQUEST)
        c = pair()
        envelope = {"actor": A, "context_hash": c["hash"], "proposal": OFFER}
        provider = Mock(return_value=envelope)
        receipt = {"status": "committed", "event": 11}
        with patch("integrations.postgres_native_dialogues.load_turn", return_value=c), \
             patch("integrations.postgres_native_dialogues.submit_npc_turn", return_value=receipt) as submit:
            self.assertEqual(resolve_native_turn(conn, "fixture", REQUEST, CONV, A,
                                                "pair", [A,B], provider=provider), receipt)
            provider.assert_called_once_with(c)
            submit.assert_called_once_with(conn, "fixture", REQUEST, envelope, c)
        with patch("integrations.postgres_native_dialogues.scalar", return_value=projection()) as scalar:
            handoff = prepare_visible_narration(conn, "fixture", A, REQUEST, [receipt])
            self.assertEqual(handoff["packet"]["visible_event_ids"], [11])
            scalar.assert_called_once_with(conn, "SELECT engine.scene_packet(%s,%s,%s)", ("fixture",A,10))
        conn.commit.assert_not_called()


native = importlib.util.find_spec("concordia") is not None
if os.getenv("EDWARD_REQUIRE_NATIVE_CONCORDIA") == "1" and not native:
    raise RuntimeError("Native Concordia required")


@unittest.skipUnless(native, "Native dependency installed in external-engine job")
class NativeDialogueTests(unittest.TestCase):
    def test_two_native_conversational_agents(self):
        import numpy as np
        from concordia.language_model.no_language_model import NoLanguageModel
        class FixtureModel(NoLanguageModel):
            def __init__(self, action):
                self.action = action
                self.prompts = []
            def sample_text(self, prompt, **kwargs):
                self.prompts.append(prompt)
                if "EDWARD_DIALOGUE_JSON" in prompt:
                    return json.dumps(self.action, ensure_ascii=False)
                return "Reflect on personal knowledge and the present conversation."
        ma, mb = FixtureModel(OFFER), FixtureModel(ACCEPT)
        first = propose_dialogue(pair(), model=ma, embedder=lambda _: np.array([1.0,0.0]),
                                 scope="synthetic")
        self.assertEqual(first["proposal"], OFFER)
        # Second actor gets only the confirmed offer, not the first actor's thoughts.
        second_context = pair(B, turn=2, revision=8, offer={"proposer": A, "payer": A,
                              "payee": B, "coins": 3, "turn": 1})
        second = propose_dialogue(second_context, model=mb,
                                  embedder=lambda _: np.array([1.0,0.0]), scope="synthetic")
        self.assertEqual(second["proposal"], ACCEPT)
        a_text, b_text = "\n".join(ma.prompts), "\n".join(mb.prompts)
        self.assertIn("PRIVATE_MERCHANT_196", a_text)
        self.assertNotIn("PRIVATE_GUARD_278", a_text)
        self.assertIn("PRIVATE_GUARD_278", b_text)
        self.assertNotIn("PRIVATE_MERCHANT_196", b_text)
        self.assertNotIn("DIRECTOR_ONLY_512", a_text+b_text)
        self.assertIn(OFFER["speech"], b_text)

    def test_group_native_contract(self):
        import numpy as np
        from concordia.language_model.no_language_model import NoLanguageModel
        class FixtureModel(NoLanguageModel):
            def sample_text(self, prompt, **kwargs):
                if "EDWARD_DIALOGUE_JSON" in prompt:
                    return '{"action":"oppose","speech":"Нужны другие условия.","proposal_turn":1}'
                return "Consider a previously observed proposal."
        context = dialogue_context({
            "meeting": "integration-test-meeting", "actor": B, "turn": 2, "revision": 8,
            "status": "open", "own_context": {"id": B}, "participants": [{"id": A},{"id": B}],
            "transcript": [{"turn": 1, "kind": "agent_group_propose", "actor": A, "speech": "Plan"}],
            "allowed_actions": ["support","oppose","abstain"]
        }, B, "group", [A,B])
        result = propose_dialogue(context, model=FixtureModel(),
                                  embedder=lambda _: np.array([1.0,0.0]), scope="synthetic")
        self.assertEqual(result["proposal"]["action"], "oppose")


if __name__ == "__main__":
    unittest.main()
