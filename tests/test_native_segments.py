"""Global source chain remains intact beyond the original 256 turn bound."""
import copy
import unittest
from unittest.mock import patch
from core.turns import digest
from integrations.adventure_talemate_checkpoint import (
    _session_turns,segment_turns,next_segment,validate_segment_extension,
)
from integrations.adventure_narrative_context import checked_context


def turn(i):
    def entry(n,kind,text):
        return {"id":n,"kind":kind,"actor":"Hero","location_id":"gate",
                "clock":str(i),"tick":i,"text":text}
    p={"scope":"synthetic","run_id":"integration-test-segment","viewer":"Hero",
        "minute":i*5,"revision":i,
        "action":entry(2*i-1,"player_action","Chosen action "+str(i)),
        "consequences":[entry(2*i,"scene_resolution","Reviewed event "+str(i))]}
    return {"packet":p,"hash":digest(p)}


class SegmentTests(unittest.TestCase):
    def test_real_256_boundary_and_next_rollover(self):
        turns=[turn(i) for i in range(1,514)]
        for end in (256,512):
            old=turns[:end]
            segment=None if end==256 else {
                "first_revision":257,"previous_pair":"a"*64,"previous_turn":turns[255]["hash"],
                "previous_minute":turns[255]["packet"]["minute"],"prefix_hash":digest(turns[:256])}
            packet={"turns":old,"segment":segment}
            base={"packet":packet,"sha256":"b"*64}
            with patch("integrations.adventure_talemate_checkpoint.validate_session",return_value=packet):
                anchor,rollover=next_segment(base)
            self.assertTrue(rollover)
            self.assertEqual(anchor["first_revision"],end+1)
            self.assertEqual(anchor["previous_pair"],base["sha256"])
            self.assertEqual(segment_turns(turns[:end+1],anchor),[turns[end]])
            context={"scope":"synthetic","turn":turns[end],"prior":old}
            self.assertEqual(checked_context({"packet":context,"hash":digest(context)})["prior"],old)
            bad=anchor|{"previous_minute":0}
            with self.assertRaises(ValueError):segment_turns(turns[:end+1],bad)
            bad=anchor|{"prefix_hash":"c"*64}
            with self.assertRaises(ValueError):segment_turns(turns[:end+1],bad)
        with self.assertRaises(ValueError):_session_turns(turns)
        self.assertEqual(len(_session_turns(turns,limit=None)),513)
    def test_global_revision_gap_is_not_a_valid_segment(self):
        turns=[turn(1),turn(3)]
        context={"scope":"synthetic","turn":turns[-1],"prior":turns[:-1]}
        with self.assertRaises(ValueError):checked_context({"packet":context,"hash":digest(context)})
    def test_segment_anchor_does_not_authorize_rewritten_full_history(self):
        old=[turn(1),turn(2)]
        base={"packet":{"turns":old,"native_scene":{"history":[]}},"sha256":"a"*64}
        changed=copy.deepcopy(old)
        changed[0]["packet"]["action"]["text"]="Rewritten history."
        changed[0]["hash"]=digest(changed[0]["packet"])
        data={"turns":[*changed,turn(3)],"native_scene":{"history":[]}}
        with patch("integrations.adventure_talemate_checkpoint.validate_session",return_value=data), \
             patch("integrations.adventure_talemate_checkpoint.next_segment",return_value=(None,False)):
            with self.assertRaisesRegex(ValueError,"prefix"):
                validate_segment_extension({"packet":data},base)
