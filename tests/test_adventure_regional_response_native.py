"""Native end-to-end remote news -> addressed NPC choice on a disposable fork."""
import copy
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_REGIONAL_RESPONSE") == "1",
                     "Run with pinned native Concordia/Deep Time checkout")
class NativeRegionalResponseTests(unittest.TestCase):
    def test_delivered_famine_report_can_prompt_one_independent_npc_step(self):
        from scripts.native_session_rehearsal import initial, factory, snapshot, close
        from integrations.engine_capabilities import (
            request, resolve, stage_selected_macro_report)
        from integrations.adventure_agenda import discover, stage
        from integrations.adventure_regional_response import opportunities
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_turn_review import _native_ledger
        source = initial([])
        returned = None
        try:
            sim, _, _, notice, macro = source
            polity = sorted(macro._context.planet.civ.polities)[0]
            macro._context.planet.civ.polities[polity].food_ratio = 0.6
            initial_state = snapshot(source)
            old = copy.deepcopy(initial_state)
            brief = request("politics", scope="synthetic")
            sel = resolve(brief, {"request_hash": brief["hash"],
                                  "choice": "polity-crises",
                                  "reason": "Deliver a genuine native famine notice privately."})
            recipient = "integration-test-session-r"
            sender = "integration-test-session-s"
            dispatch = stage_selected_macro_report(
                brief, sel, base=initial_state, world_hash=initial_state["sha256"],
                boundary="continue_world", scope="synthetic", sender=sender,
                recipient=recipient, minutes=30, polity=polity,
                authorized_sender=sender)
            reported = dispatch["packet"]["candidate"]["packet"]["world"]
            self.assertEqual(initial_state, old)
            self.assertEqual("", notice.received(recipient))
            returned = restore(reported, factory=lambda: factory([]), scope="synthetic")
            offers = opportunities(returned, scope="synthetic")
            self.assertEqual(1, len(offers))
            self.assertEqual("Tarin", offers[0]["actor"])
            self.assertEqual(recipient, offers[0]["recipient"])
            agenda = discover(reported, boundary="continue_world", scope="synthetic")
            choices = [x for x in agenda["packet"]["options"]
                       if x["kind"] == "regional_report_response"]
            self.assertEqual(1, len(choices))
            staged = stage(reported, agenda, choice=choices[0]["id"],
                           reviewer="The native addressed report is independently checked",
                           scope="synthetic")
            proposal = staged["packet"]["result"]["packet"]
            self.assertEqual("Tarin", proposal["actor"])
            self.assertFalse(proposal["publication_allowed"])
            self.assertEqual(0, proposal["step"]["human_steps"])
            next_state = proposal["candidate"]["packet"]["world"]
            a = _native_ledger(reported["packet"])
            b = _native_ledger(next_state["packet"])
            for field in ("player_location_id", "player_inventory", "player_status"):
                self.assertEqual(a[field], b[field])
            other = restore(next_state, factory=lambda: factory([]), scope="synthetic")
            try:
                self.assertEqual([], opportunities(other, scope="synthetic"))
                observed = str(other[0].roster.get_live_entity("Tarin").get_all_context()
                               if hasattr(other[0].roster.get_live_entity("Tarin"), "get_all_context")
                               else other[0].observation_queue.get_all().get("Tarin", []))
                self.assertNotIn("REMOTE_PRIVATE_SESSION_478", observed)
            finally:
                close(other)
        finally:
            if returned is not None:
                close(returned)
            close(source)


if __name__ == "__main__":
    unittest.main()
