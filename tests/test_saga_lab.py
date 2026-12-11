"""Exercise the unified local qualification runner without real inference."""
import copy
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from scripts.saga_lab import (
    once,manifest,record,read,run,astra_step,code_identity,
)
from scripts.saga_qualification import cases,material,save
from scripts.saga_world_qualification import CASES


class LabTests(unittest.TestCase):
    def test_exact_result_and_interrupted_call(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);identity={"case":"fixture","profile":"one"}
            save(root/"interrupted.started",identity)
            def forbidden():raise AssertionError("Interrupted call must not repeat")
            self.assertEqual(once(root,"interrupted",identity,forbidden)["status"],"interrupted")
            result=once(root,"finished",identity,lambda:{"status":"finished"})
            self.assertEqual(once(root,"finished",identity,forbidden),result)
            with self.assertRaises(ValueError):once(root,"finished",{"different":True},forbidden)
            manifest(root,{"profile":"one"})
            manifest(root,{"profile":"one"})
            with self.assertRaises(ValueError):manifest(root,{"profile":"two"})
            self.assertTrue(all(len(v)==64 for v in code_identity().values()))
    def test_astra_bridge_request_is_immutable_and_reuse_is_reported(self):
        case=cases()["danger"];ctx,_=material(case)
        plan={"context_hash":ctx["hash"],"mode":"conflict","beats":[
            {"id":e["id"],"emphasis":"tension"} for e in ctx["packet"]["turn"]["packet"]["consequences"]]}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);bridge=root/"bridge";bridge.mkdir()
            (bridge/"ready.json").write_text(json.dumps({"status":"ready","time":time.time()}),encoding="utf-8")
            identity={"lab":"one","case":"danger"}
            self.assertEqual(astra_step(root,case,plan,bridge,identity)["status"],"pending")
            request=next((bridge/"inbox").glob("*.json"))
            raw=request.read_bytes()
            self.assertEqual(astra_step(root,case,plan,bridge,identity)["status"],"pending")
            self.assertEqual(request.read_bytes(),raw)
            self.assertEqual(len(list((bridge/"inbox").glob("*.json"))),1)
            q=json.loads(raw)
            self.assertIn("в близком третьем лице",q["prompt"])
            self.assertNotIn(case["bad"],q["prompt"])
            self.assertNotIn(case["good"],q["prompt"])
            request.rename(bridge/"processing"/request.name)
            (bridge/"outbox"/request.name).write_text(json.dumps({
                "id":q["id"],"status":"success","text":json.dumps({"blocks":[{"id":2,"text":case["source"]}]})
            }),encoding="utf-8")
            result=astra_step(root,case,plan,bridge,identity)
            self.assertEqual(result["status"],"generated")
            self.assertTrue(result["independent_new_request"])
            self.assertEqual(astra_step(root,case,plan,bridge,identity),result)
            second=root/"second";second.mkdir()
            reused=astra_step(second,case,plan,bridge,{"lab":"two","case":"danger"})
            self.assertEqual(reused["initial_bridge_state"],"complete")
            self.assertFalse(reused["independent_new_request"])
    def test_lab_serial_stages_resume_and_stop_at_pending_astra(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);bridge=root/"bridge"
            spec={"profiles":{"critic":{},"planner":{},"world_reviewer":{},
                            "world":{"model":"fixture","embedding_model":"fixture"}},
                  "scope":"synthetic"}
            calls=[];astra_calls=[];completed=set()
            def planner(case,model):
                calls.append(("planner",case["id"]))
                return {"status":"valid_plan","plan":{"case":case["id"]},"seconds":1}
            def world(ident,**kw):
                calls.append(("world",ident))
                return {"status":"not_reviewed","timing":{"world_seconds":2}}
            def astra(directory,case,plan,bridge,identity):
                astra_calls.append(case["id"])
                if case["id"] not in completed:
                    return {"status":"pending"}
                return {"status":"generated","draft":{"case":case["id"]}}
            def assess(case,draft,*,model):
                calls.append(("generated",case["id"]))
                return {"report":{"packet":{"status":"model_pass_proposal","failed":[]}},"seconds":1}
            with patch("scripts.saga_lab.run_suite",return_value={"fixture":True}), \
                 patch("scripts.saga_lab.source_plan",side_effect=planner), \
                 patch("scripts.saga_lab.assess",side_effect=assess):
                one=run(root,spec=spec,critic=None,planner=None,world_reviewer=None,bridge=bridge,world_call=world,astra_call=astra)
                self.assertEqual(len(calls),len(cases())+len(CASES))
                first,second=list(cases())[:2]
                self.assertEqual(astra_calls,[first])
                self.assertTrue(one["pending"])
                self.assertEqual(one["astra"][second]["status"],"not_submitted")
                completed.add(first)
                two=run(root,spec=spec,critic=None,planner=None,world_reviewer=None,bridge=bridge,world_call=world,astra_call=astra)
                self.assertEqual(astra_calls,[first,first,second])
                self.assertEqual(len(calls),len(cases())+len(CASES)+1)
                self.assertFalse(two["qualified"])
                self.assertTrue(two["requires_human_review"])
                self.assertEqual(len(list(root.glob("summary-*.json"))),2)
                with self.assertRaises(ValueError):
                    run(root,spec=spec|{"changed":True},critic=None,planner=None,world_reviewer=None,world_call=world)


    def test_child_workers_keep_only_validated_local_model_endpoint(self):
        from scripts.native_session import worker_env
        with patch.dict("os.environ",{"OLLAMA_HOST":"127.0.0.1:11435",
                                     "UNRELATED_TEST_SECRET":"never-pass"},clear=True):
            env=worker_env(".")
            self.assertEqual(env["OLLAMA_HOST"],"http://127.0.0.1:11435")
            self.assertNotIn("UNRELATED_TEST_SECRET",env)
        with patch.dict("os.environ",{"OLLAMA_HOST":"https://external.example"},clear=True):
            with self.assertRaises(ValueError):worker_env(".")
