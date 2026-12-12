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
    def test_personal_dialogue_reuses_associative_results_or_latest_private_observation(self):
        from types import SimpleNamespace
        from integrations.adventure_emotions import select_dialogue_memory,DIRECT_SPEECH_TAG,relevant_developments
        tag="[observation] "
        old=tag+DIRECT_SPEECH_TAG+" Mera says directly to you: I remember the oath."
        recent=tag+'Your local action resolved: {"address":{"recipient":"Mera","words":"I remember."}}'
        ignored="Director note: "+DIRECT_SPEECH_TAG+" Not an observed utterance."
        rows=[old,recent,ignored]
        memory=SimpleNamespace(scan=lambda f:[r for r in rows if f(r)])
        self.assertEqual(select_dialogue_memory(memory,tag,[old]),[old])
        self.assertEqual(select_dialogue_memory(memory,tag,[]),[recent])
        self.assertEqual(relevant_developments(memory,["ordinary cue"]),[])
        rows[:]=[ignored]
        self.assertEqual(select_dialogue_memory(memory,tag,[]),[])

    def test_canon_disabled(self):
        with self.assertRaises(ValueError):
            make_emotional_adventure(model=None,player_act_component=None,bible=None,scope="canonical")


@unittest.skipUnless(native,"Native Concordia dependency in dedicated CI")
class EmotionalNpcTests(unittest.TestCase):
    def factory(self,actions=None,*,embedder=None,batched_emotions=False,combined_npc_action=False):
        from examples.adventure import runner,story_state
        from concordia.components.agent.human_act_component import HumanActComponent
        class Model(runner.RichLocalMockModel):
            def __init__(self):
                super().__init__()
                self.emotion_prompts=[]
                self.action_prompts=[]
                self.batched_prompts=[]
                self.combined_prompts=[]
            def sample_text(self,prompt,**kwargs):
                if prompt.startswith("EDWARD_NPC_COMBINED_ACTION\n"):
                    self.combined_prompts.append(prompt)
                    return json.dumps({"action":"— Нет.","experience":"I am feeling cautious.","expression":"quiet voice",
                        "modalities":{"prosody":"quiet"},"working_memory":"I remember my obligation.",
                        "self_perception":"I am responsible for the workers."})
                if "Определи эмоциональную реакцию только этого персонажа" in prompt:
                    self.batched_prompts.append(prompt)
                    return json.dumps({"experience":"I am feeling cautious.","expression":"quiet voice",
                        "modalities":{"prosody":"quiet"},"working_memory":"I remember my obligation.",
                        "self_perception":"I am responsible for the workers."})
                if "what salient emotions" in prompt:
                    self.emotion_prompts.append(prompt)
                    if "SKY_RIFT_WITNESSED_871" in prompt:
                        if "Given Tarin's" in prompt:
                            return "I am feeling afraid for the workers; I must reconsider our defenses."
                        if "Given Mera's" in prompt:
                            return "I am feeling astonished and distrustful; I need to understand the threat."
                    if "TARIN_PROMISE_OLD" in prompt:
                        return "I am feeling protective because of my old promise."
                    if "MERA_BETRAYAL_OLD" in prompt:
                        return "I am feeling distrustful because of the past betrayal."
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
                    self.action_prompts.append(prompt)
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
            player_act_component=HumanActComponent(input_reader=read),bible=bible,scope="synthetic",embedder=embedder,batched_emotions=batched_emotions,combined_npc_action=combined_npc_action)
        return sim,model

    def test_combined_npc_action_preserves_private_state_and_short_reply(self):
        from concordia.typing.entity import free_action_spec
        from examples.adventure.roster_manager import extract_entity_memories
        sim,model=self.factory(combined_npc_action=True)
        other=None
        try:
            a=sim.roster.get_live_entity("Tarin")
            a.observe("The damaged ferry is still closed.")
            spec=free_action_spec(call_to_action="EDWARD_EMOTIONAL_TEST: What does {name} do?",tag="diagnostic")
            self.assertEqual(a.act(spec),"— Нет.")
            self.assertEqual(len(model.combined_prompts),1)
            self.assertFalse(model.batched_prompts or model.emotion_prompts or model.action_prompts)
            self.assertEqual(a.get_component("WorkingMemory").get_narrative(),"I remember my obligation.")
            self.assertEqual(a.get_component("EmotionalExpression").get_expression_modalities()["prosody"],"quiet")
            self.assertIn("[self reflection] I am responsible for the workers.",extract_entity_memories(a))
            other,restored=self.factory(combined_npc_action=True)
            other.load_from_checkpoint(json.loads(json.dumps(sim.make_checkpoint_data(),allow_nan=False)))
            a=other.roster.get_live_entity("Tarin")
            self.assertEqual(a.get_component("WorkingMemory").get_narrative(),"I remember my obligation.")
            a.observe("The ferry is still closed.")
            self.assertEqual(a.act(spec),"— Нет.")
            self.assertEqual(len(restored.combined_prompts),1)
            self.assertIn("I remember my obligation.",restored.combined_prompts[0])
        finally:
            if other:other.stop()
            sim.stop()

    def test_batched_npc_context_one_inference_and_restore(self):
        from concordia.typing.entity import free_action_spec
        sim,model=self.factory(batched_emotions=True)
        other=None
        try:
            a=sim.roster.get_live_entity("Tarin")
            a.observe("The damaged ferry is still closed.")
            spec=free_action_spec(call_to_action="EDWARD_EMOTIONAL_TEST: What does {name} do?",tag="diagnostic")
            a.act(spec)
            self.assertEqual(len(model.batched_prompts),1)
            self.assertFalse(model.emotion_prompts)
            self.assertTrue(model.action_prompts)
            self.assertEqual(a.get_component("WorkingMemory").get_narrative(),"I remember my obligation.")
            self.assertEqual(a.get_component("EmotionalExpression").get_expression_modalities()["prosody"],"quiet")
            saved={k:json.loads(json.dumps(a.get_component(k).get_state())) for k in EMOTIONAL_KEYS}
            other,restored_model=self.factory(batched_emotions=True)
            other.load_from_checkpoint(json.loads(json.dumps(sim.make_checkpoint_data(),allow_nan=False)))
            a=other.roster.get_live_entity("Tarin")
            for key,value in saved.items():
                self.assertEqual(json.loads(json.dumps(a.get_component(key).get_state())),value,key)
            a.observe("The ferry is still closed.")
            a.act(spec)
            self.assertEqual(len(restored_model.batched_prompts),1)
            self.assertIn("I remember my obligation.",restored_model.batched_prompts[0])
        finally:
            if other:other.stop()
            sim.stop()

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


    def test_old_personal_experience_reaches_emotion_and_action_after_restore(self):
        """Actual native vector retrieval with a controlled semantic fixture.

        The shared cue has different associations in each individual bank.
        The embedding fixture checks plumbing, not real-model semantics.
        """
        import numpy as np
        from concordia.components.agent.memory import DEFAULT_MEMORY_COMPONENT_KEY
        from concordia.typing.entity import free_action_spec
        from examples.adventure import roster_manager,world_ledger

        def embedding(text):
            low=text.lower()
            if any(word in low for word in ("silver clasp","winter oath","broken brooch")):
                return np.array([1.0,0.0,0.0])
            return np.array([0.0,1.0,0.0])

        sim,model=self.factory(embedder=embedding)
        other=None
        actors=("Tarin","Mera")
        old={"Tarin":"TARIN_PROMISE_OLD","Mera":"MERA_BETRAYAL_OLD"}
        emotion={"Tarin":"protective","Mera":"distrustful"}
        try:
            a=sim.roster.get_live_entity("Tarin")
            b=sim.roster.get_live_entity("Mera")
            a.observe("TARIN_PROMISE_OLD: At the winter oath I promised to protect the child with a silver clasp.")
            b.observe("MERA_BETRAYAL_OLD: A silver clasp reminds me of the trader who betrayed my trust at the winter oath.")
            for agent in (a,b):
                memory=agent.get_component(DEFAULT_MEMORY_COMPONENT_KEY)
                memory.extend([f"Ordinary unrelated work and weather note {i}" for i in range(160)])
                memory.update()
                self.assertNotIn(old[agent.name],str(memory.retrieve_recent(limit=24)))
            # The old source must persist even while the actor is cold,
            # through the original roster's own save and load path.
            for name in actors:
                sim.roster.hibernate_to_cold(name)
            checkpoint=json.loads(json.dumps(sim.make_checkpoint_data(),allow_nan=False))
            other,restored_model=self.factory(embedder=embedding)
            other.load_from_checkpoint(checkpoint)
            for name in actors:
                agent=other.roster.rehydrate_from_cold(name,target_tier=world_ledger.NpcTier.HOT)
                self.assertIsNotNone(agent)
                self.assertIn(old[name],str(roster_manager.extract_entity_memories(agent)))
                self.assertNotIn(old[next(n for n in actors if n!=name)],str(roster_manager.extract_entity_memories(agent)))
                agent.observe("I see a broken brooch on the child's coat.")
                memory=agent.get_component(DEFAULT_MEMORY_COMPONENT_KEY)
                self.assertNotIn(old[name],str(memory.retrieve_recent(limit=24)))
                spec=free_action_spec(call_to_action="EDWARD_EMOTIONAL_TEST: What does {name} do?",
                                      tag="diagnostic")
                restored_model.emotion_prompts.clear()
                restored_model.action_prompts.clear()
                agent.act(spec)
                self.assertTrue(restored_model.emotion_prompts)
                self.assertTrue(restored_model.action_prompts)
                for prompt in restored_model.emotion_prompts+restored_model.action_prompts:
                    self.assertIn(old[name],prompt)
                    self.assertNotIn(old[next(n for n in actors if n!=name)],prompt)
                self.assertIn(emotion[name],agent.get_component("EmotionalExperience").get_state()["_current_experience"])
        finally:
            if other: other.stop()
            sim.stop()


    def test_extraordinary_witness_memory_survives_unrelated_cues_and_restore(self):
        import numpy as np
        from concordia.typing import entity
        from concordia.components.game_master import make_observation
        from concordia.components.agent.memory import DEFAULT_MEMORY_COMPONENT_KEY
        from examples.adventure import roster_manager,world_ledger
        from integrations.adventure_emotions import queue_reviewed_turning_point,SALIENT_TAG
        from integrations.adventure_talemate_scene import _entry
        from core.turns import digest
        def embedding(text):
            return np.array([1.,0.]) if "SKY_RIFT_WITNESSED_871" in text else np.array([0.,1.])
        sim,model=self.factory(embedder=embedding)
        other=None
        try:
            w=sim.ledger
            loc=w.player_location_id
            # Synthetic reviewed observation, not a resolved canonical battle.
            source=w.append_narrative_entry(kind="scene_resolution",actor=w.player_name,
                text="SKY_RIFT_WITNESSED_871: A single light broke the fortified ridge.",
                location_id=loc)
            kw=dict(event_id=source["id"],source_hash=digest(_entry(source)),kind="extraordinary",
                scope="synthetic",evidence="fixture:directly saw the same impossible event")
            with self.assertRaises(ValueError):
                queue_reviewed_turning_point(sim,viewer="all",**kw)
            with self.assertRaises(ValueError):
                queue_reviewed_turning_point(sim,viewer="Tarin",**(kw|{"source_hash":"wrong"}))
            # Only the two confirmed local witnesses receive this observation.
            for name in ("Tarin","Mera"):
                receipt=queue_reviewed_turning_point(sim,viewer=name,**kw)
                self.assertEqual(receipt,queue_reviewed_turning_point(sim,viewer=name,**kw))
                self.assertEqual(sum(x.startswith(SALIENT_TAG) for x in
                    sim.observation_queue.get_all()[name]),1)
            self.assertNotIn("SKY_RIFT_WITNESSED_871",str(sim.observation_queue.get_all().get("Oren",[])))
            self.assertNotIn("SKY_RIFT_WITNESSED_871",str(sim.observation_queue.get_all().get(w.player_name,[])))
            comp=sim.game_master.get_component(make_observation.DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY)
            for name in ("Tarin","Mera"):
                npc=sim.roster.get_live_entity(name)
                spec=entity.ActionSpec(call_to_action=make_observation.DEFAULT_CALL_TO_MAKE_OBSERVATION.format(name=name),
                    output_type=entity.OutputType.MAKE_OBSERVATION,tag="diagnostic")
                npc.observe(comp.pre_act(spec))
                memory=npc.get_component(DEFAULT_MEMORY_COMPONENT_KEY)
                memory.extend([f"Unrelated everyday account {i}" for i in range(160)])
                memory.update()
                self.assertNotIn("SKY_RIFT_WITNESSED_871",str(memory.retrieve_recent(limit=24)))
                sim.roster.hibernate_to_cold(name)
            state=json.loads(json.dumps(sim.make_checkpoint_data(),allow_nan=False))
            other,restored=self.factory(embedder=embedding)
            other.load_from_checkpoint(state)
            for name,emotion in (("Tarin","afraid"),("Mera","astonished")):
                npc=other.roster.rehydrate_from_cold(name,target_tier=world_ledger.NpcTier.HOT)
                npc.observe("A routine account of today's grain inventory.")
                restored.emotion_prompts.clear()
                restored.action_prompts.clear()
                npc.act(entity.free_action_spec(call_to_action="EDWARD_EMOTIONAL_TEST: What does {name} do?",
                    tag="diagnostic"))
                self.assertTrue(restored.emotion_prompts and restored.action_prompts)
                for prompt in restored.emotion_prompts+restored.action_prompts:
                    self.assertIn("SKY_RIFT_WITNESSED_871",prompt)
                    self.assertIn("Own temperament and voice",prompt)
                    self.assertNotIn("fixture:directly saw",prompt)
                self.assertIn(emotion,npc.get_component("EmotionalExperience").get_state()["_current_experience"])
                self.assertEqual(queue_reviewed_turning_point(other,viewer=name,**kw)["source_id"],source["id"])
                self.assertFalse(any(x.startswith(SALIENT_TAG) for x in other.observation_queue.get_all().get(name,[])))
            self.assertNotIn("SKY_RIFT_WITNESSED_871",str(roster_manager.extract_entity_memories(other.player_entity)))
        finally:
            if other: other.stop()
            sim.stop()
