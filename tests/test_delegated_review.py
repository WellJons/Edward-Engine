"""Durable final critic state with mocked semantic judgments, no model/network."""
import asyncio
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,AsyncMock
from uuid import uuid4

from core.turns import digest
from local_web.jobs import Jobs,sealed
from local_web.store import Store,Conflict
from local_web.quality_queue import QualityQueue
from local_web import delegated_review as d


def profile(name,digit):
    return {"mode":"local_ollama","endpoint":"http://127.0.0.1:11434",
        "model":name+":latest","model_digest":digit*64,
        "embedding_model":name+":latest","embedding_digest":digit*64}


class DelegatedReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.temp.name)/"test.sqlite3")
        self.store.enable_native();self.store.enable_quality()
        self.req=str(uuid4());self.store.send("chronicles",self.req,"Chosen human action")
        jobs=Jobs(self.store);jobs.begin(self.req,{"fixture":True})
        jobs.move(self.req,"proposing","world_review",artifact={"fixture":"candidate"})
        jobs.move(self.req,"world_review","approved",artifact={"fixture":"approval"})
        jobs.move(self.req,"approved","drafting")
        self.draft={"blocks":[{"id":1,"text":"An actual scene fixture."}]}
        jobs.move(self.req,"drafting","narrative_review",artifact=self.draft)
        with self.store.db() as c:
            c.execute("INSERT INTO settings(key,value) VALUES('world_review_required','1')")
        self.first=profile("first","a");self.second=profile("second","b")
        self.brief={"hash":"brief"}
        self.plan={"direction":{},"continuity":{}}
        self.inputs={"witnesses":[],"motifs":[]}
        self.report=self.make_report()
        p={"gate":"narrative","scope":"synthetic","canonical":False,
            "request":self.req,"attempt":1,"profile":self.first,"report":self.report,
            "draft":self.draft,"brief":self.brief,"context":{},"plan":self.plan,"inputs":self.inputs}
        self.package={"packet":p,"hash":digest(p)}
        with self.store.db() as c:
            c.execute("""INSERT INTO native_quality_attempts(request_id,attempt,stage,original_draft,brief_hash,inputs,plan,profile,report,updated_at)
                VALUES(?,1,'passed',?,?,?,?,?,?,?)""",
                (self.req,sealed(self.draft),self.brief["hash"],sealed(self.inputs),sealed(self.plan),sealed(self.first),sealed({"proposal":self.report,"brief":self.brief}),"fixture"))
        for name,val in (("snapshot",self.package),("verify_export",p)):
            q=patch.object(d,name,return_value=val);q.start();self.addCleanup(q.stop)
        self.validation=patch("integrations.adventure_scene_quality.review",return_value={"packet":{"status":"quality_approved"}})
        self.validation.start();self.addCleanup(self.validation.stop)

    def tearDown(self):self.temp.cleanup()
    def make_report(self,failed=()):
        p={"scope":"synthetic","status":"model_rejected" if failed else "model_pass_proposal",
           "brief_hash":"brief","draft_hash":digest(self.draft),"assessment":{},"witness_performance":[],
           "failed":list(failed),"publication_allowed":False,"world_changed":False}
        return {"packet":p,"hash":digest(p)}
    def tick(self,assess,profile=None):
        return asyncio.run(d.tick(self.store,profile or self.second,assess=assess,scene_factory=lambda:None))
    def no_call(self,*args):raise AssertionError("Unexpected inference")
    def test_distinct_critic_durable_resume_and_exact_publication(self):
        self.assertEqual(self.tick(self.no_call,self.first),"distinct_model_required")
        def assess(material,selected):
            self.assertEqual(set(material),{"context","brief","draft","plan"})
            self.assertEqual(selected,self.second)
            return self.report
        self.assertEqual(self.tick(assess),"passed")
        self.assertEqual(self.store.native_status()["delegated_review_job"],{"stage":"passed"})
        self.assertIsNone(self.store.native_base())
        self.store=Store(self.store.path)
        with patch("local_web.native_quality.publish_reviewed",new_callable=AsyncMock) as publish:
            publish.return_value={"revision":1,"canonical":False}
            self.assertEqual(self.tick(self.no_call),"published")
            args=publish.call_args.args
            self.assertEqual(args[:3],(self.store,self.req,self.inputs))
            self.assertEqual(args[3]["judgment"]["reviewer"],d.label(self.package["hash"],self.report["hash"]))
        bundle={"quality":{"receipt":{"packet":{"reviewer":d.label(self.package["hash"],self.report["hash"]),
             "brief_hash":"brief","native_review":{"packet":{"draft":self.draft}},
             "assessment":{},"witness_performance":[]}}}}
        with self.store.db() as c:
            d.require_publishable(c,self.req,bundle)
            c.execute("DELETE FROM native_delegated_reviews")
            with self.assertRaises(Conflict):d.require_publishable(c,self.req,bundle)

    def test_rejection_and_interruption_never_publish_or_repeat(self):
        with patch("integrations.adventure_scene_quality.review",return_value={"status":"rejected","failed":["agency"]}), \
             patch("local_web.native_quality.publish_reviewed",new_callable=AsyncMock) as publish:
            self.assertEqual(self.tick(lambda *_:self.make_report(["agency"])),"rejected")
            self.assertEqual(self.tick(self.no_call),"rejected")
            publish.assert_not_called()
        with self.store.db() as c:c.execute("DELETE FROM native_delegated_reviews")
        d.claim(self.store,self.package,self.second)
        with patch("local_web.native_quality.publish_reviewed",new_callable=AsyncMock) as publish:
            self.assertEqual(self.tick(self.no_call),"failed")
            self.assertEqual(self.tick(self.no_call),"failed")
            publish.assert_not_called()
        self.assertIsNone(self.store.native_base())

    def test_bad_report_cannot_be_used(self):
        wrong=copy.deepcopy(self.report);wrong["packet"]["draft_hash"]="other";wrong["hash"]=digest(wrong["packet"])
        self.assertEqual(self.tick(lambda *_:wrong),"failed")
        self.assertIsNone(self.store.native_base())
        self.assertEqual(self.store.native_status()["delegated_review_job"],{"stage":"failed"})

if __name__=="__main__":unittest.main()
