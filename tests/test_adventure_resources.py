"""Original Adventure clock + original StockFlowLedger integration tests."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

from integrations.adventure_resources import ResourceBinding

native = importlib.util.find_spec("concordia") is not None
if os.getenv("EDWARD_REQUIRE_NATIVE_CONCORDIA") == "1" and not native:
    raise RuntimeError("Native dependency missing")


class ScopeTests(unittest.TestCase):
    def test_canon_disabled(self):
        with self.assertRaises(ValueError):
            ResourceBinding(None, scope="canonical")


@unittest.skipUnless(native, "Native dependencies run in dedicated CI")
class NativeResourceTests(unittest.TestCase):
    def world(self):
        from examples.adventure.world_ledger import WorldLedger
        return WorldLedger(premise="Diagnostic only", player_name="Test traveler",
                           starting_location_name="Test mill",
                           starting_exits={"east":"Test village"})

    def test_delayed_shipment_clock_and_restore(self):
        from concordia.contrib.components.game_master.stock_flow_ledger import Link, Recipe
        world = self.world()
        binding = ResourceBinding(world, scope="synthetic", minutes_per_tick=60)
        try:
            ledger = binding.ledger
            ledger.deposit("mill","grain",10)
            binding.apply_resolved({"kind":"produce","holder":"mill",
                "recipe":Recipe("grind",{"grain":2},{"flour":1}),"batches":4,"evidence":"fixture:grind"})
            ledger.add_link(Link("road","mill","village","flour",capacity=3,latency=2))
            self.assertEqual(binding.apply_resolved({"kind":"ship","link":"road",
                       "amount":4,"evidence":"fixture:load"}),3)
            self.assertEqual(ledger.stock("mill","flour"),1)
            self.assertEqual(ledger.in_transit("flour"),3)
            world.advance_clock(59)
            self.assertEqual(ledger.tick,0)
            world.advance_clock(1)
            self.assertEqual(ledger.tick,1)
            self.assertEqual(ledger.stock("village","flour"),0)
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/"checkpoint.json"
                binding.save(path)
                packet = json.loads(path.read_text(encoding="utf-8"))
            other = ResourceBinding.restore(self.world(), packet, scope="synthetic")
            try:
                self.assertEqual(other.ledger.in_transit("flour"),3)
                self.assertEqual(other.world.clock_minutes,540)
                other.world.advance_clock(59)
                self.assertEqual(other.ledger.stock("village","flour"),0)
                other.world.advance_clock(1)
                self.assertEqual(other.ledger.stock("village","flour"),3)
                self.assertEqual(other.ledger.in_transit("flour"),0)
                self.assertTrue(other.ledger.is_conserved())
                self.assertEqual(ledger.stock("village","flour"),0)
                self.assertEqual(ledger.in_transit("flour"),3)
                world.advance_clock(60)
                self.assertEqual(ledger.stock("village","flour"),3)
                self.assertTrue(ledger.is_conserved())
            finally:
                other.close()
        finally:
            binding.close()

    def test_no_overdraft_or_implicit_model_effect(self):
        from concordia.contrib.components.game_master.stock_flow_ledger import InsufficientStockError
        world = self.world()
        bound = ResourceBinding(world, scope="synthetic")
        try:
            bound.ledger.deposit("a","coins",5)
            effect = {"kind":"transfer","source":"a","target":"b","resource":"coins",
                      "amount":6,"evidence":"fixture:transfer"}
            with self.assertRaises(InsufficientStockError):
                bound.apply_resolved(effect)
            for invalid in (-1, float("nan"), float("inf"), True):
                with self.assertRaises(ValueError):
                    bound.apply_resolved(effect | {"amount":invalid})
            with self.assertRaises(ValueError):
                bound.apply_resolved(effect | {"amount":2,"evidence":""})
            world.apply_delta({"advance_minutes":5,"add_inventory":["gold coins"]},
                              acting_entity=world.player_name,
                              narrative_event="The model describes an alleged payment.")
            self.assertEqual(bound.ledger.stock("a","coins"),5)
            self.assertEqual(bound.ledger.stock("b","coins"),0)
            self.assertEqual(bound.apply_resolved(effect | {"amount":2}),2)
            self.assertEqual(bound.ledger.stock("b","coins"),2)
            self.assertTrue(bound.ledger.is_conserved())
        finally:
            bound.close()

    def test_real_adventure_human_input_and_resource_clock(self):
        from examples.adventure import adventure_prefab, runner, story_state
        from concordia.components.agent.human_act_component import HumanActComponent
        from concordia.contrib.components.game_master.stock_flow_ledger import Link
        root = Path(__file__).resolve().parents[1]
        bible = story_state.WorldBible.from_json_path(
            str(root/"fixtures"/"adventure"/"frontier_station.json"))
        actions = ["Look at the ferry gate.", "Ask the guard about the crossing."]
        received = []
        def reader(req):
            if len(received) >= len(actions):
                raise AssertionError("Unexpected additional player action request")
            self.assertEqual(req.entity_name,"Diagnostic traveler")
            received.append(req)
            return actions[len(received)-1]
        sim = adventure_prefab.AdventureSimulation(
            model=runner.RichLocalMockModel(), player_name="Diagnostic traveler",
            player_act_component=HumanActComponent(input_reader=reader),
            enable_async_npc_plan=False, max_hot_npcs=2,max_warm_npcs=1,bible=bible)
        bound = ResourceBinding(sim.ledger, scope="synthetic",minutes_per_tick=1)
        try:
            bound.ledger.deposit("mill","flour",5)
            bound.ledger.add_link(Link("road","mill","village","flour",capacity=2,latency=5))
            bound.apply_resolved({"kind":"ship","link":"road","amount":2,
                                  "evidence":"fixture:load"})
            sim.play(max_steps=2,verbose=False)
            self.assertEqual(len(received),2)
            self.assertEqual(sim.player_steps_completed,2)
            self.assertEqual(bound.ledger.tick,sim.ledger.clock_minutes-bound.epoch)
            self.assertEqual(bound.ledger.stock("village","flour"),2)
            self.assertTrue(bound.ledger.is_conserved())
            # This tests the exact human action boundary, not semantic GM agency.
            self.assertTrue(bound.snapshot()["world"]["narrative_log"])
        finally:
            bound.close()
            sim.stop()
