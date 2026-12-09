"""Test upstream world components without importing legacy DB or engine code."""
import importlib.util
import json
import os
import unittest

from integrations.native_world import GM, build_world, transfer, view_state

A = "integration-test-merchant"
B = "integration-test-guard"

def arguments():
    return dict(scope="synthetic", actors={A:"Trade food",B:"Protect the road"},
                locations={"market":"A market", "gate":"A guarded gate"},
                positions={A:"market",B:"gate"},start_time="0842-10-28 08:00",
                facts={"weather":"rain","road":"open"},
                resources={A:{"coins":10,"food":5},B:{"coins":2,"food":1}})

class ContractTests(unittest.TestCase):
    def test_live_disabled(self):
        args = arguments()
        args["scope"] = "canonical"
        with self.assertRaises(ValueError):
            build_world(model=None, embedder=None, **args)

native = importlib.util.find_spec("concordia") is not None
if os.getenv("EDWARD_REQUIRE_NATIVE_CONCORDIA") == "1" and not native:
    raise RuntimeError("Native Concordia required")

@unittest.skipUnless(native, "Native dependency installed in external-engine job")
class NativeWorldTests(unittest.TestCase):
    def build(self, **kw):
        import numpy as np
        from concordia.language_model.no_language_model import NoLanguageModel
        args = arguments() | kw
        return build_world(model=NoLanguageModel(), embedder=lambda _: np.array([1.,0.]), **args)

    def test_native_world_and_resource_conservation(self):
        from concordia.prefabs.simulation.generic import Simulation
        from concordia.components.game_master.inventory import Inventory
        from concordia.components.game_master.world_state import WorldState, Locations, GenerativeClock
        sim = self.build()
        self.assertIsInstance(sim, Simulation)
        gm = sim.get_game_masters()[0]
        self.assertIsInstance(gm.get_component("resources"), Inventory)
        self.assertIsInstance(gm.get_component("world_state"), WorldState)
        self.assertIsInstance(gm.get_component("locations"), Locations)
        self.assertIsInstance(gm.get_component("generative_clock"), GenerativeClock)
        self.assertEqual(view_state(sim)["positions"], arguments()["positions"])
        self.assertEqual(view_state(sim)["facts"], arguments()["facts"])
        transfer(sim, sender=A, recipient=B, item="coins", quantity=3)
        self.assertEqual(view_state(sim)["resources"][A]["coins"],7)
        self.assertEqual(view_state(sim)["resources"][B]["coins"],5)
        before = view_state(sim)
        for amount in (8,0,-1,1.5):
            with self.assertRaises(ValueError):
                transfer(sim, sender=A, recipient=B, item="coins", quantity=amount)
        self.assertEqual(view_state(sim),before)

    def test_native_checkpoint_and_restore(self):
        sim = self.build()
        transfer(sim,sender=A,recipient=B,item="food",quantity=2)
        sim.set_component_dynamic_state(GM,"generative_clock","time","0842-10-28 09:00")
        sim.set_component_dynamic_state(GM,"locations","entity_locations",{A:"gate",B:"gate"})
        sim.set_component_dynamic_state(GM,"world_state","state",{"road":"closed"})
        expected = view_state(sim)
        checkpoint = json.loads(json.dumps(sim.make_checkpoint_data(), allow_nan=False))
        other = self.build()
        other.load_from_checkpoint(checkpoint)
        self.assertEqual(view_state(other), expected)
        transfer(other,sender=A,recipient=B,item="coins",quantity=1)
        self.assertEqual(view_state(sim), expected)
        third = self.build()
        third.load_from_checkpoint(checkpoint)
        self.assertEqual(view_state(third), expected)

    def test_native_simultaneous_config(self):
        sim = self.build(simultaneous=True)
        self.assertEqual(sim.make_checkpoint_data()["engine"]["name"],"Simultaneous")
