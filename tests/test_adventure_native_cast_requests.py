"""World-origin casting receipts are private, replayable and causal."""
import copy
import json
import threading
import unittest

from core.turns import digest
from integrations.adventure_native_cast_requests import _cast_key, pending, KIND


def event(id_, kind, actor, text):
    return {"id":id_, "kind":kind,"actor":actor,"location_id":"river_station",
            "clock":"Day 1, 08:00 AM","tick":1,"text":text}


class TestWorld:
    def __init__(self):
        self.lock=threading.RLock()
        self.entries=[]
        self.facts={}
        self.people={}

    def get_narrative_log(self):
        return copy.deepcopy(self.entries)

    def to_dict(self):
        return {"world_facts":copy.deepcopy(self.facts)}

    def all_npcs(self):
        return copy.deepcopy(self.people)


class CastReceiptTests(unittest.TestCase):
    def setUp(self):
        self.w=TestWorld()
        source=event(5,"npc_resolution","Tarin",
                     "The lookout calls for a new courier to cross the bridge.")
        self.w.entries=[source]
        self.receipt={"name":"Sela Vorn","source_id":5,
                      "source_hash":digest(source),"location_id":"river_station",
                      "actor":"Tarin","minute":200,
                      "status":"pending_independent_npc_generation"}
        self.w.facts[_cast_key(self.receipt)]=digest(self.receipt)
        self.w.entries.append(event(6,KIND,"Tarin",
                                    json.dumps(self.receipt,sort_keys=True)))

    def test_cast_stays_pending_without_consuming_it_on_discovery(self):
        first=pending(self.w,scope="synthetic")
        self.assertEqual([self.receipt],first)
        self.assertEqual(first,pending(self.w,scope="synthetic"))
        self.assertNotIn("Sela Vorn",self.w.all_npcs())

    def test_reviewed_debut_resolves_matching_source_and_name(self):
        self.w.entries.append(event(7,"npc_debut_review","Sela Vorn",
            json.dumps({"source_id":5,"name":"Sela Vorn","reviewer":"trusted"})))
        self.assertEqual([],pending(self.w,scope="synthetic"))

    def test_different_person_cannot_consume_cast(self):
        self.w.entries.append(event(7,"npc_debut_review","Alys",
            json.dumps({"source_id":5,"name":"Alys"})))
        self.assertEqual(1,len(pending(self.w,scope="synthetic")))

    def test_changed_cause_fact_or_existing_name_are_rejected(self):
        self.w.facts[_cast_key(self.receipt)]="forged"
        with self.assertRaises(ValueError):
            pending(self.w,scope="synthetic")
        self.w.facts[_cast_key(self.receipt)]=digest(self.receipt)
        self.w.people["Sela Vorn"]=object()
        with self.assertRaises(ValueError):
            pending(self.w,scope="synthetic")
        with self.assertRaises(ValueError):
            pending(self.w,scope="canonical")


if __name__=="__main__":
    unittest.main()
