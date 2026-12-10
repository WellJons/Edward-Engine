"""Actual Adventure NPC, Island components, native roster and checkpoint."""
import importlib.util
import json
import os
from pathlib import Path
import unittest

from integrations.adventure_emotions import make_emotional_adventure,EMOTIONAL_KEYS

native=importlib.util.find_spec("concordia") is not None
if os.getenv("EDWARD_REQUIRE_NATIVE_CONCORDIA")=="1" and not native:
    raise RuntimeError("Native Concordia required")


class ScopeTests(unittest.TestCase):
    def test_canon_disabled(self):
        with self.assertRaises(ValueError):
            make_emotional_adventure(model=None,player_act_component=None,bible=None,scope="canonical")


@unittest.skipUnless(native,"Native Concordia dependency in dedicated CI")
class EmotionalNpcTests(unittest.TestCase):
    def factory(self,actions=None):
        from examples.adventure import runner,story_state
        from concordia.components.agent.human_act_component import HumanActComponent
        class Model(runner.RichLocalMockModel):
            def __init__(self):
                super().__init__()
                self.emotion_prompts=[]
            def sample_text(self,prompt,**kwargs):
                if "what salient emotions" in prompt:
                    self.emotion_prompts.append(prompt)
                    if "Given Tarin's" in prompt:
                        return "I am feeling worried about the unpaid workers."
                    if "Given Mera's" in prompt:
                        return "I am feeling apprehensive about another accident."
                    return "I am feeling cautious."
                if "how do they outwardly express this?" in prompt:
                    return "Their jaw tightens. They speak quietly and grip the railing."
                if "Extract the key details for the following expression modalities" in prompt:
                    return json.dumps({"facial_expression":"tight jaw","prosody":"quiet",
                        "posture":"steady","gestures":"grips railing","other_cues":"none"})
                if "Update your working memory" in prompt:
                    return "I remember my own obligations; I am uncertain about the next crossing."
                if "EDWARD_EMOTIONAL_TEST" in prompt:
                    return "I listen and inspect the gate."
                return super().sample_text(prompt,**kwargs)
        model=Model()
        root=Path(__file__).resolve().parents[1]
        bible=story_state.WorldBible.from_json_path(
            str(root/"fixtures"/"adventure"/"frontier_station.json"))
        def read(_):
            if not actions:
                raise AssertionError("Unexpected human input")
            return actions.pop(0)
        sim=make_emotional_adventure(model=model,
            player_act_component=HumanActComponent(input_reader=read),bible=bible,scope="synthetic")
        return sim,model

    def test_native_emotional_state_survives_cold_and_full_checkpoint(self):
        from examples.adventure import roster_manager,world_ledger
        from concordia.typing.entity import free_action_spec
        sim,model=self.factory()
        other=None
        try:
            a=sim.roster.get_live_entity("Tarin")
            b=sim.roster.get_live_entity("Mera")
            self.assertIsNotNone(a)
            self.assertIsNotNone(b)
            roster_manager.add_memory_direct(a,"PRIVATE_TARIN_301")
            roster_manager.add_memory_direct(b,"PRIVATE_MERA_702")
            spec=free_action_spec(call_to_action="EDWARD_EMOTIONAL_TEST: What does {name} do?",
                                  tag="diagnostic")
            for agent in (a,b):
                agent.observe("The damaged ferry is still closed.")
                agent.act(spec)
            astate=a.get_component("EmotionalExperience").get_state()
            bstate=b.get_component("EmotionalExperience").get_state()
            self.assertIn("unpaid workers",astate["_current_experience"])
            self.assertIn("accident",bstate["_current_experience"])
            self.assertEqual(a.get_component("EmotionalExpression").get_expression_modalities()["prosody"],"quiet")
            self.assertTrue(a.get_component("WorkingMemory").get_narrative())
            self.assertIn("unpaid workers",str(roster_manager.extract_entity_memories(a)))
            self.assertNotIn("PRIVATE_MERA_702",str(roster_manager.extract_entity_memories(a)))
            self.assertNotIn("PRIVATE_TARIN_301",str(roster_manager.extract_entity_memories(b)))
            self.assertTrue(any("Given Tarin's" in p for p in model.emotion_prompts))
            for p in model.emotion_prompts:
                if "Given Tarin's" in p: self.assertNotIn("PRIVATE_MERA_702",p)
                if "Given Mera's" in p: self.assertNotIn("PRIVATE_TARIN_301",p)
            # Original roster hibernation and rehydration must construct the
            # same extras, rather than losing personality in the cold tier.
            saved={k:json.loads(json.dumps(a.get_component(k).get_state()))
                   for k in EMOTIONAL_KEYS}
            sim.roster.hibernate_to_cold("Tarin")
            self.assertIsNone(sim.roster.get_live_entity("Tarin"))
            a=sim.roster.rehydrate_from_cold("Tarin",target_tier=world_ledger.NpcTier.HOT)
            for k,value in saved.items():
                self.assertEqual(json.loads(json.dumps(a.get_component(k).get_state())),value,k)
            self.assertIn("PRIVATE_TARIN_301",str(roster_manager.extract_entity_memories(a)))
            checkpoint=json.loads(json.dumps(sim.make_checkpoint_data(),allow_nan=False))
            other,_=self.factory()
            other.load_from_checkpoint(checkpoint)
            ra=other.roster.get_live_entity("Tarin")
            rb=other.roster.get_live_entity("Mera")
            for k,value in saved.items():
                self.assertEqual(json.loads(json.dumps(ra.get_component(k).get_state())),value,k)
            self.assertEqual(rb.get_component("EmotionalExperience").get_state(),bstate)
            ra.get_component("EmotionalExperience").reset_history()
            self.assertEqual(a.get_component("EmotionalExperience").get_state(),astate)
        finally:
            if other: other.stop()
            sim.stop()

    def test_actual_native_play_with_emotional_npcs_and_human_input(self):
        actions=["Look at the gate.","Ask Tarin about the repairs."]
        sim,model=self.factory(actions)
        try:
            sim.play(max_steps=2,verbose=False)
            self.assertEqual(sim.player_steps_completed,2)
            self.assertEqual(actions,[])
            self.assertTrue(model.emotion_prompts)
            self.assertTrue(any(n.get_component("EmotionalExperience").get_state()["_current_experience"]
                                for n in sim.roster.all_live_entities()))
            # Emotional components are NPC-only, not a second controller for Ed.
            self.assertFalse(any(k in sim.player_entity.get_all_context_components()
                                 for k in EMOTIONAL_KEYS))
        finally:
            sim.stop()
