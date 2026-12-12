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
        c,i,_,_,_=args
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
        from integrations.postgres_migration_source import _section
        from core.turns import digest
        args,_=fixture_inputs(include_economy=True,include_perception=True)
        c=copy.deepcopy(args[0])
        p=c["packet"]
        # The existing fixture contains all actor/mapping tables but may not
        # supply historical snapshots. Install a controlled history source.
        tables={s["table"]:s for s in p["sections"]}
        for k,rows in {
            "canon_import_batches":[{"id":"historical-batch","world":p["canon_world"],"status":"reviewed"}],
            "canon_source_snapshots":[{"batch":"historical-batch","source_id":"prior",
                "content_hash":"prior-hash","source_role":"historical_scene","body":"Earlier promise."}],
        }.items():
            tables[k]=_section(k,[],rows,scope="world")
        p["sections"]=[tables[k] for k in sorted(tables)]
        p["boundary"]["source_scene"]=294
        c["hash"]=digest(p)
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
