"""Native planning, including carrying a private plan across revisions."""
import importlib.util
import json
import os
import unittest

from core.agents import decision_context
from core.context import ContextError
from integrations.concordia_provider import propose_planned

def context(actor="integration-test-planner", revision=1):
    return decision_context(actor, {"actor": actor, "revision": revision,
        "goal": "Keep the household fed", "memory": {"m1": "The stores are low."},
        "known_claims": [], "speech_mode": "speech", "allowed_intents": ["prepare"]}, [], [])

native = importlib.util.find_spec("concordia") is not None
if os.getenv("EDWARD_REQUIRE_NATIVE_CONCORDIA") == "1" and not native:
    raise RuntimeError("Native Concordia required")

class ContractTests(unittest.TestCase):
    def test_live_disabled(self):
        with self.assertRaises(ContextError):
            propose_planned(context(), model=None, embedder=None, scope="live")

@unittest.skipUnless(native, "Native dependency installed in external-engine job")
class PlanningTests(unittest.TestCase):
    def test_native_plan_reuse_and_actor_boundary(self):
        import numpy as np
        from concordia.language_model.no_language_model import NoLanguageModel
        class Model(NoLanguageModel):
            def __init__(self):
                self.prompts = []
            def sample_text(self, prompt, **kwargs):
                self.prompts.append(prompt)
                if "EDWARD_INTENTION_JSON" in prompt:
                    return json.dumps({"action": "prepare", "intent": "Проверить припасы",
                        "reason": "Недостаток запасов", "memory_keys": ["m1"], "claim_ids": []},
                        ensure_ascii=False)
                if "step-by-step plan" in prompt:
                    return "PLAN_MARKER_721: inspect stores, then negotiate with suppliers."
                return "One week. Consider household needs."
        embed = lambda _: np.array([1.0, 0.0])
        first = propose_planned(context(), model=Model(), embedder=embed, scope="synthetic")
        self.assertIn("PLAN_MARKER_721", first["private_plan"]["packet"]["plan"])
        self.assertEqual(first["decision"]["proposal"]["action"], "prepare")
        model = Model()
        second = propose_planned(context(revision=2), model=model, embedder=embed,
                                  scope="synthetic", previous=first["private_plan"])
        self.assertIn("Current plan: PLAN_MARKER_721", "\n".join(model.prompts))
        self.assertFalse(second["world_changed"])
        with self.assertRaises(ContextError):
            propose_planned(context("integration-test-other", 2), model=Model(), embedder=embed,
                            scope="synthetic", previous=first["private_plan"])
        with self.assertRaises(ContextError):
            propose_planned(context(), model=Model(), embedder=embed,
                            scope="synthetic", previous=first["private_plan"])
