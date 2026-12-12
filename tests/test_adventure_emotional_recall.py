"""Reviewed NPC commitments survive unrelated memories without omniscience."""
import json
import unittest
from integrations.adventure_emotions import (
    DEVELOPMENT_TAG, current_developments, relevant_developments)


def development(topic, source_id, interpretation):
    return DEVELOPMENT_TAG + json.dumps(
        {"topic": topic, "source_id": source_id,
         "interpretation": interpretation}, sort_keys=True)


class PrivateBank:
    def __init__(self, rows, lookups):
        self.rows = list(rows)
        self.lookups = lookups
        self.queries = []

    def scan(self, callback):
        return [r for r in self.rows if callback(r)]

    def retrieve_associative(self, *, query, limit):
        self.queries.append(query)
        return self.lookups.get(query, [])[:limit]


class PersonalContinuityTests(unittest.TestCase):
    def test_old_earned_oath_survives_daily_churn_with_native_retrieval(self):
        oath = development("commitment: river guard", 5,
                           "I will never abandon the guards who saved me.")
        chatter = [development(f"belief: lesson-{i}", i+6, f"Lesson {i}")
                   for i in range(10)]
        bank = PrivateBank([oath, *chatter], {
            "The river guard returns": [oath, chatter[-1]]})
        chosen = relevant_developments(bank, ["The river guard returns"], limit=4)
        self.assertIn(oath, chosen)
        self.assertEqual(oath, chosen[0])
        self.assertEqual(4, len(chosen))
        self.assertEqual(["The river guard returns"], bank.queries)

    def test_superseded_belief_never_revives_from_similarity(self):
        old = development("belief: captain", 4, "I trust the captain.")
        new = development("belief: captain", 12, "I no longer trust the captain.")
        other = development("commitment: daughter", 3, "I protect my daughter.")
        bank = PrivateBank([old, other, new], {"The captain speaks": [old, new]})
        selected = relevant_developments(bank, ["The captain speaks"], limit=2)
        self.assertNotIn(old, selected)
        self.assertEqual([new, other], selected)
        self.assertEqual([new, other], current_developments(bank))

    def test_unrelated_observations_keep_latest_obligation(self):
        oath = development("commitment: elder", 2, "Keep my oath to the elder.")
        spam = [development(f"belief: task-{i}", 10+i, "Practice") for i in range(9)]
        bank = PrivateBank([oath, *spam], {"Hammers strike": []})
        selected = relevant_developments(bank, ["Hammers strike"], limit=4)
        self.assertIn(oath, selected)
        self.assertEqual(4, len(selected))

    def test_full_associative_budget_does_not_evict_own_commitment(self):
        old=development("commitment: elder",2,"Keep the original promise.")
        updated=development("commitment: elder",9,"The promise now has a different condition.")
        ordinary=[development(f"belief: routine-{i}",10+i,"Practice") for i in range(10)]
        bank=PrivateBank([old,updated,*ordinary],{"Ordinary day":ordinary})
        selected=relevant_developments(bank,["Ordinary day"],limit=4)
        self.assertEqual([*ordinary[:3],updated],selected)
        self.assertNotIn(old,selected)
        self.assertEqual(["Ordinary day"],bank.queries)

    def test_invalid_budget_is_rejected(self):
        with self.assertRaises(ValueError):
            relevant_developments(PrivateBank([], {}), [], limit=99)


if __name__ == "__main__":
    unittest.main()
