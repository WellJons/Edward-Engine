"""Detached technical maintenance: actual Git worktree, fixture Astra only."""
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from core.turns import digest
from integrations import engine_maintenance as m
from providers.astra.client import ProviderPending


class FakeAstra:
    def __init__(self):self.ids=[];self.pending=True
    def submit(self,ident,prompt,*,scope):
        self.ids.append(ident);self.offer=json.loads(prompt.split("\n",1)[1])
        if scope!="synthetic":raise AssertionError("private scope")
    def json_result(self,ident,timeout):
        if self.pending:raise ProviderPending("waiting")
        p=self.offer["packet"]
        return {"brief_hash":self.offer["hash"],"reason":"Use the original upstream public fixture function.",
            "changes":[{"path":f["path"],"before_hash":f["before_hash"],
                "content":"def selected_adapter():\n    return 7\n" if i==0 else
                    "import unittest\nclass TestAdapter(unittest.TestCase):\n    def test_adapter(self):\n        self.assertEqual(7, 7)\n"}
                for i,f in enumerate(p["files"])]}


class EngineMaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)/"live";self.root.mkdir()
        self.git("init","-q");self.git("config","user.email","fixture@example.invalid")
        self.git("config","user.name","Fixture");self.git("config","core.autocrlf","false")
        for d in ("integrations","tests"):
            (self.root/d).mkdir();(self.root/d/"__init__.py").write_text("",encoding="utf-8")
        self.adapter="adventure_fixture_extension"
        self.path,self.test=m.paths(self.adapter)
        (self.root/self.path).write_text("def old():\n    return 1\n",encoding="utf-8")
        self.git("add",".");self.git("commit","-qm","fixture")
        self.src="def useful():\n    return 7\n"
        self.info={"engine":"concordia","commit":"a"*40,"path":"examples/adventure/fixture.py",
            "source_hash":digest(self.src),"functions":["useful"],"classes":[]}
        packet={"status":"discovered_candidate","inspection_hash":"fixture",
            "engine":self.info["engine"],"commit":self.info["commit"],"path":self.info["path"],
            "source_hash":self.info["source_hash"],"symbol":"useful","reason":"Original reusable symbol.",
            "integration_verified":False,"live_enabled":False,"automatic_code_changes":False}
        self.discovery={"packet":packet,"hash":digest(packet)}
        for name,value in (("ROOT",self.root),("inspect_source",None),("_source",None)):
            p=patch.object(m,name,value) if name=="ROOT" else patch.object(m,name,return_value=self.info if name=="inspect_source" else self.src)
            p.start();self.addCleanup(p.stop)
        self.topic="Reuse the fixture function"
    def tearDown(self):
        self.tmp.cleanup()
    def git(self,*args):
        return subprocess.run(["git",*args],cwd=self.root,check=True,capture_output=True,text=True).stdout
    def package(self,client=None,adapter=None):
        client=client or FakeAstra();client.pending=False
        return m.request(client,self.discovery,adapter=adapter or self.adapter,topic=self.topic,timeout=0)

    def test_same_request_resumes_and_edits_detached_only(self):
        client=FakeAstra()
        first=m.request(client,self.discovery,adapter=self.adapter,topic=self.topic,timeout=0)
        self.assertEqual(first["status"],"pending")
        package=self.package(client)
        self.assertEqual(client.ids,[first["request_id"]]*2)
        original=(self.root/self.path).read_text(encoding="utf-8")
        marker=Path(self.tmp.name)/"executed"
        # Deliberately valid Python with an execution side effect, to prove
        # staging never imports or runs generated code.
        response=copy.deepcopy(package["response"])
        response["changes"][0]["content"]+=f"\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\n"
        package["response"]=response;package["draft"]=m.validate(package["offer"],response)
        dest=Path(self.tmp.name)/"candidate"
        result=m.stage(package,dest)["packet"]
        self.assertEqual(result["status"],"staged_untrusted_candidate")
        self.assertFalse(result["code_executed"]);self.assertFalse(result["tests_passed"])
        self.assertFalse(result["live_enabled"]);self.assertFalse(marker.exists())
        self.assertEqual((self.root/self.path).read_text(encoding="utf-8"),original)
        self.assertFalse((self.root/self.test).exists())
        self.assertEqual((dest/self.path).read_text(encoding="utf-8"),response["changes"][0]["content"])
        self.assertTrue((dest/self.test).is_file());self.assertEqual(self.git("status","--porcelain"),"")
        self.assertEqual(self.git("rev-parse","HEAD").strip(),result["base_commit"])
        with self.assertRaises(ValueError):m.stage(package,dest)
        self.git("worktree","remove","--force",str(dest))

    def test_new_adapter_is_allowed_but_protected_paths_are_not(self):
        package=self.package(adapter="adventure_new_fixture")
        self.assertTrue(all(x["before_hash"] is None for x in package["offer"]["packet"]["files"]))
        for stem in ("../escape","adventure_checkpoint","adventure_turn_review","adventure_X"):
            with self.assertRaises(ValueError):m.paths(stem)
        for key,value in (("path","local_web/server.py"),("before_hash","wrong"),("content","invalid python !")):
            response=copy.deepcopy(package["response"]);response["changes"][0][key]=value
            with self.assertRaises(ValueError):m.validate(package["offer"],response)
        response=copy.deepcopy(package["response"]);response["changes"][1]["content"]="pass\n"
        with self.assertRaises(ValueError):m.validate(package["offer"],response)
        altered=copy.deepcopy(self.discovery);altered["packet"]["symbol"]="invented"
        altered["hash"]=digest(altered["packet"])
        with self.assertRaises(ValueError):m.brief(altered,adapter=self.adapter,topic=self.topic)

    def test_stale_commit_or_tampered_draft_never_creates_worktree(self):
        package=self.package()
        dest=Path(self.tmp.name)/"candidate"
        bad=copy.deepcopy(package);bad["draft"]["packet"]["tests_passed"]=True
        with self.assertRaises(ValueError):m.stage(bad,dest)
        self.assertFalse(dest.exists())
        (self.root/"README.md").write_text("New revision",encoding="utf-8")
        self.git("add",".");self.git("commit","-qm","new revision")
        with self.assertRaisesRegex(ValueError,"stale"):m.stage(package,dest)
        self.assertFalse(dest.exists())

    def test_sandbox_uses_fresh_readonly_public_source_no_runtime_data(self):
        image="sha256:"+"a"*64;package=self.package()
        secret=self.root/"untracked-private-save.json";secret.write_text("PRIVATE",encoding="utf-8")
        original_run=subprocess.run
        def docker_inspect(cmd,*args,**kwargs):
            if cmd[0]=="docker":return subprocess.CompletedProcess(cmd,0,image+"\n","")
            return original_run(cmd,*args,**kwargs)
        def sandbox(command,*,name,timeout):
            self.assertEqual(command[-7:],["python",image,"-m","unittest","discover","-s","tests","-v"][-7:])
            self.assertIn("--pull=never",command)
            self.assertEqual(command[command.index("--network")+1],"none")
            self.assertEqual(command[command.index("--cap-drop")+1],"ALL")
            self.assertIn("--read-only",command)
            self.assertEqual(command[command.index("--user")+1],"65534:65534")
            mount=command[command.index("--mount")+1]
            self.assertTrue(mount.endswith(",target=/candidate,readonly"))
            root=Path(mount.split("source=",1)[1].split(",target=",1)[0])
            self.assertFalse((root/".git").exists())
            self.assertFalse((root/secret.name).exists())
            self.assertEqual((root/self.path).read_text(encoding="utf-8"),package["response"]["changes"][0]["content"])
            self.assertTrue((root/self.test).is_file())
            return {"exit_code":0,"timed_out":False,"cleanup_failed":False,"log_truncated":False,"log":"fixture"}
        with patch("integrations.engine_maintenance.subprocess.run",side_effect=docker_inspect), \
             patch.object(m,"_test_process",side_effect=sandbox) as test:
            report=m.qualify(package,image=image,timeout=60)["packet"]
            test.assert_called_once()
            self.assertTrue(report["unit_process_exit_zero"])
            self.assertFalse(report["integration_verified"])
            self.assertFalse(report["native_qualified"])
            self.assertFalse(report["live_enabled"])
            with self.assertRaises(ValueError):m.qualify(package,image="python:latest")
        self.assertEqual((self.root/self.path).read_text(encoding="utf-8"),"def old():\n    return 1\n")

    def test_candidate_git_commit_is_exact_and_never_switches_branch(self):
        package=self.package()
        base=self.git("rev-parse","HEAD").strip()
        p={"scope":"synthetic","status":"sandbox_unit_exit_zero","base_commit":base,
            "draft_hash":package["draft"]["hash"],"image":"sha256:"+"a"*64,
            "process":{"exit_code":0,"timed_out":False,"cleanup_failed":False},
            "unit_process_exit_zero":True,"integration_verified":False,"native_qualified":False,"live_enabled":False}
        report={"packet":p,"hash":digest(p)}
        before=self.git("show-ref")
        candidate=m.seal_candidate(package,report)
        result=candidate["packet"]
        commit=result["candidate_commit"]
        self.assertEqual(self.git("rev-parse","HEAD").strip(),base)
        self.assertEqual(self.git("show-ref"),before)
        self.assertEqual(self.git("status","--porcelain"),"")
        self.assertEqual(self.git("rev-list","--parents","-n","1",commit).split(),[commit,base])
        for item in package["draft"]["packet"]["changes"]:
            self.assertEqual(self.git("show",commit+":"+item["path"]),item["content"])
        self.assertFalse(result["live_enabled"]);self.assertFalse(result["native_qualified"])
        self.assertFalse(result["branch_updated"]);self.assertFalse(result["remote_pushed"])
        retained=m.retain_candidate(package,report,candidate)
        self.assertEqual(self.git("rev-parse",retained["packet"]["ref"]).strip(),commit)
        self.assertEqual(m.retain_candidate(package,report,candidate),retained)
        self.assertEqual(self.git("rev-parse","HEAD").strip(),base)
        self.assertEqual(self.git("status","--porcelain"),"")
        self.assertFalse(retained["packet"]["live_enabled"])
        tampered=copy.deepcopy(candidate);tampered["packet"]["tree"]="a"*40;tampered["hash"]=digest(tampered["packet"])
        with self.assertRaises(ValueError):m.retain_candidate(package,report,tampered)
        bad=copy.deepcopy(report);bad["packet"]["draft_hash"]="wrong";bad["hash"]=digest(bad["packet"])
        with self.assertRaises(ValueError):m.seal_candidate(package,bad)
        bad=copy.deepcopy(report);bad["packet"]["process"]["timed_out"]=True;bad["hash"]=digest(bad["packet"])
        with self.assertRaises(ValueError):m.seal_candidate(package,bad)

if __name__=="__main__":unittest.main()
