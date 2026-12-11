"""Use original Adventure RosterManager/WorldLedger for a sourced NPC."""
import copy
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_NATIVE_DEBUT") == "1",
                     "Requires pinned Adventure/Concordia fixture checkout")
class NativeNpcDebutTests(unittest.TestCase):
    def test_sourced_new_actor_uses_original_subminds_and_checkpoint(self):
        from scripts.native_session_rehearsal import initial, factory, snapshot, turn, close, FIRST
        from integrations.adventure_npc_debut import stage
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_talemate_scene import _entry
        from core.turns import digest
        actions = [FIRST]
        session = initial(actions)
        fresh = None
        try:
            turn(session, FIRST, actions)
            base = snapshot(session)
            retained = copy.deepcopy(base)
            sim = session[0]
            self.assertIsNone(sim.ledger.get_npc("Kesra"))
            log = sim.ledger.get_narrative_log()
            source = next(_entry(e) for e in log if e["kind"] == "scene_resolution")
            character = {"name": "Kesra",
                         "role_summary": "Wounded caravan scout with ink-stained hands",
                         "goal": "Find a missing courier and recover a personal letter.",
                         "traits": "Soft-spoken; jokes under stress; counts every exit.",
                         "location_id": source["location_id"], "tier": "hot",
                         "relationships": {"Tarin": "He carried her from a burning camp."},
                         "formative_memories": [
                             "A camp fire burned her childhood home.",
                             "The missing courier protected her family."],
                         "faction": "", "secret": "She kept a letter from the flames.",
                         "wound": "She is afraid she failed her family."}
            candidate = stage(base, source_id=source["id"],
                              source_hash=digest(source), profile=character,
                              reviewer="Independent scene and individually created NPC verified",
                              scope="synthetic")
            p = candidate["packet"]
            self.assertFalse(p["publication_allowed"])
            self.assertEqual(base, retained)
            self.assertIsNone(sim.ledger.get_npc("Kesra"))
            fresh = restore(p["world"], factory=lambda: factory([]), scope="synthetic")
            npc = fresh[0].ledger.get_npc("Kesra")
            self.assertIsNotNone(npc)
            self.assertEqual(character["goal"], npc.goal)
            self.assertEqual(character["formative_memories"], npc.formative_memories)
            self.assertTrue(npc.sub_minds)
            self.assertEqual(character["secret"], npc.secret)
            self.assertFalse(any(e["kind"]=="player_action" and e["id"]>source["id"]
                                 for e in fresh[0].ledger.get_narrative_log()))
            with self.assertRaises(ValueError):
                stage(p["world"], source_id=source["id"],
                      source_hash=digest(source), profile=character,
                      reviewer="Same reviewed source should not duplicate NPC", scope="synthetic")
        finally:
            if fresh is not None:
                close(fresh)
            close(session)


if __name__ == "__main__":
    unittest.main()
