"""Sealed Talemate proposal -> exact reviewed Adventure NPC fields (no model)."""
import copy
import unittest

from core.turns import digest
from integrations.adventure_talemate_debut import project_profile


def seal(packet):
    return {"packet": copy.deepcopy(packet), "hash": digest(packet)}


def sample():
    brief = seal({"scope": "synthetic", "world": "a" * 64,
                  "source": {"id": 5, "location_id": "river_station",
                             "text": "Someone came to the river gate."},
                  "location_id": "river_station", "existing_names": [
                      "Tarin", "Diagnostic traveler"], "reviewer": "Independent source review",
                  "status": "generation_brief", "publication_allowed": False})
    native = {"name": "Kesra",
              "description": "A scout from the road with torn gloves and tired eyes.",
              "attributes": {"goal": "Find a missing courier before the ferry closes.",
                             "memory_1": "I escaped a fire when I was young.",
                             "memory_2": "A stranger once hid me from pursuers.",
                             "secret": "I kept a letter the courier sought.",
                             "wound": "I fear letting another dependent down."},
              "dialogue_instructions": "Speaks softly; avoids names; listens for footsteps.",
              "example_dialogue": ["Kesra: Did anyone come through the gate?"]}
    proposal = seal({"scope": "synthetic", "brief_hash": brief["hash"],
                     "native": native, "status": "proposal_only",
                     "world_changed": False, "publication_allowed": False})
    return brief, proposal


class TalemateDebutProjectionTests(unittest.TestCase):
    def test_native_data_used_verbatim_without_fabricated_world_facts(self):
        brief, proposal = sample()
        character = project_profile(brief, proposal, tier="hot")
        self.assertEqual("Kesra", character["name"])
        self.assertEqual(proposal["packet"]["native"]["description"],
                         character["role_summary"])
        self.assertEqual(proposal["packet"]["native"]["attributes"]["goal"],
                         character["goal"])
        self.assertEqual(2, len(character["formative_memories"]))
        self.assertEqual({}, character["relationships"])
        self.assertEqual("river_station", character["location_id"])
        self.assertEqual("hot", character["tier"])

    def test_no_identity_collision_or_unsourced_goal(self):
        for mode in ("existing", "no_goal", "no_memory", "tamper", "many", "tier"):
            brief, proposal = sample()
            if mode == "existing":
                proposal["packet"]["native"]["name"] = "Tarin"
            elif mode == "no_goal":
                del proposal["packet"]["native"]["attributes"]["goal"]
            elif mode == "no_memory":
                del proposal["packet"]["native"]["attributes"]["memory_1"]
                del proposal["packet"]["native"]["attributes"]["memory_2"]
            elif mode == "tamper":
                proposal["packet"]["native"]["description"] = "A royal immortal."
            elif mode == "many":
                proposal["packet"]["native"]["attributes"].update({
                    f"misc_{i}": "Unrelated" for i in range(13)})
            elif mode == "tier":
                proposal["packet"]["native"]["attributes"]["goal"] = ""
            if mode != "tamper":
                proposal["hash"] = digest(proposal["packet"])
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                project_profile(brief, proposal, tier="hot")

    def test_private_guard_and_input_purity(self):
        brief, proposal = sample()
        before = copy.deepcopy((brief,proposal))
        with self.assertRaises(ValueError):
            project_profile(brief, proposal, tier="god")
        profile = project_profile(brief, proposal, tier="cold")
        self.assertEqual((brief,proposal), before)
        self.assertNotIn("publisher", profile)


if __name__ == "__main__":
    unittest.main()
