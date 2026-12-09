"""Core contract and optional native Concordia integration tests."""
import importlib.util
import json
import os
import unittest

from core.agents import decision_context
from core.context import ContextError
from integrations.concordia_provider import propose
from integrations.concordia_batch import run_round


def synthetic_context(actor="integration-test-steward", memory="The stores are low.",
                      goal="Keep the household fed", revision=0):
    own = {"actor": actor, "revision": revision, "goal": goal,
           "allowed_intents": ["observe", "prepare"], "memory": {"m1": memory},
           "known_claims": [], "speech_mode": "speech"}
    return decision_context(actor, own, [{"observer": actor, "text": "The granary is quiet."}], [])


class ContractTests(unittest.TestCase):
    def test_live_disabled(self):
        with self.assertRaises(ContextError):
            propose(synthetic_context(), model=None, embedder=None, scope="live")

    def test_round_prevalidates_all_contexts(self):
        with self.assertRaises(ContextError):
            run_round([synthetic_context(), synthetic_context()], model_factory=None,
                      embedder_factory=None, scope="synthetic")
        with self.assertRaises(ContextError):
            run_round([synthetic_context(), synthetic_context("integration-test-guard", revision=1)],
                      model_factory=None, embedder_factory=None, scope="synthetic")

    def test_round_live_disabled(self):
        with self.assertRaises(ContextError):
            run_round([], model_factory=None, embedder_factory=None, scope="live")


native_available = importlib.util.find_spec("concordia") is not None
if os.getenv("EDWARD_REQUIRE_NATIVE_CONCORDIA") == "1" and not native_available:
    raise RuntimeError("Native Concordia is required in this job")


@unittest.skipUnless(native_available, "Native dependency installed in external-engine job")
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

    def test_independent_agents_and_memory_boundary(self):
        import numpy as np
        from concordia.language_model.no_language_model import NoLanguageModel

        actors = ["integration-test-steward", "integration-test-guard"]
        secrets = ["STEWARD_PRIVATE_BREAD_196", "GUARD_PRIVATE_OATH_278"]
        prompts = {a: [] for a in actors}

        class FixtureModel(NoLanguageModel):
            def __init__(self, actor):
                self.actor = actor
            def sample_text(self, prompt, **kwargs):
                prompts[self.actor].append(prompt)
                if "EDWARD_INTENTION_JSON" in prompt:
                    steward = self.actor == actors[0]
                    return json.dumps({"action": "prepare" if steward else "observe",
                                       "intent": "Пересчитать запасы" if steward else "Осмотреть проход",
                                       "reason": "Личная память", "memory_keys": ["m1"],
                                       "claim_ids": []}, ensure_ascii=False)
                return "Reflect on the established personal memories."

        def embedder_factory(actor):
            return lambda _: np.array([1.0, 0.0])

        result = run_round(
            [synthetic_context(actors[0], secrets[0], "Feed dependents"),
             synthetic_context(actors[1], secrets[1], "Protect an oath")],
            model_factory=FixtureModel, embedder_factory=embedder_factory, scope="synthetic")
        self.assertEqual([d["proposal"]["action"] for d in result["decisions"]], ["prepare", "observe"])
        for i, actor in enumerate(actors):
            text = "\n".join(prompts[actor])
            self.assertIn(secrets[i], text)
            self.assertNotIn(secrets[1-i], text)
        self.assertFalse(result["world_changed"])
        self.assertFalse(result["action_executed"])

    def test_reject_unlearned_claim(self):
        import numpy as np
        from concordia.language_model.no_language_model import NoLanguageModel

        class FixtureModel(NoLanguageModel):
            def sample_text(self, prompt, **kwargs):
                if "EDWARD_INTENTION_JSON" in prompt:
                    return json.dumps({"action": "observe", "intent": "Проверить слух",
                                       "reason": "Чужая тайна", "memory_keys": [],
                                       "claim_ids": ["unknown-secret"]}, ensure_ascii=False)
                return "Consider what is known."
        with self.assertRaises(ContextError):
            propose(synthetic_context(), model=FixtureModel(),
                    embedder=lambda _: np.array([1.0, 0.0]), scope="synthetic")


if __name__ == "__main__":
    unittest.main()
