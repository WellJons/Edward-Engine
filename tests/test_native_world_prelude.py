"""Durable private remote NPC prelude: explicit stage, review, replay, no Ed writes."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core import native_session_store as store
from core.turns import digest
from scripts import native_world_prelude as world
from scripts import native_continuous as runner


def stage_packet():
    old={"sha256":"a"*64,"packet":{"scope":"synthetic","minute":10}}
    new={"sha256":"c"*64,"packet":{"scope":"synthetic","minute":11}}
    head={"commit":"b"*64,"pair":{"packet":{"world":old}}}
    option={"kind":"remote_initiative","id":"d"*64,"args":{"actor":"Oren"}}
    agenda_payload={"scope":"synthetic","status":"ready",
                    "boundary":"continue_world","base":old["sha256"],
                    "options":[option]}
    agenda={"packet":agenda_payload,"hash":digest(agenda_payload)}
    staged={"packet":{"base":old["sha256"],"world":new,"entries":[]},
            "sha256":"e"*64}
    proposed={"packet":{"kind":"remote_initiative","choice":option["id"],
                        "base":old["sha256"],"agenda_hash":agenda["hash"],
                        "status":"candidate_needs_director_review",
                        "publication_allowed":False,
                        "result":{"step":{"human_steps":0,"actor":"Oren"},
                                  "candidate":staged}}}
    proposed["hash"]=digest(proposed["packet"])
    return head,agenda,proposed,staged


class NativePrivateWorldStageTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/"native"
        self.head,self.agenda,self.proposal,self.staged=stage_packet()
        self.patches=[
            patch.object(store,"current",return_value=self.head),
            patch.object(store,"lookup",return_value=None),
            patch("integrations.adventure_agenda.discover",return_value=self.agenda),
            patch("integrations.adventure_agenda.stage",return_value=self.proposal),
            patch.object(world,"_candidate",return_value=self.staged)]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def test_preview_stages_private_original_actor_but_never_advances_head(self):
        preview=world.discover(self.root)
        self.assertEqual(["remote_initiative"],[o["kind"] for o in preview["options"]])
        self.assertFalse(preview["publication_allowed"])
        step=world.stage(self.root,"second","d"*64,
                         reviewer="Trusted human director")
        self.assertEqual("needs_world_review",step["status"])
        self.assertFalse(step["publication_allowed"])
        self.assertFalse((self.root/"HEAD.json").exists())
        self.assertEqual(step,world.stage(self.root,"second","d"*64,
                                          reviewer="Trusted human director"))
        with self.assertRaises(ValueError):
            world.stage(self.root,"second","f"*64,
                        reviewer="Trusted human director")
        with self.assertRaisesRegex(ValueError,"awaits independent review"):
            world.verified(self.root,"second")
        self.assertFalse((self.root/"commits"/("b"*64+".json")).exists())

    def test_review_binds_exact_world_only_and_future_player_action_uses_it(self):
        world.stage(self.root,"second","d"*64,reviewer="Trusted human director")
        def native_approval(stage,*,base,world_hash,reviewed_hashes,boundary,evidence,scope):
            self.assertEqual(self.staged,stage)
            self.assertEqual(self.head["pair"]["packet"]["world"],base)
            self.assertEqual("c"*64,world_hash)
            self.assertEqual({},reviewed_hashes)
            self.assertEqual("continue_world",boundary)
            packet={"evidence":evidence,"visible":[]}
            return {"packet":packet,"sha256":digest(packet)}
        with patch("integrations.adventure_turn_review.approve_autonomous",
                   side_effect=native_approval):
            with self.assertRaises(ValueError):
                world.review(self.root,"second",world_hash="f"*64,
                             evidence="Independently checked native actor resolution.")
            ready=world.review(self.root,"second",world_hash="c"*64,
                               evidence="Independently checked native actor resolution.")
            self.assertEqual("reviewed_remote_world_ready",ready["status"])
            self.assertEqual("c"*64,world.verified(self.root,"second")["world"]["sha256"])
            self.assertEqual(ready,world.review(self.root,"second",
                 world_hash="c"*64,
                 evidence="Independently checked native actor resolution."))
            with self.assertRaises(ValueError):
                world.review(self.root,"second",world_hash="c"*64,
                    evidence="A different reviewer pretends this same candidate was checked.")
            fake_packet={"world":{"sha256":"f"*64},
                         "action":"Inspect the gate.","revision":2,
                         "entries":[{"entry":{"id":100,"kind":"scene_resolution"},
                                     "hash":"c"*64}]}
            fake_candidate={"packet":fake_packet,
                            "sha256":digest(fake_packet)}
            with patch("scripts.native_turn.propose",return_value=fake_candidate) as propose:
                with patch("integrations.adventure_turn_review.validate_candidate",
                           return_value=fake_candidate["packet"]):
                    with patch.object(runner,"_check_native_prelude_extension",return_value=True):
                        answer=runner.propose(self.root,"second","Inspect the gate.")
            self.assertEqual("needs_director_review",answer["status"])
            self.assertEqual("c"*64,propose.call_args.kwargs[
                "reviewed_remote_world"]["sha256"])
            self.assertEqual("Inspect the gate.",propose.call_args.args[0])
            self.assertFalse((self.root/"HEAD.json").exists())

    def test_explicit_rejection_keeps_original_world_and_allows_next_ed_action(self):
        world.stage(self.root,"second","d"*64,reviewer="Independent director")
        rejected=world.reject(self.root,"second",
            evidence="Actual remote action was not authorized by independent review.")
        self.assertEqual("remote_world_rejected",rejected["status"])
        self.assertFalse(rejected["publication_allowed"])
        self.assertIsNone(world.verified(self.root,"second"))
        self.assertEqual(rejected,world.reject(self.root,"second",
            evidence="Actual remote action was not authorized by independent review."))
        with self.assertRaises(ValueError):
            world.reject(self.root,"second",
                evidence="A different reviewer rejects for different reasons.")
        with self.assertRaises(ValueError):
            world.review(self.root,"second",world_hash="c"*64,
                evidence="Ignore the earlier rejected remote event and force approval.")
        with self.assertRaises(ValueError):
            world.stage(self.root,"second","d"*64,reviewer="Independent director")
        fake_packet={"world":{"sha256":"f"*64},
                     "action":"Inspect the gate.","revision":2,
                     "entries":[{"entry":{"id":12,"kind":"scene_resolution"},
                                 "hash":"c"*64}]}
        fake_candidate={"packet":fake_packet,"sha256":digest(fake_packet)}
        with patch("scripts.native_turn.propose",return_value=fake_candidate) as propose:
            with patch("integrations.adventure_turn_review.validate_candidate",
                       return_value=fake_packet):
                answer=runner.propose(self.root,"second","Inspect the gate.")
        self.assertEqual("needs_director_review",answer["status"])
        self.assertIsNone(propose.call_args.kwargs["reviewed_remote_world"])
        self.assertFalse((self.root/"HEAD.json").exists())

    def test_private_inspection_is_exact_ledger_evidence_not_player_output(self):
        world.stage(self.root,"second","d"*64,reviewer="Trusted independent director")
        previous={"minute":10,"player":"Ed"}
        after={"minute":11,"player":"Ed"}
        events=[{"id":11,"kind":"offscreen_intention","actor":"Oren",
                 "location_id":"storehouse","text":"Oren delays the transport."}]
        with patch("integrations.adventure_talemate_checkpoint.native_journal",
                   side_effect=[(previous,[{"id":10}]),(after,[{"id":10},{"id":11}])]):
            with patch("integrations.adventure_talemate_checkpoint.match_journal_extension",
                       return_value=events):
                inspected=world.inspect(self.root,"second")
        self.assertTrue(inspected["private"])
        self.assertFalse(inspected["publication_allowed"])
        self.assertEqual("original_native_ledger",inspected["source"])
        self.assertEqual(events[0]["text"],inspected["events"][0]["text"])
        self.assertEqual("c"*64,inspected["world_sha256"])
        self.assertFalse((self.root/"HEAD.json").exists())

    def test_forgeries_rejected_and_world_does_not_commit_without_real_ed(self):
        world.stage(self.root,"second","d"*64,reviewer="Director")
        with self.assertRaises(ValueError):
            world.review(self.root,"second",world_hash="c"*64,evidence="short")
        p=world._file(self.root,"second","world-candidate")
        corrupted=store._read(p)
        corrupted["choice"]="f"*64
        store._atomic_json(p,corrupted)
        with patch.object(world,"_candidate",side_effect=ValueError("forged")):
            with self.assertRaises(ValueError):
                world.stage(self.root,"second","d"*64,reviewer="Director")
        self.assertFalse((self.root/"HEAD.json").exists())


if __name__=="__main__":
    unittest.main()
