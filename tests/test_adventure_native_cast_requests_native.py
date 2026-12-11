"""Original WorldLedger spawn_npc delta request survives native checkpoint."""
import json
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_NATIVE_CAST")=="1",
                     "Requires pinned Concordia Adventure fixture")
class NativeCastRequestTests(unittest.TestCase):
    def test_resolved_native_request_is_retained_and_reaches_creator_brief(self):
        from scripts.native_session_rehearsal import initial, factory, snapshot, close
        from integrations.adventure_native_cast_requests import capture_resolved,pending
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_agenda import discover,stage
        session=initial([])
        other=None
        try:
            w=session[0].ledger
            log=w.get_narrative_log()
            last=log[-1]["id"] if log else 0
            name="Riven Vale"
            self.assertIsNone(w.get_npc(name))
            w.apply_delta({"advance_minutes":5,
                           "spawn_npc":{"name":name,
                                        "location_id":w.player_location_id}},
                          acting_entity="Tarin",
                          narrative_event="Tarin sends for the courier Riven Vale to enter the watch.")
            receipts=capture_resolved(session[0],actor="Tarin",after_id=last,scope="synthetic")
            self.assertEqual(1,len(receipts))
            self.assertEqual(name,receipts[0]["name"])
            self.assertEqual(receipts,pending(w,scope="synthetic"))
            self.assertEqual([],capture_resolved(session[0],actor="Tarin",
                                                after_id=last,scope="synthetic"))
            base=snapshot(session)
            other=restore(base,factory=lambda:factory([]),scope="synthetic")
            self.assertEqual(receipts,pending(other[0].ledger,scope="synthetic"))
            self.assertIsNone(other[0].ledger.get_npc(name))
            agenda=discover(base,boundary="continue_world",scope="synthetic")
            casts=[x for x in agenda["packet"]["options"]
                   if x["kind"]=="native_cast_proposal"]
            self.assertEqual(1,len(casts))
            received=stage(base,agenda,choice=casts[0]["id"],
                reviewer="Independent reviewer confirms actual native casting event",
                scope="synthetic")
            brief=received["packet"]["result"]["packet"]
            self.assertEqual(name,brief["preferred_name"])
            self.assertEqual(receipts[0]["source_id"],brief["source"]["id"])
            self.assertEqual("generation_brief",brief["status"])
            self.assertIsNone(w.get_npc(name))
        finally:
            if other: close(other)
            close(session)


if __name__=="__main__":
    unittest.main()
