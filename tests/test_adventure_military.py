"""Native aggregate consequences without a second military simulator."""
import importlib.util
import os
import unittest
from core.turns import digest

@unittest.skipUnless(os.getenv("EDWARD_REQUIRE_SCHEDULED_JOURNEYS")=="1"
    and importlib.util.find_spec("concordia") is not None,"Dedicated patched native CI")
class MilitaryTests(unittest.TestCase):
    def test_reviewed_formation_losses_conserve_personnel_and_persist(self):
        from scripts.native_session_rehearsal import initial,snapshot,close,factory
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_talemate_scene import _entry
        from integrations.adventure_military import stage_aftermath,stage_aftermath_report
        from integrations.engine_capabilities import request,resolve,stage_selected_aftermath
        from integrations.adventure_turn_review import approve_autonomous
        from integrations.adventure_talemate_knowledge import export_received_report
        s=initial([])
        other=None
        try:
            sim,res,_,_,_=s
            w=sim.ledger
            loc=w.player_location_id
            fac="ferrymen"
            name="watch_reserve"
            asset="formation_"+name
            w.story.factions[fac].assets.append(asset)
            w.set_world_fact("edward.military.formation."+name,fac+":"+loc)
            holder="site:"+loc+":"+asset
            for key,amount in (("personnel_fit",100),("food",50),("medicine",10)):
                res.ledger.deposit(holder,key,amount,reason="fixture:authored aggregate roster")
            event=w.append_narrative_entry(kind="scene_resolution",actor=w.player_name,
                text="Reviewed fictional aftermath: the reserve has casualties and exhausted provisions.",
                location_id=loc)
            base=snapshot(s)
            kw=dict(source_id=event["id"],source_hash=digest(_entry(event)),formation=name,
                faction=fac,losses={"wounded":12,"missing":3,"dead":5},spent={"food":20,"medicine":2},
                reviewer="fixture:aggregate outcome excludes named characters",scope="synthetic")
            for bad in (kw|{"source_hash":"wrong"},kw|{"losses":{"dead":101}},
                        kw|{"spent":{"food":51}},kw|{"faction":"unknown"},
                        kw|{"losses":{"fit":1}},kw|{"scope":"canonical"}):
                with self.assertRaises(ValueError):
                    stage_aftermath(base,**bad)
            brief=request("military_aftermath",scope="synthetic")
            sel=resolve(brief,{"request_hash":brief["hash"],"choice":"military-aftermath",
                "reason":"Use the existing reviewed fictional formation accounting."})
            result=stage_selected_aftermath(brief,sel,base=base,world_hash=base["sha256"],**kw)["packet"]
            self.assertFalse(result["publication_allowed"])
            self.assertEqual(result["receipt"]["after"],{"fit":80,"wounded":12,"missing":3,"dead":5})
            self.assertEqual(res.ledger.stock(holder,"personnel_fit"),100)
            self.assertEqual(res.ledger.stock(holder,"food"),50)
            self.assertEqual(base["packet"]["physical"],result["world"]["packet"]["physical"])
            self.assertEqual(base["packet"]["minute"],result["world"]["packet"]["minute"])
            other=restore(result["world"],factory=lambda:factory([]),scope="synthetic")
            self.assertEqual(other[1].ledger.stock(holder,"personnel_fit"),80)
            self.assertEqual(other[1].ledger.stock(holder,"personnel_dead"),5)
            self.assertEqual(other[1].ledger.stock(holder,"food"),30)
            self.assertEqual(other[1].ledger.stock(holder,"medicine"),8)
            self.assertTrue(other[1].ledger.is_conserved())
            with self.assertRaisesRegex(ValueError,"already accounted"):
                stage_aftermath(result["world"],**kw)
            self.assertFalse(any("historical_formation_report" in str(v) for v in other[0].observation_queue.get_all().values()))
            report_kw=dict(receipt_hash=digest(result["receipt"]),sender="integration-test-session-s",
                recipient="integration-test-session-r",authorized_sender="integration-test-session-s",
                minutes=30,boundary="continue_world",scope="synthetic")
            with self.assertRaises(ValueError):
                stage_aftermath_report(result["world"],**(report_kw|{"authorized_sender":"invalid"}))
            report=stage_aftermath_report(result["world"],**report_kw)["packet"]
            self.assertEqual(report["step"]["human_steps"],0)
            candidate=report["candidate"]
            p=candidate["packet"]
            approved=approve_autonomous(candidate,base=result["world"],world_hash=p["world"]["sha256"],
                reviewed_hashes={},boundary="continue_world",evidence="fixture:directed historical report",
                scope="synthetic")
            self.assertEqual(approved["packet"]["visible"],[])
            received=restore(p["world"],factory=lambda:factory([]),scope="synthetic")
            try:
                packet=export_received_report(received[3],run_id="integration-test-formation",recipient=report_kw["recipient"],
                    message_id=report["dispatch_id"],scope="synthetic")["packet"]
                self.assertEqual(packet["actor"],"Tarin")
                self.assertIn("historical_formation_report",packet["report"]["claim"])
                self.assertNotIn("fixture:aggregate outcome",packet["report"]["claim"])
                self.assertIn("historical_formation_report",str(received[0].observation_queue.get_all().get("Tarin",[])))
                self.assertNotIn("historical_formation_report",str(received[0].observation_queue.get_all().get("Mera",[])))
                with self.assertRaisesRegex(ValueError,"already dispatched"):
                    stage_aftermath_report(p["world"],**report_kw)
            finally:
                close(received)
        finally:
            if other: close(other)
            close(s)
