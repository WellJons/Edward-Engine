"""Pinned native treaty state checkpoint -> private director receipt -> restore."""
import copy
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_NATIVE_POLITICS")=="1",
                     "Requires pinned Concordia native Deep Time/Adventure")
class NativeMacroTreatyReviewTests(unittest.TestCase):
    def test_signed_native_treaty_is_reviewable_but_not_known_to_ed(self):
        from examples.deep_time.world import publishing
        from scripts.native_session_rehearsal import initial,snapshot,close,factory
        from integrations.adventure_macro import MacroBinding
        from integrations.adventure_macro_treaties import (
            scan_session,stage,STATE_KEY)
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_agenda import discover
        session=initial([])
        resumed=None
        try:
            sim,stock,routes,notices,old_macro=session
            old_macro.close()
            macro=MacroBinding(sim.ledger,minutes_per_cycle=60,
                               scope="synthetic",treaties_enabled=True)
            session=(sim,stock,routes,notices,macro)
            planet=macro._context.planet
            names={key:p.name for key,p in planet.civ.polities.items()}
            a,b=sorted(names)[:2]
            self.assertIsNotNone(planet.treaties.propose(a,b,names,tick=0))
            self.assertIsNotNone(planet.treaties.answer(b,True,tick=0))
            publishing.publish_state(macro._context.bus,planet,
                                      "Diagnostic treaty publication")
            initial_offer=scan_session(session,scope="synthetic")
            self.assertIsNotNone(initial_offer)
            checkpoint=snapshot(session)
            retained=copy.deepcopy(checkpoint)
            agenda=discover(checkpoint,boundary="continue_world",scope="synthetic")
            choices=[x for x in agenda["packet"]["options"]
                     if x["kind"]=="native_macro_treaty_review"]
            self.assertEqual(1,len(choices))
            candidate=stage(checkpoint,initial_offer,
                    reviewer="Independent review of the original Deep Time treaty ledger",
                    scope="synthetic")["packet"]
            self.assertFalse(candidate["publication_allowed"])
            self.assertEqual(checkpoint,retained)
            self.assertNotIn(STATE_KEY,sim.ledger.to_dict()["world_facts"])
            resumed=restore(candidate["world"],
                        factory=lambda:factory([]),scope="synthetic")
            final=resumed[0].ledger
            self.assertEqual(initial_offer["packet"]["record_hash"],
                             final.to_dict()["world_facts"][STATE_KEY])
            self.assertIsNone(scan_session(resumed,scope="synthetic"))
            self.assertNotIn("historical_public_treaty_record",
                str(resumed[0].observation_queue.get_all().get(
                    final.player_name,())))
            self.assertEqual(sim.ledger.player_location_id,
                             final.player_location_id)
        finally:
            if resumed is not None: close(resumed)
            close(session)


if __name__=="__main__":
    unittest.main()
