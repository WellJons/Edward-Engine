"""Private world review contract and interruption regression."""
import copy
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from core.turns import digest
from local_web.store import Store,Conflict
from local_web.jobs import Jobs
from local_web.world_review import RULES,validate_report,projection
from local_web.world_review_queue import WorldQueue,tick


class ReviewContractTests(unittest.TestCase):
    def setUp(self):
        entry={"id":2,"text":"The closed gate remains shut."}
        p={"candidate_hash":"candidate","world_hash":"world","base":None,
           "journal":[entry],"sections":{"ledger.player_location_id":{}},"selectable":[{"entry":entry,"hash":digest(entry)}]}
        self.material={"packet":p,"hash":digest(p)}
        self.response={"evidence_hash":self.material["hash"],
            "criteria":{k:{"verdict":"pass","reason":"Fixture advisory review, not full proof.","refs":["journal:2"]} for k in RULES},
            "visibility":[{"id":2,"hash":digest(entry),"verdict":"visible",
                "reason":"Fixture reviewed visibility boundary.","refs":["journal:2"]}]}
    def test_exact_visibility_and_uncertainty(self):
        result=validate_report(self.material,self.response)["packet"]
        self.assertEqual(result["status"],"world_pass_proposal")
        self.assertFalse(result["publication_allowed"])
        self.assertTrue(result["requires_full_trusted_review"])
        for verdict in ("uncertain","private"):
            r=copy.deepcopy(self.response);r["visibility"][0]["verdict"]=verdict
            self.assertEqual(validate_report(self.material,r)["packet"]["status"],"world_rejected")
        for mutation in ("wrong_hash","missing","invented_reference"):
            r=copy.deepcopy(self.response)
            if mutation=="wrong_hash":r["visibility"][0]["hash"]="changed"
            if mutation=="missing":r["visibility"]=[]
            if mutation=="invented_reference":r["criteria"]["agency"]["refs"]=["journal:999"]
            with self.assertRaises(ValueError):validate_report(self.material,r)


    def test_large_section_omission_is_explicit_and_not_citable(self):
        material=copy.deepcopy(self.material)
        material["packet"]["sections"]["ledger.large_memory"]={"text":"x"*150000}
        material["hash"]=digest(material["packet"])
        projected=projection(material)
        self.assertEqual(projected["journal"],material["packet"]["journal"])
        self.assertNotIn("ledger.large_memory",projected["sections"])
        self.assertEqual(projected["omitted_sections"]["ledger.large_memory"]["hash"],
                         digest(material["packet"]["sections"]["ledger.large_memory"]))
        response=copy.deepcopy(self.response);response["evidence_hash"]=material["hash"]
        report=validate_report(material,response)["packet"]
        self.assertIn("ledger.large_memory",report["omitted_sections"])
        response["criteria"]["knowledge"]["refs"]=["ledger.large_memory"]
        with self.assertRaises(ValueError):validate_report(material,response)


class DurableWorldReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.temp.name)/"db.sqlite3")
        self.store.enable_native();self.store.enable_quality();self.store.enable_world_review()
        self.req=str(uuid.uuid4());self.store.send("chronicles",self.req,"Look at the gate.")
        self.jobs=Jobs(self.store);self.jobs.begin(self.req,{"fixture":True})
        self.candidate={"sha256":"candidate","packet":{"world":{"sha256":"world"},"base":None}}
        self.jobs.move(self.req,"proposing","world_review",artifact=self.candidate)
        self.profile={"fixture":"reviewer"}
    def tearDown(self):self.temp.cleanup()
    def test_interrupted_world_critic_never_resubmits_or_advances(self):
        q=WorldQueue(self.store)
        self.assertTrue(q.begin(self.req,"candidate",self.profile))
        restored=Store(self.store.path)
        with patch("local_web.world_review.assess") as assess:
            self.assertEqual(tick(restored,self.profile,model_factory=lambda:None),"failed")
            self.assertEqual(tick(restored,self.profile,model_factory=lambda:None),"failed")
            assess.assert_not_called()
        self.assertTrue(restored.world_review_required())
        self.assertEqual(restored.native_status()["world_review_job"],{"stage":"failed"})
        with self.assertRaises(Conflict):self.jobs.move(self.req,"world_review","approved",artifact={})
        self.assertIsNone(restored.native_base())
    def test_rejected_world_never_approved(self):
        p={"candidate_hash":"candidate","status":"world_rejected","world_changed":False,"publication_allowed":False}
        report={"packet":p,"hash":digest(p)}
        with patch("local_web.world_review.assess",return_value=report):
            self.assertEqual(tick(self.store,self.profile,model_factory=lambda:None),"rejected")
        with self.assertRaises(Conflict):self.jobs.move(self.req,"world_review","approved",artifact={})
        self.assertEqual(self.jobs.current()["stage"],"world_review")
        self.assertNotIn("candidate_hash",str(self.store.native_status()))


    def reject(self,h):
        p={"candidate_hash":h,"status":"world_rejected","world_changed":False,"publication_allowed":False}
        with patch("local_web.world_review.assess",return_value={"packet":p,"hash":digest(p)}):
            self.assertEqual(tick(self.store,self.profile,model_factory=lambda:None),"rejected")

    def test_recalculation_keeps_player_action_and_archives_two_attempts(self):
        from local_web.native_worker import step
        q=WorldQueue(self.store)
        for i in range(2):
            h=self.jobs.current()["candidate"]["sha256"]
            self.reject(h)
            with self.assertRaises(Conflict):q.retry(self.req,candidate_hash="stale",reason="Incorrect review evidence.")
            self.assertEqual(q.retry(self.req,candidate_hash=h,reason="Correct a rejected world calculation."),i+1)
            self.assertEqual(self.jobs.current()["stage"],"retry_proposal")
            self.assertIsNone(self.jobs.current()["candidate"])
            self.store=Store(self.store.path);self.jobs=Jobs(self.store);q=WorldQueue(self.store)
            candidate={"sha256":f"new-{i}","packet":{"world":{"sha256":f"world-{i}"},"base":None}}
            def recalc(row,base,config,**kwargs):
                self.assertEqual(row["request_id"],self.req)
                self.assertEqual(row["user_text"],"Look at the gate.")
                self.assertIsNone(base)
                return candidate
            with patch("local_web.native_worker.propose_local",side_effect=recalc):
                self.assertEqual(step(self.store,{"fixture":True}),"world_review")
        self.reject("new-1")
        with self.assertRaises(Conflict):q.retry(self.req,candidate_hash="new-1",reason="Third retry exceeds the bound.")
        history=q.retry_history(self.req)
        self.assertEqual([x["candidate_hash"] for x in history],["candidate","new-0"])
        self.assertEqual([x["review_stage"] for x in history],["rejected","rejected"])
        self.assertIsNone(self.store.native_base())
        self.assertNotIn("candidate_hash",str(self.store.native_status()))

    def test_identical_rejected_branch_cannot_be_reviewed_again(self):
        from local_web.native_worker import step
        self.reject("candidate")
        q=WorldQueue(self.store);q.retry(self.req,candidate_hash="candidate",reason="Repeat the original native calculation.")
        with patch("local_web.native_worker.propose_local",return_value=self.candidate):
            self.assertEqual(step(self.store,{"fixture":True}),"failed")
        row=self.jobs.current()
        self.assertEqual(row["error_code"],"world_repeat")
        self.assertIsNone(row["candidate"])
        self.assertEqual(len(q.retry_history(self.req)),1)
        with self.assertRaises(Conflict):self.jobs.retry_proposal(self.req)
