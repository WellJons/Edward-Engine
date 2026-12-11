"""Private continuation controls; native execution is tested in separate CI."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid
from local_web.store import Store,Conflict
from local_web import native_continuation as c

class ContinuationTests(unittest.TestCase):
    def test_requires_existing_stopped_web_head(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"chat.sqlite3")
            with self.assertRaises(Conflict):c.start(s,boundary="continue_world",reviewer="fixture")
            s.enable_native()
            with self.assertRaises(Conflict):c.start(s,boundary="continue_world",reviewer="fixture")
            s.send("chronicles",str(uuid.uuid4()),"Actual action")
            with self.assertRaisesRegex(Conflict,"pending human action"):
                c.start(s,boundary="continue_world",reviewer="fixture")
    def test_start_is_typed_no_human_action_and_rejects_stale_head(self):
        base={"revision":1,"pair":"pair","bundle":"bundle","world":{"sha256":"world","packet":{"minute":0}}}
        with patch.object(c,"head",return_value=base) as head:
            with self.assertRaises(ValueError):c.start(None,boundary="player_decision",reviewer="fixture")
            session=c.start(None,boundary="continue_world",reviewer="fixture")
            self.assertIsNone(session["packet"]["human_action"])
            self.assertFalse(session["packet"]["publication_allowed"])
            self.assertEqual(c.summary(session)["steps"],0)
            changed=copy.deepcopy(session["packet"]);changed["human_action"]="Wait"
            with self.assertRaises(Conflict):c._read(None,c.seal(changed))
            head.return_value=base|{"pair":"changed"}
            with self.assertRaises(Conflict):c._read(None,session)
    def test_no_automatic_review_or_unbounded_progress(self):
        with patch.object(c,"_read") as read:
            with self.assertRaises(ValueError):
                c.review(None,{}, {},attest=False,world_hash="world",selected={},
                         boundary="player_decision",evidence="Reviewed exact independent consequences")
            read.assert_not_called()
            base={"world":{"packet":{"minute":0}}}
            read.return_value=(base,{"boundary":"player_decision","chain":[]},base["world"])
            with self.assertRaises(Conflict):c.options(None,{})
            read.return_value=(base,{"boundary":"continue_world","chain":[{}]*c.MAX_STEPS},base["world"])
            with self.assertRaises(Conflict):c.options(None,{})
            read.return_value=(base,{"boundary":"continue_world","chain":[]},{"packet":{"minute":60}})
            with self.assertRaises(Conflict):c.options(None,{})
    def test_chain_revalidates_approval_and_never_crosses_player_choice(self):
        w={"sha256":"a","packet":{"minute":0}}
        new={"sha256":"b","packet":{"minute":5}}
        candidate={"packet":{"world":new}}
        a={"packet":{"world":"b","visible":[],"boundary":"player_decision",
                      "evidence":"Fixture review of next meaningful decision"}}
        step={"candidate":candidate,"approval":a}
        with patch.object(c,"approve_autonomous",return_value=a) as approve:
            self.assertEqual(c._context({"world":w},[step]),(new,"player_decision"))
            approve.assert_called_once()
            with self.assertRaises(ValueError):c._context({"world":w},[step,step])
            approve.return_value={"changed":True}
            with self.assertRaises(ValueError):c._context({"world":w},[step])
