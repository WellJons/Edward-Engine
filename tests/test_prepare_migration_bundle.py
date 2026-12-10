"""Private batch migration staging, using only existing fictional fixtures."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile
from integrations.canon_migration_perception import candidates
from scripts.prepare_migration_bundle import read_drafts,projections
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
        self.assertEqual(report["stages"]["live_history"]["status"],"needs_review")
        self.assertEqual(report["stages"]["history_inventory"]["status"],"blocked")
        self.assertEqual(report["stages"]["player_source"]["status"],"needs_review")
        self.assertIn("review_player_inventory_and_status",report["pending"])
        self.assertFalse(report["canonical_activation_allowed"])
        self.assertNotIn("plan.json",files)
        with self.assertRaises(ValueError):
            projections(c,[],draft|{"boundary":{"world":"other"}},reviewer="fixture",emit=lambda *_:None)
