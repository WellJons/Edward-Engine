"""Capability catalog tests without optional native environments."""
import copy
import unittest
from unittest.mock import patch
from integrations.engine_capabilities import catalog,request,resolve,inspect_source,ask_astra,verify_catalog
from providers.astra.client import ProviderPending

class EngineCapabilityTests(unittest.TestCase):
    def test_exact_pinned_catalog_and_candidates(self):
        c=catalog()["packet"]
        self.assertEqual(len(c["capabilities"]),16)
        self.assertEqual(len({r["id"] for r in c["capabilities"]}),16)
        self.assertTrue(all(r["adapter"] is None for r in c["capabilities"] if r["state"]=="candidate"))
        self.assertEqual(len(c["engines"]),2)

    def test_model_cannot_activate_candidate_or_choose_outside_need(self):
        b=request("progression",scope="synthetic")
        response={"request_hash":b["hash"],"choice":"character-progression","reason":"Existing native progression proposal path."}
        p=resolve(b,response)["packet"]
        self.assertEqual(p["status"],"integration_required")
        self.assertFalse(p["live_enabled"])
        for bad in (response|{"choice":"npc-memory"},response|{"command":"python evil.py"},
                    response|{"request_hash":"wrong"}):
            with self.assertRaises(ValueError): resolve(b,bad)
        with self.assertRaises(ValueError): request("progression",scope="canonical")

    def test_existing_adapter_is_selected_without_hot_activation(self):
        b=request("npc_memory",scope="synthetic")
        r=resolve(b,{"request_hash":b["hash"],"choice":"npc-memory","reason":"Use the existing private memory adapter."})["packet"]
        self.assertEqual(r["status"],"existing_adapter")
        self.assertEqual(r["capability"]["adapter"],"integrations.adventure_emotions")
        self.assertFalse(r["automatic_code_changes"])

    def test_inspection_is_static_and_bounded(self):
        with patch("integrations.engine_capabilities._source",return_value='"""Example."""\nclass Feature:\n    async def perform(self): pass\ndef public(): pass\ndef _hidden(): pass\n'):
            v=inspect_source("talemate","src/talemate/agents/example.py")
        self.assertEqual(v["functions"],["public"])
        self.assertEqual(v["classes"][0]["methods"],["perform"])

    def test_refuse_arbitrary_files_before_git(self):
        from integrations.engine_capabilities import _source
        for path in ("../../secrets.py","/tmp/x.py","src/talemate/agents/../x.py","README.md"):
            with self.assertRaises(ValueError): _source("talemate",path)

    def test_bridge_only_gets_synthetic_catalog_and_resumes(self):
        class Client:
            def __init__(self): self.ids=[]
            def submit(self,ident,prompt,*,scope):
                self.ids.append(ident)
                self.prompt=prompt
                self.scope=scope
            def json_result(self,ident,timeout): raise ProviderPending("pending")
        c=Client()
        a=ask_astra(c,"direction",scope="synthetic")
        b=ask_astra(c,"direction",scope="synthetic")
        self.assertEqual(a,b)
        self.assertEqual(c.ids[0],c.ids[1])
        self.assertEqual(c.scope,"synthetic")
        self.assertIn("auto-direction",c.prompt)
        self.assertNotIn("npc-memory",c.prompt)

    def test_verify_requires_actual_symbol(self):
        with patch("integrations.engine_capabilities.inspect_source",return_value={"functions":[],"classes":[]}):
            with self.assertRaisesRegex(ValueError,"symbol missing"): verify_catalog()


    def test_selected_fixed_suite_cannot_be_replaced_by_model(self):
        from integrations.engine_capabilities import qualify_selection
        b=request("progression",scope="synthetic")
        selected=resolve(b,{"request_hash":b["hash"],"choice":"character-progression",
            "reason":"Use the original character development suggestions."})
        with patch("integrations.engine_capabilities.qualify",return_value={"fixture":True}) as q:
            self.assertEqual(qualify_selection(b,selected),{"fixture":True})
            q.assert_called_once_with("character-progression",scope="synthetic",python=None,timeout=300)
        changed=copy.deepcopy(selected)
        changed["packet"]["capability"]["upstream_tests"]=["evil.py"]
        from core.turns import digest
        changed["hash"]=digest(changed["packet"])
        with self.assertRaisesRegex(ValueError,"Changed capability"):
            qualify_selection(b,changed)

    def test_junit_qualification_counts_and_rejects_empty_or_duplicate(self):
        from pathlib import Path
        import tempfile
        from integrations.engine_capabilities import _qualification_counts
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"junit.xml"
            f.write_text('<testsuite><testcase classname="a" name="one"/><testcase classname="a" name="two"><skipped/></testcase></testsuite>')
            self.assertEqual(_qualification_counts(f),{"passed":1,"failed":0,"skipped":1})
            for raw in ('<testsuite/>','<testsuite><testcase classname="a" name="one"/><testcase classname="a" name="one"/></testsuite>'):
                f.write_text(raw)
                with self.assertRaises(ValueError): _qualification_counts(f)
