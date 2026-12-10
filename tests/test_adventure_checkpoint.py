"""Native full local checkpoint + macro + stock + pending notices."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

from integrations.adventure_checkpoint import capture,restore,save
from integrations.adventure_macro import MacroBinding
from integrations.adventure_resources import ResourceBinding
from integrations.adventure_routes import Route,RouteBinding,RouteViolation
from integrations.adventure_transport import Channel,NoticeBinding

native=importlib.util.find_spec("concordia") is not None
if os.getenv("EDWARD_REQUIRE_NATIVE_CONCORDIA")=="1" and not native:
    raise RuntimeError("Native Concordia required")
S="integration-test-market-scribe"
R="integration-test-town-merchant"


@unittest.skipUnless(native,"Native Concordia dependency in dedicated CI")
class NativeCheckpointTests(unittest.TestCase):
    def factory(self, actions=None):
        from examples.adventure import adventure_prefab,runner,story_state
        from concordia.components.agent.human_act_component import HumanActComponent
        root=Path(__file__).resolve().parents[1]
        bible=story_state.WorldBible.from_json_path(
            str(root/"fixtures"/"adventure"/"frontier_station.json"))
        def read(_):
            if actions is None or not actions:
                raise AssertionError("Unexpected human input")
            return actions.pop(0)
        return adventure_prefab.AdventureSimulation(
            model=runner.RichLocalMockModel(),player_name="Diagnostic traveler",
            player_act_component=HumanActComponent(input_reader=read),
            enable_async_npc_plan=False,max_hot_npcs=2,max_warm_npcs=1,bible=bible)

    def test_native_world_and_agents_restore_with_pending_effects(self):
        from concordia.contrib.components.game_master.stock_flow_ledger import Link
        actions=["Look at the ferry gate.","Ask the guard about the crossing."]
        sim=self.factory(actions)
        res=routes=notices=macro=None
        restored=None
        try:
            # Exercise the real original player/agent loop before installing
            # route guards (the guarded full play loop is not yet verified).
            sim.play(max_steps=2,verbose=False)
            self.assertEqual(sim.player_steps_completed,2)
            self.assertEqual(actions,[])
            world=sim.ledger
            # Register an existing authored graph edge, not a generated shortcut.
            origin=world.get_location("river_station")
            self.assertIn("watch_house",origin.exits.values())
            routes=RouteBinding(world,[Route("river_station","watch_house",15)],scope="synthetic")
            res=ResourceBinding(world,scope="synthetic",minutes_per_tick=60)
            notices=NoticeBinding(world,[Channel(S,R,120)],scope="synthetic",
                simulation=sim,recipient_entities={R:"Tarin"})
            macro=MacroBinding(world,scope="synthetic",minutes_per_cycle=60)
            res.ledger.deposit("fixture:mill","grain",5)
            res.ledger.add_link(Link("road","fixture:mill","fixture:town","grain",capacity=2,latency=2))
            res.apply_resolved({"kind":"ship","link":"road","amount":2,"evidence":"fixture:dispatch"})
            world.advance_clock(60)
            macro.sync()
            macro.public_market_report(notices,sender=S,recipient=R)
            routes.set_open("river_station","watch_house",False)
            saved_minute=world.clock_minutes
            saved_location=world.player_location_id
            saved_memories=sim.roster.collect_all_entity_memories(sim.player_entity)
            saved_roster=sim.roster.get_state()
            saved_queue=sim.observation_queue.get_all()
            checkpoint=capture(sim,resources=res,routes=routes,notices=notices,macro=macro,scope="synthetic")
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"checkpoint.json"
                save(path,checkpoint)
                packet=json.loads(path.read_text(encoding="utf-8"))
            restored=restore(packet,factory=self.factory,scope="synthetic")
            other,stock,guard,inbox,global_world=restored
            self.assertEqual(other.player_steps_completed,2)
            self.assertEqual(other.ledger.clock_minutes,saved_minute)
            self.assertEqual(other.ledger.player_location_id,saved_location)
            self.assertEqual(other.ledger.to_dict()["narrative_log"],world.to_dict()["narrative_log"])
            self.assertEqual(set(other.roster.get_state()["live_entity_states"]),
                             set(saved_roster["live_entity_states"]))
            self.assertEqual(other.roster.get_state()["archived_memories"],saved_roster["archived_memories"])
            from integrations.adventure_emotions import EMOTIONAL_KEYS
            for name,state in saved_roster["live_entity_states"].items():
                for key in EMOTIONAL_KEYS:
                    if key in state["context_components"]:
                        actual=other.roster.get_live_entity(name).get_component(key).get_state()
                        self.assertEqual(json.loads(json.dumps(actual)),
                            json.loads(json.dumps(state["context_components"][key])),key)
            self.assertEqual(other.roster.collect_all_entity_memories(other.player_entity),saved_memories)
            self.assertEqual(other.observation_queue.get_all(),saved_queue)
            self.assertFalse(guard.routes[("river_station","watch_house")].open)
            self.assertEqual(stock.ledger.in_transit("grain"),2)
            self.assertEqual(inbox.received(R),"")
            self.assertEqual(global_world.cycle,1)
            other.ledger.advance_clock(60)
            global_world.sync()
            self.assertEqual(stock.ledger.stock("fixture:town","grain"),2)
            self.assertEqual(inbox.received(R),"")
            other.ledger.advance_clock(60)
            global_world.sync()
            self.assertIn("prices",inbox.received(R))
            target_queue=other.observation_queue.get_all()
            marker="deep-time:fire_and_iron:econ.prices:"
            self.assertEqual(sum(marker in x for x in target_queue["Tarin"]),1)
            self.assertTrue(all(marker not in str(v) for n,v in target_queue.items() if n!="Tarin"))
            self.assertNotIn(marker,str(sim.observation_queue.get_all()))
            self.assertEqual(global_world.cycle,3)
            self.assertEqual(world.clock_minutes,saved_minute)
            self.assertEqual(res.ledger.in_transit("grain"),2)
            self.assertEqual(macro.cycle,1)
            self.assertEqual(notices.received(R),"")
            # Save again after actual delivery: preserve the unconsumed native
            # observation without generating a second delivery on restore.
            delivered=capture(other,resources=stock,routes=guard,notices=inbox,
                              macro=global_world,scope="synthetic")
            third=restore(delivered,factory=self.factory,scope="synthetic")
            try:
                self.assertEqual(third[0].observation_queue.get_all(),target_queue)
                third[0].ledger.advance_clock(1)
                self.assertEqual(sum(marker in x for x in third[0].observation_queue.get_all()["Tarin"]),1)
            finally:
                for binding in reversed(third[1:]): binding.close()
                third[0].stop()
            # An edited checkpoint must not even instantiate a replacement.
            packet["packet"]["minute"]+=1
            with self.assertRaises(ValueError):
                restore(packet,factory=lambda:self.fail("Factory called on corrupt checkpoint"),scope="synthetic")
        finally:
            if restored:
                other,stock,guard,inbox,global_world=restored
                global_world.close()
                inbox.close()
                guard.close()
                stock.close()
                other.stop()
            for binding in (macro,notices,routes,res):
                if binding is not None: binding.close()
            sim.stop()


@unittest.skipUnless(native,"Native Concordia dependency in dedicated CI")
class EmotionalCheckpointTests(NativeCheckpointTests):
    def factory(self,actions=None):
        import test_adventure_emotions
        return test_adventure_emotions.EmotionalNpcTests().factory(actions)[0]

    def test_native_world_and_agents_restore_with_pending_effects(self):
        super().test_native_world_and_agents_restore_with_pending_effects()

    def test_incompatible_plain_factory_cannot_silently_drop_emotions(self):
        sim=self.factory()
        world=sim.ledger
        res=routes=notices=macro=None
        try:
            routes=RouteBinding(world,[Route("river_station","watch_house",15)],scope="synthetic")
            res=ResourceBinding(world,scope="synthetic")
            notices=NoticeBinding(world,[Channel(S,R,120)],scope="synthetic")
            macro=MacroBinding(world,scope="synthetic",minutes_per_cycle=60)
            checkpoint=capture(sim,resources=res,routes=routes,notices=notices,macro=macro,scope="synthetic")
            with self.assertRaisesRegex(ValueError,"component layout mismatch"):
                restore(checkpoint,factory=super().factory,scope="synthetic")
        finally:
            for binding in (macro,notices,routes,res):
                if binding is not None: binding.close()
            sim.stop()
