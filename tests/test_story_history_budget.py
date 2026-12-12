import json
import unittest

from providers.astra.native_model import pack_visible_history


class StoryHistoryBudgetTests(unittest.TestCase):
    def test_complete_history_is_unchanged(self):
        rows=[{"event":{"id":1,"text":"Первое событие"}},{"event":{"id":2,"text":"Последнее событие"}}]
        expected=json.dumps(rows,ensure_ascii=False,separators=(",",":"),allow_nan=False)
        self.assertEqual(pack_visible_history(rows,len(expected)),expected)

    def test_partial_budget_retains_newest_complete_evidence(self):
        rows=[{"event":{"id":1,"text":"Давнее событие"*10}},{"event":{"id":2,"text":"Последнее событие"}}]
        latest=json.dumps(rows[-1:],ensure_ascii=False,separators=(",",":"),allow_nan=False)
        self.assertEqual(json.loads(pack_visible_history(rows,len(latest))),rows[-1:])
        self.assertEqual(pack_visible_history(rows,1),"")

    def test_skips_oversize_row_without_losing_smaller_sources(self):
        rows=[{"id":1,"text":"a"},{"id":2,"text":"b"*500},{"id":3,"text":"c"}]
        expected=[rows[0],rows[2]]
        room=len(json.dumps(expected,ensure_ascii=False,separators=(",",":")))
        self.assertEqual(json.loads(pack_visible_history(rows,room)),expected)


if __name__=="__main__":
    unittest.main()
