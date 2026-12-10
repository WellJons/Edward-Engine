"""Opt-in patched native Adventure: individual knowledge, native memory."""
import importlib.util
import json
import os
from pathlib import Path
import unittest

native=importlib.util.find_spec("concordia") is not None
patched=os.getenv("EDWARD_REQUIRE_DIRECTED_OBSERVATIONS")=="1"
if patched and not native:
    raise RuntimeError("Patched native Concordia required")

@unittest.skipUnless(patched,"Dedicated patched native CI")
class DirectedObservationTests(unittest.TestCase):
    def factory(self,actions=None):
        from examples.adventure import runner,story_state
        from concordia.components.agent.human_act_component import HumanActComponent
        from integrations.adventure_emotions import make_emotional_adventure
        root=Path(__file__).resolve().parents[1]
        bible=story_state.WorldBible.from_json_path(str(root/"fixtures"/"adventure"/"frontier_station.json"))
        def read(_):
            if not actions: raise AssertionError("Unexpected player input")
            return actions.pop(0)
        return make_emotional_adventure(model=runner.RichLocalMockModel(),
            player_act_component=HumanActComponent(input_reader=read),bible=bible,scope="synthetic")

    def test_native_rumor_delivery_and_council_memory_restore(self):
        from examples.adventure import roster_manager,world_ledger,adventure_specific_components as parts
        from integrations.adventure_transport import NoticeBinding,Channel
        sim=self.factory()
        notice=other=fresh=None
        marker="PRIVATE_DISTANT_REPORT_923"
        action="PRIVATE_PLAYER_ACTION_617"
        sender="integration-test-scribe"
        recipient="integration-test-tarin"
        try:
            world=sim.ledger
            self.assertEqual(world.to_dict()["knowledge_policy"],"directed-observation-v1")
            a=sim.roster.get_live_entity("Tarin")
            b=sim.roster.get_live_entity("Mera")
            oren=sim.roster.get_live_entity("Oren")
            self.assertIsNotNone(oren)
            self.assertNotEqual(world.get_npc("Oren").location_id,world.player_location_id)
            world.record_rumor(marker,source="Distant scribe")
            self.assertIn(marker,str(world.get_rumors()))
            self.assertNotIn(marker,str(world.bus.history("world.rumors")))
            self.assertNotIn(marker,str(sim.observation_queue.get_all()))
            self.assertNotIn(marker,world.build_scene_context())
            for agent in (a,b,oren,sim.player_entity):
                self.assertNotIn(marker,str(agent.get_component("Rumors").get_state()))
                self.assertNotIn(marker,str(roster_manager.extract_entity_memories(agent)))
                self.assertNotIn("world.rumors",sim.topic_obs.access(agent.name))
            world.bus.publish("world.rumors","UNAUTHORIZED_BROADCAST_741",source="Test")
            for agent in (a,b,oren,sim.player_entity):
                self.assertNotIn("UNAUTHORIZED_BROADCAST_741",str(agent.get_component("Rumors").get_state()))
            self.assertNotIn("UNAUTHORIZED_BROADCAST_741",str(sim.observation_queue.get_all()))
            annex=world.ensure_stub_location("River Station Annex")
            self.assertEqual(annex,world.player_location_id+"_annex")
            world.record_scene_event(annex,"ADJACENT_PREFIX_747",source="Test")
            self.assertNotIn("ADJACENT_PREFIX_747",str(sim.observation_queue.get_all()))
            world.record_scene_event(world.player_location_id,"ACTUAL_LOCAL_379",source="Test")
            self.assertIn("ACTUAL_LOCAL_379",str(sim.observation_queue.get_all().get("Tarin",[])))
            self.assertNotIn("ACTUAL_LOCAL_379",str(sim.observation_queue.get_all().get("Oren",[])))
            world.record_player_action(action)
            council=oren.get_component(parts.DEFAULT_NPC_SUBMIND_COUNCIL_COMPONENT_KEY)
            self.assertNotIn(action,str(council._extract_deliberation_context(None)))
            sim.roster.hibernate_to_cold("Oren")
            world.record_scene_event(world.get_npc("Oren").location_id,"AFTER_HIBERNATION_456",
                source="Other actor",record_in_narrative_log=False)
            oren=sim.roster.rehydrate_from_cold("Oren",target_tier=world_ledger.NpcTier.WARM)
            self.assertNotIn("AFTER_HIBERNATION_456",str(roster_manager.extract_entity_memories(oren)))
            notice=NoticeBinding(world,[Channel(sender,recipient,30)],scope="synthetic",
                simulation=sim,recipient_entities={recipient:"Tarin"})
            notice.send(sender=sender,recipient=recipient,claim=marker,evidence="fixture:event")
            world.advance_clock(29)
            self.assertNotIn(marker,str(sim.observation_queue.get_all()))
            world.advance_clock(1)
            from concordia.components.game_master import make_observation
            from concordia.typing import entity
            comp=sim.game_master.get_component(make_observation.DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY)
            spec=entity.ActionSpec(call_to_action=make_observation.DEFAULT_CALL_TO_MAKE_OBSERVATION.format(name="Tarin"),
                output_type=entity.OutputType.MAKE_OBSERVATION,tag="diagnostic")
            a.observe(comp.pre_act(spec))
            self.assertIn(marker,str(roster_manager.extract_entity_memories(a)))
            self.assertNotIn(marker,str(roster_manager.extract_entity_memories(b)))
            self.assertNotIn(marker,str(roster_manager.extract_entity_memories(sim.player_entity)))
            a.observe(world.player_name+": I ask about the ferry.")
            ca=a.get_component(parts.DEFAULT_NPC_SUBMIND_COUNCIL_COMPONENT_KEY)
            self.assertEqual(ca._extract_deliberation_context(None)[1],"I ask about the ferry.")
            self.assertNotIn(action,str(ca._extract_deliberation_context(None)))
            checkpoint=json.loads(json.dumps(sim.make_checkpoint_data(),allow_nan=False))
            fresh=self.factory()
            fresh.load_from_checkpoint(checkpoint)
            other=NoticeBinding.restore(fresh.ledger,notice.snapshot(),scope="synthetic",simulation=fresh)
            self.assertIn(marker,str(roster_manager.extract_entity_memories(fresh.roster.get_live_entity("Tarin"))))
            self.assertNotIn(marker,str(roster_manager.extract_entity_memories(fresh.roster.get_live_entity("Mera"))))
            self.assertNotIn(marker,str(fresh.observation_queue.get_all()))
            fresh.ledger.record_rumor("NEW_DISTANT_983")
            self.assertNotIn("NEW_DISTANT_983",str(fresh.observation_queue.get_all()))
            legacy=world.to_dict()
            legacy.pop("knowledge_policy")
            with self.assertRaises(ValueError):
                fresh.ledger.load_dict(legacy)
        finally:
            if other: other.close()
            if fresh: fresh.stop()
            if notice: notice.close()
            sim.stop()

    def test_native_play_after_private_rumor(self):
        actions=["Look at the ferry gate.","Ask Tarin about the repairs."]
        sim=self.factory(actions)
        try:
            sim.ledger.record_rumor("UNDELIVERED_TEST_123",source="Distant scribe")
            sim.play(max_steps=2,verbose=False)
            self.assertEqual(sim.player_steps_completed,2)
            self.assertEqual(actions,[])
            from examples.adventure import roster_manager
            for actor in [sim.player_entity,*sim.roster.all_live_entities()]:
                self.assertNotIn("UNDELIVERED_TEST_123",str(roster_manager.extract_entity_memories(actor)))
        finally:
            sim.stop()
