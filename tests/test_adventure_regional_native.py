"""Pinned native Deep Time -> private Adventure ledger -> director agenda."""
import copy
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_REGIONAL_CRISIS") == "1",
                     "Requires pinned native Concordia/Deep Time fixture")
class RegionalNativeTests(unittest.TestCase):
    def test_native_famine_survives_reviewed_checkpoint_without_player_knowledge(self):
        from scripts.native_session_rehearsal import initial, snapshot, close, factory
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_agenda import discover, stage
        from integrations.adventure_regional_events import prepare, _state_key, KIND
        session = initial([])
        reopened = None
        try:
            sim, _, _, _, macro = session
            polity = sorted(macro._context.planet.civ.polities)[0]
            macro._context.planet.civ.polities[polity].food_ratio = 0.6
            base = snapshot(session)
            before = copy.deepcopy(base)
            private = prepare(base, scope="synthetic")
            matching = [e for e in private["packet"]["events"] if e["polity"] == polity]
            self.assertTrue(matching)
            first = matching[0]
            self.assertEqual("active", first["status"])
            agenda = discover(base, boundary="continue_world", scope="synthetic")
            offered = [o for o in agenda["packet"]["options"]
                       if o["kind"] == "regional_crisis_review"
                       and o["args"]["event_id"] == first["event_id"]]
            self.assertEqual(1, len(offered))
            candidate = stage(base, agenda, choice=offered[0]["id"],
                              reviewer="Native source and unchanged player perspective checked",
                              scope="synthetic")
            p = candidate["packet"]["result"]["packet"]
            self.assertFalse(p["publication_allowed"])
            self.assertEqual(base, before)
            self.assertEqual([], [e for e in sim.ledger.get_narrative_log()
                                  if e["kind"] == KIND])
            reopened = restore(p["world"], factory=lambda: factory([]), scope="synthetic")
            saved = reopened[0].ledger
            self.assertEqual(p["receipt"]["event_id"], first["event_id"])
            self.assertIn(_state_key(polity, first["event_id"]), saved.to_dict()["world_facts"])
            self.assertEqual(1, len([e for e in saved.get_narrative_log()
                                     if e["kind"] == KIND]))
            self.assertNotIn(first["event_id"], {e["event_id"] for e in
                prepare(p["world"], scope="synthetic")["packet"]["events"]})
            from integrations.adventure_turn_review import _native_ledger
            initial_world = _native_ledger(base["packet"])
            resumed_world = _native_ledger(p["world"]["packet"])
            for field in ("player_location_id", "player_inventory", "player_status"):
                self.assertEqual(initial_world[field], resumed_world[field])
        finally:
            if reopened is not None:
                close(reopened)
            close(session)


if __name__ == "__main__":
    unittest.main()
