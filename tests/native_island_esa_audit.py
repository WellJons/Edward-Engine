"""Exercise the actual Island ESA prefab without its separately shipped population.

No copied decision logic, modern resident profiles, real LLM calls or canon.
The fixture model proves call wiring and state isolation, not emotional quality.
"""
import json
import unittest


class NativeIslandESA(unittest.TestCase):
    def test_native_emotional_memory_and_restore(self):
        import numpy as np
        from concordia.associative_memory.basic_associative_memory import AssociativeMemoryBank
        from concordia.language_model.no_language_model import NoLanguageModel
        from concordia.typing.entity import free_action_spec
        from examples.concordia_island.prefabs.esa_island_entity import ESAIslandEntity

        class FixtureModel(NoLanguageModel):
            def __init__(self, emotion):
                self.emotion = emotion
                self.prompts = []

            def sample_text(self, prompt, **kwargs):
                self.prompts.append(prompt)
                if "what salient emotions" in prompt:
                    return self.emotion
                if "EDWARD_ESA_ACTION" in prompt:
                    return "I will listen before deciding."
                return "I reflect on my current situation and my own memories."

        def make(name, marker, emotion):
            model = FixtureModel(emotion)
            bank = AssociativeMemoryBank(sentence_embedder=lambda _: np.array([1.0,0.0]))
            agent = ESAIslandEntity(params={
                "name": name, "home_place": "town_square",
                "personality": "Practical and protective.",
                "backstory": "A fictional diagnostic resident.",
                "formative_memories": [marker],
                "initial_observation": "The square is quiet.",
                "experience_sampling": False,
            }).build(model=model,memory_bank=bank)
            return agent,model,bank

        a,ma,ba = make("Test A","PRIVATE_CHILDHOOD_A_861",
                       "I am feeling worried about losing my home.")
        b,mb,bb = make("Test B","PRIVATE_CHILDHOOD_B_974",
                       "I am feeling relieved that the rain stopped.")
        spec = free_action_spec(call_to_action="EDWARD_ESA_ACTION: What does {name} do?",
                                tag="diagnostic")
        for agent in (a,b):
            agent.observe("Thursday, January 1st, 7:00 AM: The river rises.")
            agent.act(spec)
            for key in ("WorkingMemory","EmotionalExperience","EmotionalExpression","SelfPerception"):
                self.assertIsNotNone(agent.get_component(key))

        sa=a.get_component("EmotionalExperience").get_state()
        sb=b.get_component("EmotionalExperience").get_state()
        self.assertIn("worried",sa["_current_experience"])
        self.assertIn("relieved",sb["_current_experience"])
        self.assertTrue(sa["_emotion_history"])
        self.assertTrue(sb["_emotion_history"])
        self.assertIn("worried", "\n".join(ba.get_all_memories_as_text()))
        self.assertIn("relieved", "\n".join(bb.get_all_memories_as_text()))
        self.assertNotIn("PRIVATE_CHILDHOOD_B_974","\n".join(ba.get_all_memories_as_text()))
        self.assertNotIn("PRIVATE_CHILDHOOD_A_861","\n".join(bb.get_all_memories_as_text()))
        self.assertNotIn("PRIVATE_CHILDHOOD_B_974","\n".join(ma.prompts))
        self.assertNotIn("PRIVATE_CHILDHOOD_A_861","\n".join(mb.prompts))

        # State serialization of the actual emotional and working-memory
        # components; not a claim that the full city session restores.
        restored,_,_=make("Test A","PRIVATE_CHILDHOOD_A_861",
                          "I am feeling calm.")
        for key in ("EmotionalExperience","EmotionalExpression","WorkingMemory","SelfPerception"):
            source=a.get_component(key)
            state=json.loads(json.dumps(source.get_state(),allow_nan=False))
            target=restored.get_component(key)
            target.set_state(state)
            self.assertEqual(target.get_state(),source.get_state())
        self.assertEqual(restored.get_component("EmotionalExperience").get_state(),sa)
        a.get_component("EmotionalExperience").reset_history()
        self.assertEqual(restored.get_component("EmotionalExperience").get_state(),sa)


if __name__ == "__main__":
    unittest.main()
