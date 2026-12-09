"""Smoke-test the real Concordia prefab with an explicitly fake model."""
import json
import unittest

from core.agents import decision_context
from core.context import ContextError
from integrations.concordia_provider import propose


def synthetic_context():
    actor = "integration-test-steward"
    own = {"actor": actor, "revision": 0, "goal": "Keep the household fed",
           "allowed_intents": ["observe", "prepare"], "memory": {"m1": "The stores are low."},
           "known_claims": [], "speech_mode": "speech"}
    return decision_context(actor, own, [{"observer": actor, "text": "The granary is quiet."}], [])


class ContractTests(unittest.TestCase):
    def test_live_disabled(self):
        with self.assertRaises(ContextError):
            propose(synthetic_context(), model=None, embedder=None, scope="live")


class NativeConcordiaTests(unittest.TestCase):
    def test_real_prefab_to_edward_validator(self):
        import numpy as np
        from concordia.language_model.no_language_model import NoLanguageModel

        class FixtureModel(NoLanguageModel):
            def sample_text(self, prompt, **kwargs):
                if "EDWARD_INTENTION_JSON" in prompt:
                    return json.dumps({"action": "prepare", "intent": "Проверить запасы",
                                       "reason": "Память о нехватке еды", "memory_keys": ["m1"],
                                       "claim_ids": []}, ensure_ascii=False)
                return "The steward remembers the household needs."

        result = propose(synthetic_context(), model=FixtureModel(),
                         embedder=lambda _: np.array([1.0, 0.0]), scope="synthetic")
        self.assertEqual(result["proposal"]["action"], "prepare")
        self.assertEqual(result["revision"], 0)

if __name__ == "__main__":
    unittest.main()
