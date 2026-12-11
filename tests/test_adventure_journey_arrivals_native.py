"""Use original Concordia SimTimeScheduler to deliver a COLD NPC after restore."""
import copy
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_NATIVE_REMOTE")=="1",
                     "Requires pinned Concordia native Adventure runtime")
class NativeJourneyArrivalTests(unittest.TestCase):
    def test_native_arrival_is_private_persistent_and_not_teleportation(self):
        from scripts.native_session_rehearsal import initial,snapshot,close,factory
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_journey_arrivals import opportunities,stage
        from integrations.adventure_agenda import discover
        from integrations.adventure_journeys import transit_id
        session=initial([])
        restored=None
        try:
            sim,_,routes,_,_=session
            w=sim.ledger
            w.advance_clock(1)
            scheduled=routes.journeys.pending()
            self.assertIn("Oren",scheduled)
            trip=scheduled["Oren"]
            self.assertEqual("traveling",trip.status)
            self.assertEqual(transit_id("Oren"),w.get_npc("Oren").location_id)
            before_loc=w.get_location(w.player_location_id).to_dict()
            before_rumors=w.get_rumors()
            offered=opportunities(session,scope="synthetic")
            exact=[x for x in offered if x["actor"]=="Oren"]
            self.assertEqual(1,len(exact))
            self.assertEqual(trip.due,exact[0]["due"])
            base=snapshot(session); original=copy.deepcopy(base)
            agenda=discover(base,boundary="continue_world",scope="synthetic")
            choices=[o for o in agenda["packet"]["options"]
                     if o["kind"]=="native_journey_arrival"
                     and o["args"]["actor"]=="Oren"]
            self.assertEqual(1,len(choices))
            staged=stage(base,actor="Oren",due=trip.due,
                reviewer="Independent native route and traveler arrival review",
                scope="synthetic")["packet"]
            self.assertFalse(staged["publication_allowed"])
            self.assertEqual(0,staged["step"]["human_steps"])
            self.assertEqual(base,original)
            self.assertEqual("Oren",staged["receipt"]["original_native_arrivals"][0]["actor"])
            self.assertEqual(transit_id("Oren"),w.get_npc("Oren").location_id)
            fresh=staged["candidate"]["packet"]["world"]
            restored=restore(fresh,factory=lambda:factory([]),scope="synthetic")
            final=restored[0].ledger
            self.assertEqual(trip.destination,final.get_npc("Oren").location_id)
            self.assertNotIn("Oren",restored[2].journeys.pending())
            self.assertIn("Oren arrived.",final.get_location(trip.destination).recent_events)
            self.assertEqual(before_loc,final.get_location(final.player_location_id).to_dict())
            self.assertEqual(before_rumors,final.get_rumors())
            self.assertNotIn("Oren", [x["actor"] for x in
                                     opportunities(restored,scope="synthetic")])
            self.assertFalse(any(e["kind"]=="player_action" for e in
                final.get_narrative_log() if e["id"]>max((
                    i["id"] for i in w.get_narrative_log()),default=0)))
        finally:
            if restored is not None: close(restored)
            close(session)

    def test_closed_native_road_suspends_arrival_and_reopens_from_remaining_time(self):
        from scripts.native_session_rehearsal import initial,close
        from integrations.adventure_journey_arrivals import opportunities
        session=initial([])
        try:
            sim,_,routes,_,_=session
            w=sim.ledger
            w.advance_clock(1)
            original=routes.journeys.pending()["Oren"]
            self.assertTrue(opportunities(session,scope="synthetic"))
            routes.set_open(original.origin,original.destination,False)
            self.assertEqual("blocked",routes.journeys.pending()["Oren"].status)
            self.assertEqual([],opportunities(session,scope="synthetic"))
            w.advance_clock(11)
            self.assertEqual([],opportunities(session,scope="synthetic"))
            routes.set_open(original.origin,original.destination,True)
            new=routes.journeys.pending()["Oren"]
            self.assertEqual("traveling",new.status)
            self.assertEqual(w.clock_minutes+original.due-original.started,
                             new.due)
            self.assertEqual("Oren",opportunities(session,scope="synthetic")[0]["actor"])
            with self.assertRaises(ValueError):
                opportunities(session,scope="live")
        finally:
            close(session)


if __name__=="__main__":
    unittest.main()
