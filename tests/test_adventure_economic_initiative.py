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


    def test_native_choice_window_retains_leading_choices_and_other_domains(self):
        from integrations.adventure_offscreen import offer_window
        rows=[("accept","political"),("decline","political"),("another treaty","political"),
              ("another stance","political"),("supply","economic"),("march","military"),
              ("promise","local_commitment")]
        self.assertEqual(offer_window(rows),[rows[0],rows[1],rows[4],rows[5]])
        self.assertEqual(offer_window(rows[:3]),rows[:3])
        self.assertEqual(offer_window(rows[:5]),[rows[0],rows[1],rows[4],rows[2]])

    def test_economic_offer_matches_actual_stock_without_creating_a_flow(self):
        from integrations.adventure_offscreen import economic_offer
        source="site:watch_house:granary";target="site:watch_house:reserve"
        counts={source:5,target:1}
        w=SimpleNamespace(clock_minutes=0)
        stock=SimpleNamespace(holders=lambda:set(counts),
                              stock=lambda holder,resource:counts[holder])
        w._edward_resource_binding=SimpleNamespace(world=w,_closed=False,
            _sync=lambda:None,ledger=stock)
        beat=SimpleNamespace(effects=[{"edward_transfer":[source,target,"grain",3]}])
        self.assertEqual(economic_offer(w,beat,"watch_house"),
                         {"kind":"local_transfer","resource":"grain","amount":3})
        self.assertEqual(counts,{source:5,target:1})
        counts[source]=2
        self.assertIs(economic_offer(w,beat,"watch_house"),False)
        self.assertIsNone(economic_offer(w,SimpleNamespace(effects=[]),"watch_house"))

    def test_shipment_offer_distinguishes_closed_route_from_future_arrival(self):
        from integrations.adventure_offscreen import economic_offer
        from unittest.mock import patch
        w=SimpleNamespace(clock_minutes=50)
        link=SimpleNamespace(source="s",target="d",resource="grain",latency=2)
        route=SimpleNamespace(open=True,minutes=60)
        stock=SimpleNamespace(tick=0,stock=lambda *_:4,remaining_capacity=lambda _:4)
        w._edward_resource_binding=SimpleNamespace(world=w,_closed=False,
            _sync=lambda:None,ledger=stock,epoch=0,minutes_per_tick=60)
        beat=SimpleNamespace(effects=[{"edward_ship":["route",3]}])
        with patch("integrations.adventure_offscreen._shipment_link",return_value=(link,route)):
            self.assertEqual(economic_offer(w,beat,"watch_house"),{"kind":"route_shipment",
                "resource":"grain","amount":3,"earliest_arrival_minute":120})
            route.open=False
            self.assertIs(economic_offer(w,beat,"watch_house"),False)
            route.open=True;route.minutes=90
            self.assertIs(economic_offer(w,beat,"watch_house"),False)


if __name__=="__main__":
    unittest.main()
