"""Director evidence regression, no model call or network."""
import copy
import unittest
from unittest.mock import patch
from core.turns import digest
from local_web.director_evidence import inventory,validate_inputs,project_for_planner,validate_projected_inputs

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
            indexed=[{"turn_hash":t["hash"],"quality":b["quality"]} for t,b in zip(turns,history)]
            with patch("local_web.director_evidence.validate_session",side_effect=AssertionError("Historical world accessed")):
                self.assertEqual(inventory(ctx,{"sha256":"fixture"},iter(indexed),indexed=True),result)
                with self.assertRaises(ValueError):
                    inventory(ctx,{"sha256":"fixture"},iter(indexed[:1]),indexed=True)
                bad=copy.deepcopy(indexed);bad[0]["turn_hash"]="different"
                with self.assertRaises(ValueError):
                    inventory(ctx,{"sha256":"fixture"},iter(bad),indexed=True)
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


    def test_long_history_projection_keeps_personal_sources_and_explicit_coverage(self):
        old=event(2,"Mera","npc_resolution","Personally remembered decision.")
        newest=event(100,"World","scene_resolution","Recent consequence.")
        omitted=event(3,"World","scene_resolution","Unrelated historical event.")
        huge=event(4,"World","scene_resolution","x"*120000)
        current=event(101,"Mera","npc_resolution","Current decision.")
        p={"scope":"director_only","current":[current],"prior_sources":[old,omitted,huge,newest],
            "witnesses":[{"actor":"Mera","known_events":[101],"prior_personal_sources":[old],
                "prior_turning_points":[],"prior_profile":None}],
            "previous_motifs":[],"turning_points":[]}
        evidence=seal(p)
        projected=project_for_planner(evidence,budget=3000,recent=1)
        self.assertEqual([x["id"] for x in projected["prior_sources"]],[2,100])
        self.assertEqual(projected["history_coverage"]["omitted_count"],2)
        self.assertEqual(projected["history_coverage"]["mandatory_sources"],[2])
        self.assertEqual(len(evidence["packet"]["prior_sources"]),4)
        inputs={"witnesses":[{"actor":"Mera","known_events":[101],"personal_scenes":["2"],"presence_memory":[]}],
            "motifs":[{"id":"old","setup_event":2,"payoff_event":101}]}
        self.assertEqual(validate_projected_inputs(inputs,evidence,projected),inputs)
        bad=copy.deepcopy(inputs);bad["motifs"][0]["setup_event"]=3
        with self.assertRaises(ValueError):validate_projected_inputs(bad,evidence,projected)
        chosen=project_for_planner(evidence,budget=3000,recent=0,selected=[3])
        self.assertEqual([e["id"] for e in chosen["prior_sources"]],[2,3])
        with self.assertRaises(ValueError):project_for_planner(evidence,budget=3000,selected=[4])


    def test_old_relevant_event_is_retrieved_without_claiming_witness_knowledge(self):
        old=event(2,"World","scene_resolution","Медный колокол раскололся возле ворот.")
        filler=[event(i,"World","scene_resolution","Обычный день на рынке.") for i in range(3,60)]
        current=event(60,"Mera","npc_resolution","Медный колокол вновь звучит.")
        evidence=seal({"scope":"director_only","current":[current],"prior_sources":[old,*filler],
            "witnesses":[],"previous_motifs":[],"turning_points":[]})
        legacy=project_for_planner(evidence,recent=2)
        new=project_for_planner(evidence,recent=2,relevance=4)
        self.assertNotIn(old,legacy["prior_sources"])
        self.assertIn(old,new["prior_sources"])
        self.assertEqual(new["history_coverage"]["retrieved_sources"],[2])
        self.assertEqual(new["witnesses"],[])
        self.assertEqual(len(evidence["packet"]["prior_sources"]),58)


class PlannerQueueTests(unittest.TestCase):
    def test_interrupted_planner_stops_without_another_inference(self):
        import tempfile
        import uuid
        from pathlib import Path
        from local_web.store import Store
        from local_web.jobs import Jobs
        from local_web.planner_queue import PlannerQueue,tick
        with tempfile.TemporaryDirectory() as folder:
            store=Store(Path(folder)/"quality.sqlite3")
            store.enable_native();store.enable_quality()
            req=str(uuid.uuid4());store.send("chronicles",req,"Chosen action")
            jobs=Jobs(store);jobs.begin(req,{"fixture":True})
            jobs.move(req,"proposing","world_review",artifact={"fixture":"candidate"})
            jobs.move(req,"world_review","approved",artifact={"fixture":"approval"})
            jobs.move(req,"approved","drafting")
            draft={"blocks":[{"text":"The gate is shut."}]}
            jobs.move(req,"drafting","narrative_review",artifact=draft)
            profile={"fixture":"planner"}
            self.assertTrue(PlannerQueue(store).begin(req,digest(draft),profile))
            restored=Store(store.path)
            def forbidden():raise AssertionError("Interrupted plan was repeated")
            self.assertEqual(tick(restored,profile,model_factory=forbidden),"failed")
            self.assertEqual(tick(restored,profile,model_factory=forbidden),"failed")
            self.assertEqual(restored.native_status()["planner_job"],{"stage":"failed"})
            self.assertIsNone(restored.native_base())
