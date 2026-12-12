import json
import tempfile
import unittest
from pathlib import Path
from test_canon_migration_plan import fixture_inputs
from integrations.canon_migration_perception import candidates,bind_source_draft
from scripts.assemble_chronicles_preview import build_preview

class ChroniclesPreviewTests(unittest.TestCase):
    def test_exact_local_encounter_only(self):
        args,_=fixture_inputs(include_perception=True,player_injury="Present arm injury")
        capture,identities,geography,_,physical=args
        source=candidates(capture,identities)
        n=next(x for x in source["packet"]["candidates"] if x["actor"]=="n1")
        keys=("actor","grounding_source_id","grounding_source_hash","source_location","location_detail",
            "speech_mode","name_disclosed")
        draft={"boundary":capture["packet"]["boundary"],"actors":[{k:n[k] for k in keys}|
            {"public_label":"Older stranger","name_known":False,"access":"same_room",
            "comprehension":"translation_required","translation_sources":[],"evidence":"fixture source"}]}
        s,r=bind_source_draft(capture,identities,draft,reviewer="fixture")
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name,value in (("capture",capture),("identities",identities),("geography",geography),
                ("physical",physical),("encounter_review",{"source":s,"review":r})):
                (root/(name+".json")).write_text(json.dumps(value),encoding="utf-8")
            built,binding=build_preview(root)
            p=built[-1]["packet"]
            self.assertEqual(len(p["actor_disposition"]),3)
            self.assertEqual([x["actor"] for x in p["seeds"]],["n1"])
            self.assertEqual(p["player_physical"]["conditions"][0]["packet"]["description"],"Present arm injury")
            self.assertEqual(p["player_physical"]["profile"]["packet"]["profile"]["abilities"],{})
            self.assertFalse(binding["packet"]["canonical_activation_allowed"])
            self.assertFalse(p["canonical_activation_allowed"])
