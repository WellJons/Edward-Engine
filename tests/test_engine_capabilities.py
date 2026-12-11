"""Capability catalog tests without optional native environments."""
import copy
import unittest
from unittest.mock import patch
from integrations.engine_capabilities import catalog,request,resolve,inspect_source,ask_astra,verify_catalog
from providers.astra.client import ProviderPending

class EngineCapabilityTests(unittest.TestCase):
    def test_exact_pinned_catalog_and_candidates(self):
        c=catalog()["packet"]
        self.assertEqual(len(c["capabilities"]),41)
        self.assertEqual(len({r["id"] for r in c["capabilities"]}),41)
        self.assertTrue(all(r["adapter"] is None for r in c["capabilities"] if r["state"]=="candidate"))
        self.assertEqual(len(c["engines"]),2)

    def test_model_cannot_activate_candidate_or_choose_outside_need(self):
        b=request("disaster",scope="synthetic")
        response={"request_hash":b["hash"],"choice":"wildfire","reason":"Existing native wildfire model, not yet integrated."}
        p=resolve(b,response)["packet"]
        self.assertEqual(p["status"],"integration_required")
        self.assertFalse(p["live_enabled"])
        for bad in (response|{"choice":"npc-memory"},response|{"command":"python evil.py"},
                    response|{"request_hash":"wrong"}):
            with self.assertRaises(ValueError): resolve(b,bad)
        with self.assertRaises(ValueError): request("progression",scope="canonical")

    def test_progression_and_arc_adapters_are_not_live_activation(self):
        for need,ident,module in (("progression","character-progression","integrations.adventure_talemate_progression"),
                                 ("direction","arc-planning","integrations.adventure_talemate_arcs")):
            b=request(need,scope="synthetic")
            r=resolve(b,{"request_hash":b["hash"],"choice":ident,
                "reason":"Use the existing synthetic reviewed adapter."})["packet"]
            self.assertEqual(r["status"],"existing_adapter")
            self.assertEqual(r["capability"]["adapter"],module)
            self.assertFalse(r["live_enabled"])

    def test_original_cold_journey_is_a_discoverable_private_world_capability(self):
        catalog=request("world_agenda",scope="synthetic")
        selected=resolve(catalog,{"request_hash":catalog["hash"],
            "choice":"native-npc-journey-arrival",
            "reason":"Reuse the pinned original simulated-time scheduler and route guard."})["packet"]
        self.assertEqual("existing_adapter",selected["status"])
        self.assertEqual("integrations.adventure_journey_arrivals",
                         selected["capability"]["adapter"])
        self.assertFalse(selected["live_enabled"])

    def test_economy_and_logistics_reuse_native_concordia_without_live_canon(self):
        for need,ident,adapter in (
            ("npc_initiative","native-economic-agency",
                "integrations.adventure_economic_initiative"),
            ("world_agenda","native-road-logistics-impact",
                "integrations.adventure_political_fallout")
        ):
            catalog=request(need,scope="synthetic")
            selected=resolve(catalog,{"request_hash":catalog["hash"],
                "choice":ident,
                "reason":"The original native stock and travel systems already own resources."})["packet"]
            self.assertEqual("existing_adapter",selected["status"])
            self.assertEqual(adapter,selected["capability"]["adapter"])
            self.assertFalse(selected["live_enabled"])

    def test_native_political_agency_reuses_original_storydirector_without_canon_write(self):
        catalog=request("npc_initiative",scope="synthetic")
        selected=resolve(catalog,{"request_hash":catalog["hash"],
            "choice":"native-political-agency",
            "reason":"The original native WARM StoryDirector already handles political choices."})["packet"]
        self.assertEqual("existing_adapter",selected["status"])
        self.assertEqual("integrations.adventure_political_initiative",
                         selected["capability"]["adapter"])
        self.assertFalse(selected["live_enabled"])

    def test_native_remote_turn_and_real_deadline_are_not_live_activated(self):
        for need, identifier, adapter in (
            ("npc_initiative","remote-initiative","integrations.adventure_world_initiative"),
            ("world_agenda","native-world-deadline","integrations.adventure_world_clock")
        ):
            catalog=request(need,scope="synthetic")
            selected=resolve(catalog,{"request_hash":catalog["hash"],
                "choice":identifier,"reason":"Reuse the pinned original native world engine."})["packet"]
            self.assertEqual("existing_adapter",selected["status"])
            self.assertEqual(adapter,selected["capability"]["adapter"])
            self.assertFalse(selected["live_enabled"])

    def test_native_character_creation_reuses_both_original_engines(self):
        for ident, module in (
            ("character-creator", "integrations.adventure_talemate_debut"),
            ("frontier-resident", "integrations.adventure_frontier_casting"),
        ):
            brief=request("npc_creation",scope="synthetic")
            result=resolve(brief,{"request_hash":brief["hash"],"choice":ident,
                "reason":"The original native character mechanism is already adapted."})["packet"]
            self.assertEqual("existing_adapter",result["status"])
            self.assertEqual(module,result["capability"]["adapter"])
            self.assertFalse(result["live_enabled"])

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

    def test_new_native_capabilities_remain_proposals(self):
        for need,ident in (("memory_archive","audience-summaries"),("memory_archive","native-rag"),
                           ("memory_archive","bounded-history"),("direction","scene-direction"),
                           ("progression","state-reinforcement"),("information","local-news")):
            b=request(need,scope="synthetic")
            r=resolve(b,{"request_hash":b["hash"],"choice":ident,
                "reason":"Use the original capability only after review."})["packet"]
            self.assertEqual(r["status"],"integration_required")
            self.assertFalse(r["live_enabled"])
            self.assertFalse(r["automatic_code_changes"])
            self.assertTrue(r["capability"]["upstream_tests"])
        b=request("information",scope="synthetic")
        r=resolve(b,{"request_hash":b["hash"],"choice":"delivered-disclosure",
            "reason":"Use the existing reviewed delivery adapter."})["packet"]
        self.assertEqual(r["status"],"existing_adapter")
        self.assertFalse(r["live_enabled"])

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


    def test_astra_can_discover_unregistered_native_symbol_in_two_steps(self):
        import json
        from integrations.engine_capabilities import research_astra
        path="src/talemate/agents/extra.py"
        other="src/talemate/agents/other.py"
        page={"engine":"talemate","commit":"fixture","total":2,"paths":[path,other],"next_offset":None}
        source={"engine":"talemate","commit":"fixture","path":path,"source_hash":"fixture",
            "doc":"Example","functions":[],"classes":[{"name":"Feature","methods":["perform"],"doc":""}]}
        class Client:
            def __init__(self): self.ids=[]
            def submit(self,ident,prompt,*,scope):
                self.ids.append(ident)
                self.input=json.loads(prompt.split("\n",1)[1])
                self.scope=scope
            def json_result(self,ident,timeout):
                if ident.startswith("cap-scan-"):
                    return {"request_hash":self.input["hash"],"paths":[path]}
                return {"inspection_hash":self.input["hash"],"path":path,
                    "symbol":"Feature.perform","reason":"Original feature may address the technical need."}
        c=Client()
        with patch("integrations.engine_capabilities.discover",return_value=page),patch(
            "integrations.engine_capabilities.inspect_source",return_value=source) as inspect:
            r=research_astra(c,"talemate",prefix="src/talemate/agents/",topic="example capability",scope="synthetic")
            inspect.assert_called_once_with("talemate",path)
        self.assertEqual(len(c.ids),2)
        self.assertEqual(r["packet"]["symbol"],"Feature.perform")
        self.assertEqual(r["packet"]["status"],"discovered_candidate")
        self.assertFalse(r["packet"]["live_enabled"])

    def test_discovery_cannot_inspect_unoffered_paths_or_invent_symbol(self):
        from integrations.engine_capabilities import _selected_sources,_discovery_result,_seal
        b=_seal({"scope":"synthetic","topic":"fixture","page":{"engine":"talemate","paths":["a.py"]}})
        with self.assertRaises(ValueError):
            _selected_sources(b,{"request_hash":b["hash"],"paths":["evil.py"]})
        i=_seal({"sources":[{"path":"a.py","functions":["real"],"classes":[]}]})
        with self.assertRaisesRegex(ValueError,"Symbol was not found"):
            _discovery_result(i,{"inspection_hash":i["hash"],"path":"a.py","symbol":"imagined",
                "reason":"This is a fictional feature."})
