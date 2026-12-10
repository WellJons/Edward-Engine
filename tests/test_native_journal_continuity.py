import copy
import unittest
from integrations.adventure_talemate_checkpoint import (
    native_journal,match_journal_extension,NATIVE_JOURNAL_LIMIT,
)
from integrations.adventure_checkpoint import _digest


def checkpoint(ids):
    entries=[{"id":i,"text":f"test event {i}"} for i in ids]
    packet={"schema":1,"scope":"synthetic","minute":10,"player":"Test",
            "notices":{"minute":10},"macro":{"minute":10},
            "native_adventure":{"game_masters":{"GM":{"components":{
                "context_components":{"__world_ledger__":{
                    "clock_minutes":10,"player_name":"Test","narrative_log":entries}}}}}}}
    return {"packet":packet,"sha256":_digest(packet)}


class JournalTests(unittest.TestCase):
    def test_native_suffix_overlap(self):
        _,old=native_journal(checkpoint(range(1,2001)))
        _,new=native_journal(checkpoint(range(101,2101)))
        self.assertEqual([e["id"] for e in match_journal_extension(old,new)],list(range(2001,2101)))
        damaged=copy.deepcopy(new)
        damaged[0]["text"]="Changed old source"
        with self.assertRaises(ValueError):
            match_journal_extension(old,damaged)
        _,disjoint=native_journal(checkpoint(range(2001,4001)))
        with self.assertRaises(ValueError):
            match_journal_extension(old,disjoint)
        with self.assertRaises(ValueError):
            match_journal_extension(new,old)
    def test_contiguous_suffix_only(self):
        for ids in ([1,3],[1,1],[2,1],range(5,20),range(1,2002)):
            with self.subTest(ids=ids):
                with self.assertRaises(ValueError):
                    native_journal(checkpoint(ids))
