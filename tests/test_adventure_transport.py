"""Actual upstream transport state and Adventure clock, with no LLM."""
import importlib.util
import json
import os
import unittest

from integrations.adventure_transport import Channel, NoticeBinding

A="integration-test-sender"
B="integration-test-ruler"
C="integration-test-merchant"
D="integration-test-witness"
native=importlib.util.find_spec("concordia") is not None
if os.getenv("EDWARD_REQUIRE_NATIVE_CONCORDIA")=="1" and not native:
    raise RuntimeError("Native Concordia required")


class ContractTests(unittest.TestCase):
    def test_canon_disabled(self):
        with self.assertRaises(ValueError):
            NoticeBinding(None,[],scope="canonical")


@unittest.skipUnless(native,"Native Concordia dependency in dedicated CI")
class NativeTransportTests(unittest.TestCase):
    def world(self):
        from examples.adventure.world_ledger import WorldLedger
        return WorldLedger(premise="Diagnostic only",player_name="Traveler",
                           starting_location_name="Station")

    def test_private_delayed_news_and_independent_restore(self):
        world=self.world()
        bound=NoticeBinding(world,[Channel(A,B,120),Channel(D,B,20),
             Channel(A,C,240),Channel(D,C,1,1.0)],scope="synthetic")
        try:
            ids=[bound.send(sender=A,recipient=B,claim="PRIVATE_REPORT_1",evidence="fixture:e1"),
                 bound.send(sender=D,recipient=B,claim="PRIVATE_REPORT_2",evidence="fixture:e2"),
                 bound.send(sender=A,recipient=C,claim="MERCHANT_REPORT",evidence="fixture:e3")]
            bound.send(sender=D,recipient=C,claim="LOST_REPORT",evidence="fixture:e4")
            self.assertEqual(len(set(ids)),3)
            with self.assertRaises(ValueError):
                bound.send(sender=C,recipient=B,claim="Unauthorized",evidence="fixture:bad")
            self.assertEqual(bound.received(B),"")
            world.advance_clock(20)
            self.assertIn("PRIVATE_REPORT_2",bound.received(B))
            self.assertNotIn("PRIVATE_REPORT_1",bound.received(B))
            self.assertEqual(bound.received(C),"")
            self.assertEqual(bound.received(A),"")
            packet=json.loads(json.dumps(bound.snapshot(),allow_nan=False))
            state=json.loads(json.dumps(world.to_dict(),allow_nan=False))
            fresh=self.world()
            with self.assertRaises(ValueError):
                NoticeBinding.restore(fresh,packet,scope="synthetic")
            fresh.load_dict(state)
            restored=NoticeBinding.restore(fresh,packet,scope="synthetic")
            try:
                self.assertEqual(restored.received(B),bound.received(B))
                fresh.advance_clock(99)
                self.assertNotIn("PRIVATE_REPORT_1",restored.received(B))
                fresh.advance_clock(1)
                report=restored.received(B)
                self.assertIn("PRIVATE_REPORT_1",report)
                self.assertEqual(report.count("PRIVATE_REPORT_2"),1)
                self.assertNotIn("MERCHANT_REPORT",report)
                self.assertNotIn("PRIVATE_REPORT_1",bound.received(B))
                self.assertEqual(restored.received(C),"")
                fresh.advance_clock(120)
                self.assertIn("MERCHANT_REPORT",restored.received(C))
                self.assertNotIn("LOST_REPORT",restored.received(C))
                self.assertNotIn("PRIVATE_REPORT",restored.received(C))
                world.advance_clock(220)
                self.assertEqual(bound.received(B),restored.received(B))
                self.assertEqual(bound.received(C),restored.received(C))
                fresh.advance_clock(60)
                self.assertEqual(report,restored.received(B))
            finally:
                restored.close()
        finally:
            bound.close()

    def test_combines_with_native_resource_clock(self):
        from integrations.adventure_resources import ResourceBinding
        from concordia.contrib.components.game_master.stock_flow_ledger import Link
        world=self.world()
        resources=ResourceBinding(world,scope="synthetic",minutes_per_tick=60)
        notice=NoticeBinding(world,[Channel(A,B,120)],scope="synthetic")
        try:
            resources.ledger.deposit("a","grain",5)
            resources.ledger.add_link(Link("road","a","b","grain",capacity=2,latency=2))
            resources.apply_resolved({"kind":"ship","link":"road","amount":2,"evidence":"fixture:dispatch"})
            notice.send(sender=A,recipient=B,claim="A shipment was dispatched.",evidence="fixture:dispatch")
            world.advance_clock(119)
            self.assertEqual(resources.ledger.stock("b","grain"),0)
            self.assertEqual(notice.received(B),"")
            world.advance_clock(1)
            self.assertEqual(resources.ledger.stock("b","grain"),2)
            self.assertIn("shipment was dispatched",notice.received(B))
            self.assertTrue(resources.ledger.is_conserved())
        finally:
            notice.close()
            resources.close()
