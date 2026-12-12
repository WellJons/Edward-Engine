"""Independent political opportunity is not consent, not a fictional coup."""
import copy
import json
import unittest

from core.turns import digest
from integrations.adventure_political_initiative import (
    rank_offers, _political_receipts, private_history)


def offer(actor, tick=0, kind="control_displacement"):
    return {"actor":actor,"location_id":"watch_house",
            "last_active_tick":tick,"offers_hash":digest({"actor":actor}),
            "kinds":[kind]}


def receipt(eid,actor,plan=None,beat="claim"):
    return {"id":eid,"kind":"offscreen_resolution","actor":actor,
            "location_id":"watch_house",
            "text":json.dumps({"beat":beat,"minute":10,
                "political":plan},sort_keys=True)}


class PoliticalChoicesTests(unittest.TestCase):
    def test_conflict_is_a_real_native_option_not_forced_vote(self):
        rows=[offer("Incumbent",tick=6,kind="control_handover"),
              offer("Challenger",tick=1),
              offer("Envoy",tick=3,kind="agreement_offer")]
        ranked=rank_offers(rows)
        self.assertEqual(["Challenger","Envoy","Incumbent"],
                         [x["actor"] for x in ranked])
        self.assertEqual(rows[1]["kinds"],["control_displacement"])
        ranked[0]["kinds"].clear()
        self.assertEqual(["control_displacement"],rows[1]["kinds"])

    def test_actual_succeeded_political_receipts_are_source_bound(self):
        log=[
            {"id":2,"kind":"offscreen_intention","actor":"Challenger","text":"I take the throne."},
            receipt(3,"Incumbent",{"kind":"succession","successor":"A"}),
            receipt(4,"Challenger",{"kind":"control_displacement","before":"A",
                                   "after":"B"},beat="armed_takeover"),
            receipt(5,"Challenger",None,beat="failed_offer")]
        original=copy.deepcopy(log)
        found=_political_receipts(log,actor="Challenger",after_id=2)
        self.assertEqual(1,len(found))
        self.assertEqual("control_displacement",found[0]["kind"])
        self.assertEqual("armed_takeover",found[0]["beat"])
        self.assertEqual(digest(log[2]),found[0]["entry_hash"])
        self.assertEqual(original,log)
        self.assertEqual([],_political_receipts(log,actor="Incumbent",after_id=3))

    def test_history_requires_fired_native_actor_and_stays_historical(self):
        import threading
        from types import SimpleNamespace
        log=[receipt(11,"Challenger",{"kind":"control_displacement",
                    "before":"A","after":"B"},beat="armed_takeover")]
        world=SimpleNamespace(
            lock=threading.RLock(),
            get_narrative_log=lambda:copy.deepcopy(log),
            story=SimpleNamespace(fired={"armed_takeover":1},
                fired_log=[{"storylet_id":"armed_takeover","source":"Challenger"}]))
        data=private_history(world,scope="synthetic")
        self.assertEqual(1,len(data))
        self.assertEqual("control_displacement",data[0]["kind"])
        self.assertTrue(data[0]["historical_not_current"])
        self.assertNotIn("A",data[0].values())
        world.story.fired["armed_takeover"]=0
        with self.assertRaises(ValueError):
            private_history(world,scope="synthetic")
        world.story.fired["armed_takeover"]=1
        world.story.fired_log=[]
        with self.assertRaises(ValueError):
            private_history(world,scope="synthetic")

    def test_malformed_political_receipt_and_impossible_actor_rejected(self):
        for candidate in (
            offer("A",0,kind="unearned_magic"),
            offer("A",-1),
            offer("A",0)|{"extra":True}):
            with self.subTest(candidate=candidate),self.assertRaises(ValueError):
                rank_offers([candidate])
        with self.assertRaises(ValueError):
            rank_offers([offer("A"),offer("A",2)])
        bad=receipt(1,"A",{"kind":"king_of_everything"})
        with self.assertRaises(ValueError):
            _political_receipts([bad],actor="A",after_id=0)
        with self.assertRaises(ValueError):
            rank_offers([offer("A")],limit=0)


    def test_explicit_address_does_not_infer_speech_from_intention(self):
        from integrations.adventure_offscreen import addressed_words
        peers=("Mera","Oren")
        self.assertEqual(addressed_words("SPEAK TO Mera: I object to your order.",peers),
            {"recipient":"Mera","words":"I object to your order."})
        for action in ("I speak to Mera: I object.","SPEAK TO Player: Stop.",
                       "SPEAK TO Mera: ","SPEAK TO Mera: Yes.\nOren agrees.",
                       "SPEAK TO Mera: "+("x"*501),"SPEAK TO Mera:No"):
            self.assertIsNone(addressed_words(action,peers))

    def test_directed_speech_requires_exact_current_native_receipt(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from integrations.adventure_political import local_report
        data=json.dumps({"address":{"recipient":"Mera","words":"The king has fled."}})
        e={"kind":"offscreen_address","actor":"Tarin","location_id":"watch_house",
           "text":data,"clock":"Day 1 08:00","tick":3}
        w=SimpleNamespace(get_narrative_log=lambda:[e],tick=3,format_clock=lambda:"Day 1 08:00")
        with patch("integrations.adventure_offscreen.local_interlocutors",return_value=("Mera",)):
            target,text=local_report(w,"Tarin",data,"watch_house")
            self.assertEqual(target,"Mera")
            self.assertIn("The king has fled.",text)
            self.assertIn("not verification",text)
            e["tick"]=2
            self.assertIsNone(local_report(w,"Tarin",data,"watch_house"))
            e["tick"]=3;e["actor"]="Oren"
            self.assertIsNone(local_report(w,"Tarin",data,"watch_house"))
        with patch("integrations.adventure_offscreen.local_interlocutors",return_value=()):
            self.assertIsNone(local_report(w,"Tarin",data,"watch_house"))


if __name__=="__main__":
    unittest.main()
