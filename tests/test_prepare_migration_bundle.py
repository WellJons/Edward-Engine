"""Private batch migration staging, using only existing fictional fixtures."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile
from integrations.canon_migration_perception import candidates
from scripts.prepare_migration_bundle import read_drafts,projections,merge_history_documents
from test_canon_migration_plan import fixture_inputs

def history_ready_capture(capture,*,prior=False):
    """Complete only the history fields omitted by the original mapping fixture."""
    from integrations.postgres_migration_source import _section
    from core.turns import digest
    c=copy.deepcopy(capture)
    p=c["packet"]
    tables={s["table"]:s for s in p["sections"]}
    snapshots=[r|{"source_role":"character","body":"Fixture source."}
        for r in tables["canon_source_snapshots"]["rows"]]
    batches=[{"id":i,"world":p["canon_world"],"status":"reviewed"}
        for i in sorted({r["batch"] for r in snapshots})]
    if prior:
        snapshots.append({"batch":batches[0]["id"],"source_id":"prior","content_hash":"prior-hash",
            "source_role":"historical_scene","body":"Earlier promise."})
    tables["canon_import_batches"]=_section("canon_import_batches",[],batches,scope="world")
    tables["canon_source_snapshots"]=_section("canon_source_snapshots",[],snapshots,scope="batch")
    p["sections"]=[tables[k] for k in sorted(tables)]
    p["boundary"]["source_id"]="current"
    if prior:p["boundary"]["source_scene"]=294
    c["hash"]=digest(p)
    return c


class MigrationBundleTests(unittest.TestCase):
    def test_exact_zip_boundary_and_no_extraction(self):
        boundary={"world":"fixture","revision":1}
        records={"boundary.json":boundary,"live_history_documents.json":{"boundary":boundary,"documents":[]},
            "encounter_draft.json":{"boundary":boundary,"actors":[]}}
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"draft.zip"
            def write():
                with ZipFile(p,"w") as archive:
                    for k,v in records.items(): archive.writestr(k,json.dumps(v))
                    archive.writestr("../never_extract.txt","not extracted")
            write()
            self.assertEqual(read_drafts(p),(boundary,[],records["encounter_draft.json"]))
            self.assertFalse((Path(folder).parent/"never_extract.txt").exists())
            records["encounter_draft.json"]["boundary"]={"world":"other"}
            write()
            with self.assertRaises(ValueError): read_drafts(p)
    def test_independent_projections_and_explicit_missing_history(self):
        args,_=fixture_inputs(include_economy=True,include_perception=True)
        from integrations.canon_migration_mapping import prepare_mapping
        c=history_ready_capture(args[0])
        i=prepare_mapping(c,identities=args[1]["packet"]["identities"],reviewer="fixture")
        original=copy.deepcopy(c)
        s=candidates(c,i)
        a=next(x for x in s["packet"]["candidates"] if x["actor"]=="n1")
        keys=("actor","grounding_source_id","grounding_source_hash","source_location","location_detail",
            "speech_mode","name_disclosed")
        draft={"boundary":c["packet"]["boundary"],"actors":[{k:a[k] for k in keys}|
            {"public_label":"Older stranger","name_known":False,"access":"same_room",
            "comprehension":"translation_required","translation_sources":[],"evidence":"fixture source"}]}
        files={}
        report=projections(c,[],draft,reviewer="fixture",emit=lambda name,value:files.update({name:value}))
        self.assertEqual(c,original)
        for key in ("identities","geography","physical","economy","encounter_review"):
            self.assertEqual(report["stages"][key]["status"],"prepared",key)
            self.assertIn(key+".json",files)
        self.assertEqual(report["stages"]["live_history"]["status"],"not_supplied")
        self.assertEqual(report["stages"]["history_inventory"]["status"],"prepared")
        self.assertEqual(report["stages"]["history_inventory"]["coverage"],"capture_only")
        self.assertIn("history_inventory.json",files)
        self.assertEqual(report["stages"]["player_source"]["status"],"needs_review")
        self.assertIn("review_player_inventory_and_status",report["pending"])
        self.assertFalse(report["canonical_activation_allowed"])
        self.assertNotIn("plan.json",files)
        with self.assertRaises(ValueError):
            projections(c,[],draft|{"boundary":{"world":"other"}},reviewer="fixture",emit=lambda *_:None)


    def test_merge_requires_exact_source_document(self):
        a={"source_id":"first","excerpt":"one"}
        b={"source_id":"second","excerpt":"two"}
        self.assertEqual(merge_history_documents([a],[a,b]),[a,b])
        with self.assertRaises(ValueError):
            merge_history_documents([a],[a|{"excerpt":"other"}])

    def test_bundle_uses_existing_history_with_or_without_valid_supplement(self):
        args,_=fixture_inputs(include_economy=True,include_perception=True)
        c=history_ready_capture(args[0],prior=True)
        p=c["packet"]
        draft={"boundary":p["boundary"],"actors":[]}
        sid="12345678-1234-1234-1234-123456789abc"
        doc={"source_id":sid,"page_url":"https://app.notion.com/p/"+sid.replace("-",""),
            "source_version":"2026-12-10T12:00:00Z","scene_order":215,
            "canon_status":"Канон","excerpt":"Old sword.","evidence":"fixture"}
        for docs,expected,coverage in (([],1,"capture_only"),([doc],2,"capture_and_live_supplement"),
                ([doc|{"canon_status":"Историческая"}],1,"capture_only")):
            files={}
            report=projections(c,docs,draft,reviewer="fixture",emit=lambda name,value:files.update({name:value}))
            self.assertEqual(report["stages"]["history_inventory"]["status"],"prepared")
            self.assertEqual(report["stages"]["history_inventory"]["coverage"],coverage)
            self.assertEqual(len(files["history_inventory.json"]["packet"]["versions"]),expected)
            self.assertFalse(report["canonical_activation_allowed"])


    def test_bundle_retains_valid_personal_candidates_when_other_actor_is_incomplete(self):
        from integrations.postgres_migration_source import _section
        from core.turns import digest
        args,_=fixture_inputs(include_economy=True,include_perception=True)
        c=history_ready_capture(args[0])
        p=c["packet"]
        for ix,section in enumerate(p["sections"]):
            if section["table"]=="canon_agent_grounding":
                rows=[r|{"memory":{"bad":["unsupported"]}} if r["actor"]=="n2" else r for r in section["rows"]]
                p["sections"][ix]=_section(section["table"],section["columns"],rows,scope=section["scope"])
        c["hash"]=digest(p)
        files={}
        report=projections(c,[],{"boundary":p["boundary"],"actors":[]},reviewer="fixture",
            emit=lambda name,value:files.update({name:value}))
        stage=report["stages"]["personal_material_candidates"]
        self.assertEqual(stage["status"],"prepared")
        self.assertEqual(stage["coverage"],"partial")
        self.assertEqual(stage["ready_actor_count"],1)
        self.assertEqual(stage["pending_actor_count"],1)
        self.assertEqual(files["personal_material_candidates.json"]["actors"][0]["packet"]["actor"],"n1")
