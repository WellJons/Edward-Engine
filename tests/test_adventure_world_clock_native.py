"""Authoritative native world minutes can reach one real offscreen deadline."""
import copy
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_NATIVE_REMOTE")=="1",
                     "Requires pinned Concordia native Adventure runtime")
class NativeTimedWorldTests(unittest.TestCase):
    def test_existing_offscreen_deadline_fires_in_fork_without_player_decision(self):
        from examples.adventure.story_state import Storylet
        from scripts.native_session_rehearsal import initial,snapshot,close,factory
        from integrations.adventure_world_clock import opportunities,stage
        from integrations.adventure_agenda import discover
        from integrations.adventure_checkpoint import restore
        session=initial([])
        resumed=None
        try:
            sim=session[0];w=sim.ledger
            due=w.clock_minutes+12
            key="edward.offscreen.reviewed_remote_oath"
            w.set_world_fact(key,"open")
            beat=Storylet(id="reviewed_remote_oath_due",trigger="doom",
                beat="The remote council's previously established decision takes effect.",
                once=True,tags=["edward-timed"],
                preconditions=[{"location_is":"watch_house"},
                    {"clock_minute_gte":due},{"fact_is":[key,"open"]}],
                effects=[{"set_fact":[key,"effective"]}])
            w.story.storylets[beat.id]=beat
            offered=opportunities(session,scope="synthetic")
            exact=[x for x in offered if x["beat"]==beat.id]
            self.assertEqual(1,len(exact))
            self.assertEqual(12,exact[0]["minutes"])
            base=snapshot(session); original=copy.deepcopy(base)
            agenda=discover(base,boundary="continue_world",scope="synthetic")
            options=[x for x in agenda["packet"]["options"]
                     if x["kind"]=="native_timed_boundary"
                     and x["args"]["beat"]==beat.id]
            self.assertEqual(1,len(options))
            proposal=stage(base,beat=beat.id,beat_hash=exact[0]["beat_hash"],
                minutes=12,reviewer="Independent native deadline and effects review",
                scope="synthetic")["packet"]
            self.assertFalse(proposal["publication_allowed"])
            self.assertEqual(base,original)
            self.assertEqual("open",w.to_dict()["world_facts"][key])
            candidate=proposal["candidate"]["packet"]
            self.assertEqual([],candidate["entries"])
            self.assertEqual(0,proposal["step"]["human_steps"])
            resumed=restore(candidate["world"],factory=lambda:factory([]),scope="synthetic")
            after=resumed[0].ledger
            self.assertEqual("effective",after.to_dict()["world_facts"][key])
            self.assertEqual(1,after.story.fired.get(beat.id,0))
            self.assertEqual(w.player_location_id,after.player_location_id)
            self.assertEqual(w.get_rumors(),after.get_rumors())
            self.assertFalse(any(x["beat"]==beat.id
                for x in opportunities(resumed,scope="synthetic")))
        finally:
            if resumed is not None: close(resumed)
            close(session)

    def test_expired_or_ungrounded_timers_never_skip_time(self):
        from examples.adventure.story_state import Storylet
        from scripts.native_session_rehearsal import initial,close
        from integrations.adventure_world_clock import opportunities
        session=initial([])
        try:
            w=session[0].ledger
            due=w.clock_minutes+9
            beat=Storylet(id="reviewed_never_ready",trigger="doom",
                beat="Review an unfulfilled request.",once=True,tags=["edward-timed"],
                preconditions=[{"location_is":"watch_house"},
                    {"clock_minute_gte":due},
                    {"fact_is":["edward.offscreen.unestablished","open"]}],
                effects=[{"set_fact":["edward.offscreen.unestablished","accepted"]}])
            w.story.storylets[beat.id]=beat
            self.assertFalse(any(x["beat"]==beat.id
                for x in opportunities(session,scope="synthetic")))
            with self.assertRaises(ValueError):
                opportunities(session,scope="canonical")
        finally:
            close(session)


if __name__=="__main__":
    unittest.main()
