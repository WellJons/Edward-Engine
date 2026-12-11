"""World delegation tests: exact delta coverage and durable independent review."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from core.turns import digest
from local_web import delegated_world as d
from local_web.jobs import Jobs,sealed
from local_web.store import Store,Conflict

def model(name,hexchar):
    return {"mode":"local_ollama","endpoint":"http://127.0.0.1:11434",
            "model":name+":latest","model_digest":hexchar*64,
            "embedding_model":name+":latest","embedding_digest":hexchar*64}

def seal(p):return {"packet":p,"hash":digest(p)}

class DeltaTests(unittest.TestCase):
    def test_exact_value_changes(self):
        before={"agent":{"memory":[1,2],"flag":True,"removed":None},"same":1}
        after={"agent":{"memory":[1,3],"flag":1,"added":None},"same":1}
        c=d.changes(before,after)
        self.assertEqual([x["path"] for x in c],[["agent","added"],["agent","flag"],["agent","memory"],["agent","removed"]])
        self.assertFalse(c[0]["before_present"]);self.assertFalse(c[-1]["after_present"])
        self.assertEqual(c[2]["before"],[1,2])
        self.assertEqual(d.changes({"a":[True]},{"a":[1]})[0]["path"],["a"])
        self.assertEqual(d.changes(before,before),[])
        with patch.object(d,"MAX_CHANGES",1),self.assertRaises(d.CoverageRequired):d.changes(before,after)
        with self.assertRaises(d.CoverageRequired):d.material({},None)
    def test_no_truncation_of_history_or_private_values(self):
        base={"sha256":"old"};candidate={"sha256":"new","packet":{"world":{"sha256":"world"}}}
        e={"action":"human","viewer":"Ed","minute_before":0,"minute_after":1,"journal":[],"selectable":[]}
        prior=[{"packet":{"text":"old visible history"}}]
        before={"native_adventure":{"agents":{"A":{"memory":"old"}}}}
        after={"native_adventure":{"agents":{"A":{"memory":"new private state"}}}}
        with patch.object(d,"evidence",return_value={"packet":e}),patch.object(d,"validate_session",return_value={"world":{},"turns":prior}),patch.object(d,"native_journal",side_effect=[(before,[]),(after,[])]) :
            m=d.material(candidate,base)
        self.assertEqual(m["packet"]["prior"],prior)
        self.assertEqual(m["packet"]["changes"][0]["after"],"new private state")
        self.assertEqual(m["hash"],digest(m["packet"]))
        with patch.object(d,"MAX_CHARS",1),patch.object(d,"evidence",return_value={"packet":e}),patch.object(d,"validate_session",return_value={"world":{},"turns":prior}),patch.object(d,"native_journal",side_effect=[(before,[]),(after,[])]),self.assertRaises(d.CoverageRequired):
            d.material(candidate,base)

class DelegatedWorldTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=Store(Path(self.temp.name)/"db.sqlite3")
        self.store.enable_native();self.store.enable_quality();self.store.enable_world_review()
        self.req=str(uuid4());self.store.send("chronicles",self.req,"human action")
        self.candidate={"sha256":"candidate","packet":{"action":"human action","world":{"sha256":"world"}}}
        jobs=Jobs(self.store);jobs.begin(self.req,{"fixture":True})
        jobs.move(self.req,"proposing","world_review",artifact=self.candidate)
        self.first=model("first","a");self.second=model("second","b")
        self.visible=[{"id":7,"hash":"visible"}]
        self.primary=seal({"response":{},"visible":self.visible})
        with self.store.db() as c:
            c.execute("INSERT INTO native_world_reviews VALUES(?,?,'passed',?,?,?)",
                (self.req,"candidate",sealed(self.first),sealed(self.primary),"fixture"))
        self.material=seal({"action":"human action","changes":[{"path":["agent","memory"]}],
            "selectable":[{"entry":{"id":7},"hash":"visible"}]})
        for name,value in (("material",self.material),("evidence",{}),("validate_report",self.primary)):
            p=patch.object(d,name,return_value=value);p.start();self.addCleanup(p.stop)
        self.answer={"material_hash":self.material["hash"],
            "criteria":{k:{"verdict":"pass","reason":"Fixture reviewed exact rule."} for k in d.RULES},
            "changes":[{"index":0,"verdict":"pass","reason":"Fixture reviewed actual memory."}],
            "visibility":[{"id":7,"hash":"visible","verdict":"visible","reason":"Fixture reviewed actual perception."}],"boundary":None}
    def tearDown(self):self.temp.cleanup()
    def no_call(self):raise AssertionError("Unexpected second inference")
    def run_review(self,answer):
        with patch.object(d,"assess",return_value=answer):return d.tick(self.store,self.second,model_factory=lambda:None)
    def test_pass_restart_and_proof(self):
        self.assertEqual(d.tick(self.store,self.first,model_factory=self.no_call),"distinct_model_required")
        self.assertEqual(self.run_review(self.answer),"passed")
        self.assertEqual(self.store.native_status()["delegated_world_job"],{"stage":"passed"})
        self.store=Store(self.store.path)
        with patch("local_web.world_review_queue.WorldQueue.accept") as accept:
            self.assertEqual(d.tick(self.store,self.second,model_factory=self.no_call),"approved")
        self.assertEqual(accept.call_args.kwargs["expected_candidate"],"candidate")
        self.assertIsNone(self.store.native_base())
        with self.store.db() as c:
            row=c.execute("SELECT report FROM native_world_delegations").fetchone()
            proof=json.loads(row["report"])
            approval={"packet":{"evidence":d.label(self.primary["hash"],proof["hash"]),"turn":{"packet":{}}}}
            d.require_approval(c,self.req,self.candidate,approval,self.primary)
            c.execute("DELETE FROM native_world_delegations")
            with self.assertRaises(Conflict):d.require_approval(c,self.req,self.candidate,approval,self.primary)
    def test_rejection_missing_delta_and_initial_coverage(self):
        with patch.object(d,"material",side_effect=d.CoverageRequired("large")):
            self.assertEqual(d.tick(self.store,self.second,model_factory=self.no_call),"coverage_review_required")
        bad=copy.deepcopy(self.answer);bad["changes"]=[]
        self.assertEqual(self.run_review(bad),"failed")
        self.assertEqual(d.tick(self.store,self.second,model_factory=self.no_call),"failed")
        with self.store.db() as c:c.execute("DELETE FROM native_world_delegations")
        bad=copy.deepcopy(self.answer);bad["visibility"][0]["verdict"]="private"
        self.assertEqual(self.run_review(bad),"rejected")
        self.assertEqual(d.tick(self.store,self.second,model_factory=self.no_call),"rejected")
        self.assertIsNone(self.store.native_base())
    def test_boundary_and_duplicate_index(self):
        m=copy.deepcopy(self.material);m["packet"]["action"]=None;m["hash"]=digest(m["packet"])
        a=copy.deepcopy(self.answer);a["material_hash"]=m["hash"];a["boundary"]="continue_world"
        self.assertTrue(d.validate_response(m,a)["passed"])
        a["boundary"]=None
        with self.assertRaises(ValueError):d.validate_response(m,a)
        m["packet"]["changes"].append({"path":["another"]});m["hash"]=digest(m["packet"])
        a["material_hash"]=m["hash"];a["boundary"]="player_decision";a["changes"]*=2
        with self.assertRaises(ValueError):d.validate_response(m,a)

if __name__=="__main__":unittest.main()
