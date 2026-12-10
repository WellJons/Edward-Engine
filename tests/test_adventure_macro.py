"""Original Deep Time full simulation and native checkpoint on local time."""
import importlib.util
import json
import os
import unittest

from integrations.adventure_macro import MacroBinding
from integrations.adventure_transport import Channel, NoticeBinding

native=importlib.util.find_spec("concordia") is not None
if os.getenv("EDWARD_REQUIRE_NATIVE_CONCORDIA")=="1" and not native:
    raise RuntimeError("Native Concordia required")
S="integration-test-market-scribe"
R="integration-test-town-merchant"
U="integration-test-unrelated"


class ScopeTests(unittest.TestCase):
    def test_canon_disabled(self):
        with self.assertRaises(ValueError):
            MacroBinding(None,minutes_per_cycle=60,scope="canonical")


@unittest.skipUnless(native,"Native Concordia dependency in dedicated CI")
class MacroTests(unittest.TestCase):
    def world(self):
        from examples.adventure.world_ledger import WorldLedger
        return WorldLedger(premise="Diagnostic only",player_name="Traveler",
                           starting_location_name="Station")

    def test_native_macro_elapsed_cycles_restore_and_delayed_market(self):
        world=self.world()
        macro=MacroBinding(world,minutes_per_cycle=60,scope="synthetic")
        notice=NoticeBinding(world,[Channel(S,R,30)],scope="synthetic")
        restored=None
        other_notice=None
        try:
            start=macro.director_state()
            world.advance_clock(59)
            self.assertEqual(macro.sync(),0)
            self.assertEqual(macro.cycle,0)
            world.advance_clock(1)
            self.assertEqual(macro.sync(),1)
            self.assertEqual(macro.sync(),0)
            self.assertEqual(macro.cycle,1)
            self.assertNotEqual(macro.director_state()["history"],start["history"])
            self.assertEqual(len(macro.director_state()["civilization"]["polities"]),3)
            macro.public_market_report(notice,sender=S,recipient=R)
            self.assertEqual(notice.received(R),"")
            world.advance_clock(15)
            self.assertEqual(macro.sync(),0)
            packet=json.loads(json.dumps({"world":world.to_dict(),
                "macro":macro.snapshot(),"notice":notice.snapshot()},allow_nan=False))
            fresh=self.world()
            fresh.load_dict(packet["world"])
            restored=MacroBinding.restore(fresh,packet["macro"],scope="synthetic")
            other_notice=NoticeBinding.restore(fresh,packet["notice"],scope="synthetic")
            self.assertEqual(restored.cycle,1)
            self.assertEqual(restored.director_state()["civilization"],
                             macro.director_state()["civilization"])
            fresh.advance_clock(14)
            self.assertEqual(other_notice.received(R),"")
            fresh.advance_clock(1)
            self.assertIn("prices",other_notice.received(R))
            self.assertIn("deep-time:fire_and_iron:econ.prices:",other_notice.received(R))
            self.assertEqual(other_notice.received(U),"")
            self.assertEqual(notice.received(R),"")
            # Two native macro cycles across a single large local time jump.
            fresh.advance_clock(90)
            self.assertEqual(restored.sync(),2)
            self.assertEqual(restored.cycle,3)
            self.assertEqual(macro.cycle,1)
            world.advance_clock(105)
            self.assertEqual(macro.sync(),2)
            self.assertEqual(macro.cycle,3)
            for key in ("civilization","market","history","moves"):
                self.assertEqual(json.dumps(restored.director_state()[key],sort_keys=True),
                                 json.dumps(macro.director_state()[key],sort_keys=True),key)
            self.assertEqual(other_notice.received(R),notice.received(R))
        finally:
            if other_notice: other_notice.close()
            if restored: restored.close()
            notice.close()
            macro.close()

    def test_catchup_budget_and_stale_checkpoint(self):
        world=self.world()
        macro=MacroBinding(world,minutes_per_cycle=60,max_cycles=2,scope="synthetic")
        try:
            world.advance_clock(60)
            with self.assertRaises(ValueError):
                macro.snapshot()
            self.assertEqual(macro.sync(),1)
            world.advance_clock(120)
            with self.assertRaises(ValueError):
                macro.sync()
            self.assertEqual(macro.cycle,1)
        finally:
            macro.close()
