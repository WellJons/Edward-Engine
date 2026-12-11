"""Director evidence regression, no model call or network."""
import copy
import unittest
from unittest.mock import patch
from core.turns import digest
from local_web.director_evidence import inventory,validate_inputs

def seal(p):
    return {"packet":p,"hash":digest(p)}

def event(i,actor,kind,text):
    return {"id":i,"actor":actor,"kind":kind,"text":text,"location_id":"gate",
            "clock":"Day 1","tick":i}

class EvidenceTests(unittest.TestCase):
    def test_returning_witness_retains_individual_memory_not_co_location(self):
        old=event(2,"Mera","npc_resolution","Keep the landing closed.")
        absent=event(4,"Tarin","npc_resolution","The ropes are wet.")
        current=event(6,"Mera","npc_resolution","I remember the crossing.")
        turns=[seal({"action":event(1,"Hero","player_action","Look."),"consequences":[old]}),
               seal({"action":event(3,"Hero","player_action","Listen."),"consequences":[absent]})]
        turn=seal({"viewer":"Hero","action":event(5,"Hero","player_action","Return."),"consequences":[current]})
        ctx=seal({"prior":turns,"turn":turn})
        memory={"actor":"Mera","source_id":"2","phenomenon":"Closed landing",
                "channel":"own decision","lasting_change":"Refuses rushed crossings",
                "visible_cue":"Keeps the gate closed","boundary":"Knows only her own decision"}
        profile={"actor":"Mera","known_events":[2],"presence_memory":[memory],
                 "emotional_state":{},"personal_scenes":["2"],"voice":"Precise",
                 "communication":"speech"}
        history=[]
        for i,t in enumerate(turns):
            brief=seal({"witnesses":[profile] if i==0 else [],"motifs":[],"turning_points":[],
                        "turn_hash":t["hash"]})
            receipt=seal({"status":"quality_approved","brief_hash":brief["hash"],"witness_performance":[]})
            history.append({"pair":{"turns":turns[:i+1]},"quality":{"brief":brief,"receipt":receipt}})
        ledger={"npcs":{"Mera":{"name":"Mera","traits":"Precise","secret":"PRIVATE_NEVER_PROJECT"},
                         "Tarin":{"name":"Tarin","traits":"Practical","location_id":"gate"}}}
        with patch("local_web.director_evidence.checked_context",return_value=ctx["packet"]), \
             patch("local_web.director_evidence.native_journal",return_value=({},[])), \
             patch("local_web.director_evidence.turning_points_from_world",return_value=[]), \
             patch("local_web.director_evidence.validate_session",side_effect=lambda pair:pair), \
             patch("local_web.director_evidence._native_ledger",return_value=ledger):
            result=inventory(ctx,{"sha256":"fixture"},history)
        a=result["packet"]["witnesses"]
        self.assertEqual([x["actor"] for x in a],["Mera"])
        self.assertEqual(a[0]["known_events"],[6])
        self.assertEqual(a[0]["prior_personal_sources"],[old])
        self.assertEqual(a[0]["prior_profile"],profile)
        self.assertNotIn("PRIVATE_NEVER_PROJECT",str(result))
        valid={"witnesses":[profile|{"known_events":[6]}],"motifs":[]}
        self.assertEqual(validate_inputs(valid,result),valid)
        for field,value in (("presence_memory",[]),("known_events",[4,6]),("personal_scenes",["4"])):
            bad=copy.deepcopy(valid);bad["witnesses"][0][field]=value
            with self.assertRaises(ValueError):validate_inputs(bad,result)
        with self.assertRaises(ValueError):validate_inputs({"witnesses":[],"motifs":[]},result)
