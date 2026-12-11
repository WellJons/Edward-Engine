"""Reject incomplete or forged NPC dossiers before native roster activation."""
import copy
import unittest
from integrations.adventure_npc_debut import validate_profile


def profile():
    return {"name": "Kesra", "role_summary": "Wounded caravan scout with ink-stained hands",
            "goal": "Find the missing courier and recover a personal letter.",
            "traits": "Speaks softly, jokes defensively, counts exits.",
            "location_id": "river_station", "tier": "hot",
            "relationships": {"Tarin": "Owes Tarin for a past rescue."},
            "formative_memories": ["A fire destroyed the scout's family tent.",
                                  "The missing courier once saved her life."],
            "faction": "", "secret": "Hid the letter after the fire.",
            "wound": "Terrified of failing someone who trusts her."}


class ReviewedNpcDebutTests(unittest.TestCase):
    def test_native_personal_record_requires_finite_specific_profile(self):
        p = profile()
        cloned = validate_profile(p)
        self.assertEqual(p, cloned)
        self.assertIsNot(p, cloned)
        cloned["relationships"]["Tarin"] = "changed"
        self.assertNotEqual(p, cloned)

    def test_prevent_identity_without_goal_memories_or_individual_traits(self):
        base = profile()
        attempts = []
        bad = copy.deepcopy(base); bad["name"] = " "; attempts.append(bad)
        bad = copy.deepcopy(base); bad["goal"] = ""; attempts.append(bad)
        bad = copy.deepcopy(base); bad["traits"] = ""; attempts.append(bad)
        bad = copy.deepcopy(base); bad["formative_memories"] = []; attempts.append(bad)
        bad = copy.deepcopy(base); bad["relationships"]["Tarin"] = ""; attempts.append(bad)
        bad = copy.deepcopy(base); bad["tier"] = "god"; attempts.append(bad)
        bad = copy.deepcopy(base); bad["bonus_magic"] = True; attempts.append(bad)
        for candidate in attempts:
            with self.subTest(candidate=candidate):
                with self.assertRaises(ValueError):
                    validate_profile(candidate)


if __name__ == "__main__":
    unittest.main()
