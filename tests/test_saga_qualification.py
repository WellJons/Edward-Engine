"""Validate benchmark source integrity, blind evaluation and report semantics."""
import copy
import json
import unittest
from core.turns import digest
from scripts.saga_qualification import cases,material,reference_draft,plan_for,assess
from integrations.adventure_scene_quality import CRITERIA
from local_web.astra_narrator import _plan


class SagaQualificationTests(unittest.TestCase):
    def test_reference_pairs_are_valid_but_semantically_distinct(self):
        for ident,case in cases().items():
            with self.subTest(case=ident):
                context,brief=material(case)
                good=reference_draft(case,"good",context)
                bad=reference_draft(case,"bad",context)
                self.assertNotEqual(digest(good),digest(bad))
                self.assertTrue(set(case["fail"])<=set(CRITERIA))
                self.assertTrue(case["fail"])
                for variant in (good,bad):
                    plan_for(case,context,brief,variant)
                    self.assertEqual(variant["player_action"],case["action"])
                    self.assertEqual([x for x in variant["blocks"] if x["verbatim"]],
                        [x for x in good["blocks"] if x["verbatim"]])
                _,_,_,prompt=_plan(context,style_version=2)
                self.assertIn("в близком третьем лице",prompt)
                self.assertNotEqual(prompt,_plan(context)[3])
                self.assertNotIn(case["bad"],prompt)
                self.assertNotIn(case["good"],prompt)
                self.assertNotIn("expected_failed",prompt)
    def test_critic_scoring_detects_false_acceptance_and_over_rejection(self):
        case=cases()["danger"];context,brief=material(case)
        def critic(draft,failed):
            class Mock:
                def sample_text(self,prompt,**kwargs):
                    self_outer.assertNotIn("expected_failed",prompt)
                    self_outer.assertNotIn(case["good"] if draft["blocks"][0]["text"]==case["bad"] else case["bad"],prompt)
                    excerpt={"id":draft["blocks"][0]["id"],"excerpt":draft["blocks"][0]["text"]}
                    return json.dumps({"brief_hash":brief["hash"],"draft_hash":digest(draft),
                        "assessment":{k:{"verdict":"fail" if k in failed else "pass",
                            "reason":"Synthetic scoring control only, not a real model review.",
                            "evidence":[excerpt]} for k in CRITERIA},"witness_performance":[]})
            return Mock()
        self_outer=self
        for variant,failed,detected in (("bad",case["fail"],True),("bad",[],False),
                                       ("good",[],True),("good",["agency"],False)):
            draft=reference_draft(case,variant,context)
            result=assess(case,draft,model=critic(draft,failed),variant=variant)
            self.assertEqual(result["score"]["detected"],detected)
            self.assertFalse(result["qualified"])
            self.assertFalse(result["canonical"])
            self.assertFalse(result["report"]["packet"]["publication_allowed"])
    def test_memory_case_requires_the_previous_personal_source(self):
        case=cases()["returning_memory"];context,brief=material(case)
        self.assertEqual(len(context["packet"]["prior"]),1)
        self.assertEqual(brief["packet"]["witnesses"][0]["presence_memory"][0]["source_id"],"2")
        draft=reference_draft(case,"good",context)
        bad=copy.deepcopy(draft);bad["history_hash"]="changed"
        with self.assertRaises(ValueError):plan_for(case,context,brief,bad)


    def test_batch_resume_preserves_results_and_interrupted_call(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from scripts.saga_qualification import run_suite,save
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);profile={"fixture":"critic"};calls=[]
            first=next(iter(cases()))
            save(root/(first+"-good.started"),{"case":first,"variant":"good"})
            def fake(case,draft,*,model,variant):
                calls.append((case["id"],variant))
                return {"scope":"synthetic","case":case["id"],"case_hash":digest(case),
                    "variant":variant,"score":{"detected":True,"missed":[]},"seconds":0.1,
                    "qualified":False,"canonical":False}
            with patch("scripts.saga_qualification.assess",side_effect=fake):
                result=run_suite(root,model=None,profile=profile)
                self.assertEqual(len(calls),11)
                self.assertEqual(result["completed"],12)
                self.assertEqual(result["positive_controls_valid"],5)
                self.assertEqual(result["negative_controls_detected"],6)
                self.assertEqual(result["invalid"],[{"case":first,"variant":"good"}])
                self.assertFalse(result["qualified"])
                self.assertEqual(run_suite(root,model=None,profile=profile),result)
                self.assertEqual(len(calls),11)
                with self.assertRaises(ValueError):run_suite(root,model=None,profile={"other":"model"})
