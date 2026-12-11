"""Astra bridge is the AI surface for saved native Ed turns, not a world writer."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.turns import digest
from providers.astra.client import ProviderPending,ProviderError
from test_astra_native_scene import FakeAstra,fixture_pair
from scripts import native_continuous as runner


class NativeAstraDurabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/"native-runtime"
        self.pair=fixture_pair(two=True)
        self.client=FakeAstra()
        self.validate=patch(
            "integrations.adventure_talemate_checkpoint.validate_session",
            side_effect=lambda pair:pair["packet"])
        self.validate.start()
        self.addCleanup(self.validate.stop)
        self.pair_patch=patch.object(runner,"_astra_pair",return_value=self.pair)
        self.pair_patch.start()
        self.addCleanup(self.pair_patch.stop)

    def fake_reply(self):
        p=self.pair["packet"]["turns"][-1]
        return {"turn_hash":p["hash"],"blocks":[
            {"id":4,"text":"У переправы капитан наблюдает за берегом."},
            {"id":5,"text":"— I am the captain. — Oren."}]}

    def test_submit_collect_review_and_readout_with_resume(self):
        report=runner.astra_submit(self.root,"second","unused",client=self.client)
        self.assertEqual("queued",report["state"])
        pending=runner.astra_collect(self.root,"second","unused",client=self.client)
        self.assertEqual("astra_pending",pending["status"])
        self.assertFalse(pending["publication_allowed"])
        self.client.response=self.fake_reply()
        collected=runner.astra_collect(self.root,"second","unused",client=self.client)
        self.assertEqual("needs_independent_review",collected["status"])
        self.assertEqual(collected,runner.astra_collect(self.root,"second","unused",
                                                       client=self.client))
        preview=runner.astra_preview(self.root,"second")
        self.assertEqual("unreviewed_operator_preview",preview["status"])
        self.assertEqual(collected["draft_hash"],preview["draft_hash"])
        with self.assertRaises(ValueError):
            runner.astra_readout(self.root,"second")
        with self.assertRaises((ValueError,ProviderError)):
            runner.astra_approve(self.root,"second",
                reviewed_hash="b"*64,
                evidence="I read every scene and verified that Ed decides for himself.")
        published=runner.astra_approve(self.root,"second",
            reviewed_hash=collected["draft_hash"],
            evidence="Independent operator verified all events, source speech and Ed autonomy.")
        self.assertEqual("approved_readout",published["status"])
        self.assertEqual(published,runner.astra_readout(self.root,"second"))
        self.assertEqual(published,runner.astra_approve(self.root,"second",
            reviewed_hash=collected["draft_hash"],
            evidence="Independent operator verified all events, source speech and Ed autonomy."))
        with self.assertRaises(ValueError):
            runner.astra_approve(self.root,"second",
                reviewed_hash=collected["draft_hash"],
                evidence="A different operator approved a new unrelated draft without evidence.")
        self.assertEqual(1,len(self.client.sent))

    def test_local_style_feedback_changes_future_not_queued_astra_prompt(self):
        self.client.response=self.fake_reply()
        runner.astra_submit(self.root,"second","unused",client=self.client)
        collected=runner.astra_collect(self.root,"second","unused",client=self.client)
        runner.astra_approve(self.root,"second",
            reviewed_hash=collected["draft_hash"],
            evidence="Operator checked NPC decisions, world causality and Ed's choice boundaries.")
        feedback=runner.astra_feedback(self.root,"second",rating=2,
                                      chosen=["too_bookish","forced_drama"])
        self.assertEqual("style_feedback_saved",feedback["status"])
        self.assertIn("too_bookish",
                      {x["tag"] for x in feedback["next_style_profile"]["avoid"]})
        # Same request remains bound to its original frozen prompt even
        # after personal ratings have changed.
        runner.astra_submit(self.root,"second","unused",client=self.client)
        self.assertEqual(1,len(self.client.sent))
        with self.assertRaises(ValueError):
            runner.astra_feedback(self.root,"second",rating=5,
                                  chosen=["good_dialogue"])
        from test_astra_native_scene import fixture_pair
        earlier=fixture_pair(two=False)
        with patch.object(runner,"_astra_pair",return_value=earlier):
            runner.astra_submit(self.root,"first","unused",client=self.client)
        self.assertEqual(2,len(self.client.sent))
        prompts=[json.loads(item[0].rsplit("\n",1)[-1])
                 for item in self.client.sent.values()]
        adapted=[view for view in prompts if "style_feedback" in view]
        self.assertEqual(1,len(adapted))
        prompt=json.dumps(adapted[0],ensure_ascii=False)
        self.assertIn("Не пересказывай случившееся",prompt)
        self.assertIn("Не создавай неожиданные угрозы",prompt)
        self.assertNotIn("hidden_npc_dossier",prompt)
        self.assertFalse((self.root/"HEAD.json").exists())

    def test_rejected_unapproved_draft_can_teach_style_but_not_be_praised(self):
        self.client.response=self.fake_reply()
        runner.astra_submit(self.root,"second","unused",client=self.client)
        runner.astra_collect(self.root,"second","unused",client=self.client)
        with self.assertRaises(ValueError):
            runner.astra_readout(self.root,"second")
        with self.assertRaises(ValueError):
            runner.astra_feedback(self.root,"second",rating=5,
                                  chosen=["good_dialogue"])
        record=runner.astra_feedback(self.root,"second",rating=2,
                                      chosen=["too_bookish","forced_drama"])
        self.assertEqual("style_feedback_saved",record["status"])
        with self.assertRaises(ValueError):
            runner.astra_feedback(self.root,"second",rating=2,
                                  chosen=["flat_npcs"])
        self.assertFalse((self.root/"HEAD.json").exists())
        self.assertEqual([],list((self.root/"commits").iterdir()))

    def test_immutable_draft_and_original_native_game_state_separated(self):
        self.client.response=self.fake_reply()
        runner.astra_submit(self.root,"second","unused",client=self.client)
        runner.astra_collect(self.root,"second","unused",client=self.client)
        from providers.astra.native_scene import request_id
        ident=request_id(self.pair)
        path=self.root/"astra"/(ident+".draft.json")
        self.assertTrue(path.is_file())
        original=path.read_text(encoding="utf-8")
        self.client.response={"turn_hash":"tampered","blocks":[]}
        runner.astra_collect(self.root,"second","unused",client=self.client)
        self.assertEqual(original,path.read_text(encoding="utf-8"))
        self.assertFalse((self.root/"HEAD.json").exists())
        self.assertEqual([],list((self.root/"commits").iterdir()))
        self.assertEqual([],list((self.root/"pairs").iterdir()))


if __name__=="__main__":
    unittest.main()
