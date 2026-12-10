"""Native transport -> native MakeObservation -> actual NPC memory."""
import importlib.util
import os
import unittest

from integrations.adventure_transport import Channel,NoticeBinding

native=importlib.util.find_spec("concordia") is not None
if os.getenv("EDWARD_REQUIRE_NATIVE_CONCORDIA")=="1" and not native:
    raise RuntimeError("Native Concordia required")
S="integration-test-scribe"
R="integration-test-recipient"


@unittest.skipUnless(native,"Native Concordia dependency in dedicated CI")
class NativeObservationTests(unittest.TestCase):
    def test_arrival_enters_only_target_npc_memory(self):
        from examples.adventure import adventure_prefab,runner,story_state,roster_manager
        from concordia.components.agent.human_act_component import HumanActComponent
        from concordia.components.game_master import make_observation
        from concordia.typing import entity
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        bible=story_state.WorldBible.from_json_path(
            str(root/"fixtures"/"adventure"/"frontier_station.json"))
        sim=adventure_prefab.AdventureSimulation(
            model=runner.RichLocalMockModel(),player_name="Diagnostic traveler",
            player_act_component=HumanActComponent(input_reader=lambda _: "Look."),
            enable_async_npc_plan=False,max_hot_npcs=2,max_warm_npcs=1,bible=bible)
        bound=None
        try:
            a=sim.roster.get_live_entity("Tarin")
            b=sim.roster.get_live_entity("Mera")
            self.assertIsNotNone(a)
            self.assertIsNotNone(b)
            with self.assertRaises(ValueError):
                NoticeBinding(sim.ledger,[Channel(S,R,30)],scope="synthetic",
                    simulation=sim,recipient_entities={R:"all"})
            bound=NoticeBinding(sim.ledger,[Channel(S,R,30)],scope="synthetic",
                    simulation=sim,recipient_entities={R:"Tarin"})
            bound.send(sender=S,recipient=R,claim="PRIVATE_NOTICE_432",evidence="fixture:event")
            sim.ledger.advance_clock(29)
            self.assertNotIn("PRIVATE_NOTICE_432",str(sim.observation_queue.get_all()))
            sim.ledger.advance_clock(1)
            queued=sim.observation_queue.get_all()
            self.assertEqual(sum("PRIVATE_NOTICE_432" in x for x in queued["Tarin"]),1)
            self.assertNotIn("PRIVATE_NOTICE_432",str(queued.get("Mera",[])))
            self.assertNotIn("PRIVATE_NOTICE_432",str(queued.get(sim.ledger.player_name,[])))
            comp=sim.game_master.get_component(make_observation.DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY)
            # Original GM observation method and original agent observation.
            spec=entity.ActionSpec(
                call_to_action=make_observation.DEFAULT_CALL_TO_MAKE_OBSERVATION.format(name="Tarin"),
                output_type=entity.OutputType.MAKE_OBSERVATION,tag="diagnostic")
            observation=comp.pre_act(spec)
            self.assertIn("PRIVATE_NOTICE_432",observation)
            a.observe(observation)
            self.assertIn("PRIVATE_NOTICE_432",str(roster_manager.extract_entity_memories(a)))
            self.assertNotIn("PRIVATE_NOTICE_432",str(roster_manager.extract_entity_memories(b)))
            self.assertNotIn("PRIVATE_NOTICE_432",str(roster_manager.extract_entity_memories(sim.player_entity)))
            self.assertNotIn("PRIVATE_NOTICE_432",str(sim.observation_queue.get_all()))
        finally:
            if bound: bound.close()
            sim.stop()
