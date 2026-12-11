"""Economic receipts require actual original stock flows, not a narrated trade."""
import json
from types import SimpleNamespace
import unittest

from integrations.adventure_economic_initiative import _verified_flows


def event(kind="transfer",amount=3):
    body={"beat":"grain_exchange","minute":11}
    if kind=="transfer":
        body["transfer"]={"source":"site:watch_house:granary",
                          "target":"site:watch_house:reserve",
                          "resource":"grain","amount":amount}
    elif kind=="shipment":
        body["shipment"]={"source":"site:watch_house:granary",
            "target":"site:storehouse:reserve","link":"ferry_grain",
            "resource":"grain","amount":amount,"due_minute":240}
    return {"id":5,"kind":"offscreen_resolution","actor":"Oren",
            "location_id":"watch_house","text":json.dumps(body)}


class World:
    def __init__(self,records):
        self.story=SimpleNamespace(fired={"grain_exchange":1})
        self.records=records

    def get_narrative_log(self):
        return list(self.records)


class NativeFlowEvidenceTests(unittest.TestCase):
    def setup(self,kind="transfer",amount=3):
        ent=event(kind,amount)
        source="site:watch_house:granary"
        if kind=="transfer":
            row=SimpleNamespace(kind="transfer",source=source,
                target="site:watch_house:reserve",resource="grain",
                amount=amount,reason="storylet:grain_exchange:11:watch_house")
        else:
            row=SimpleNamespace(kind="ship",source=source,target="ferry_grain",
                resource="grain",amount=amount,reason="storylet-shipment:grain_exchange")
        world=World([ent])
        res=SimpleNamespace(ledger=SimpleNamespace(flows=lambda:[row]))
        world._edward_resource_binding=res
        return SimpleNamespace(ledger=world),world,res

    def test_exact_native_transfer_without_player_knowledge(self):
        sim,world,res=self.setup()
        effects=_verified_flows(sim,actor="Oren",after_id=4)
        self.assertEqual("local_transfer",effects[0]["kind"])
        self.assertEqual(3,effects[0]["quantity"])
        self.assertEqual([], _verified_flows(sim,actor="Tarin",after_id=4))
        self.assertEqual([], _verified_flows(sim,actor="Oren",after_id=5))
        self.assertNotIn("price",effects[0])
        self.assertNotIn("profit",effects[0])

    def test_native_shipment_is_not_false_arrival(self):
        sim,world,res=self.setup("shipment")
        effects=_verified_flows(sim,actor="Oren",after_id=4)
        self.assertEqual("route_shipment",effects[0]["kind"])
        self.assertEqual(240,effects[0]["due_minute"])
        self.assertNotIn("delivered",effects[0])

    def test_forged_amount_or_missing_original_flow_is_rejected(self):
        sim,world,res=self.setup()
        res.ledger.flows=lambda:[]
        with self.assertRaises(ValueError):
            _verified_flows(sim,actor="Oren",after_id=4)
        sim,world,res=self.setup()
        world.records=[event(amount=9)]
        with self.assertRaises(ValueError):
            _verified_flows(sim,actor="Oren",after_id=4)
        sim,world,res=self.setup()
        world.story.fired["grain_exchange"]=0
        with self.assertRaises(ValueError):
            _verified_flows(sim,actor="Oren",after_id=4)


if __name__=="__main__":
    unittest.main()
