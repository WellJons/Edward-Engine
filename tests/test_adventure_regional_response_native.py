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
            self.assertEqual([],opportunities(returned,scope="synthetic",actor_filter="Mera"))
            self.assertEqual(offers,opportunities(returned,scope="synthetic",actor_filter="Tarin"))
            from integrations.adventure_regional_response import respond_in_session
            direct=respond_in_session(returned,recipient=recipient,message_id=offers[0]["message_id"],
                report_hash=offers[0]["report_hash"],reviewer="Synthetic native direct response",scope="synthetic")
            self.assertEqual("Tarin",direct["actor"])
            self.assertEqual(0,direct["human_steps"])
            self.assertEqual([],opportunities(returned,scope="synthetic"))
            with self.assertRaises(ValueError):
                respond_in_session(returned,recipient=recipient,message_id=offers[0]["message_id"],
                    report_hash=offers[0]["report_hash"],reviewer="Synthetic native replay",scope="synthetic")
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
                self.assertNotIn("historical_polity_crisis_report",
                                 str(other[0].observation_queue.get_all().get("Mera", [])))
                self.assertNotIn("historical_polity_crisis_report",
                                 str(other[0].observation_queue.get_all().get("Diagnostic traveler", [])))
            finally:
                close(other)
        finally:
            if returned is not None:
                close(returned)
            close(source)


    def test_native_signed_national_pact_reaches_only_mapped_character(self):
        from examples.deep_time.world import publishing
        from scripts.native_session_rehearsal import initial,factory,snapshot,close
        from integrations.adventure_macro import MacroBinding
        from integrations.adventure_regional_response import opportunities,stage
        from integrations.adventure_checkpoint import restore
        session=initial([])
        fork=None
        try:
            sim,resources,routes,notice,previous=session
            previous.close()
            macro=MacroBinding(sim.ledger,minutes_per_cycle=60,
                               scope="synthetic",treaties_enabled=True)
            session=(sim,resources,routes,notice,macro)
            world=sim.ledger
            planet=macro._context.planet
            names={key:p.name for key,p in planet.civ.polities.items()}
            a,b=sorted(names)[:2]
            self.assertIsNotNone(planet.treaties.propose(a,b,names,tick=0))
            self.assertIsNotNone(planet.treaties.answer(b,True,tick=0))
            publishing.publish_state(macro._context.bus,planet,
                                      "Diagnostic publication")
            macro.public_treaty_report(notice,
                sender="integration-test-session-s",
                recipient="integration-test-session-r")
            self.assertEqual([],opportunities(session,scope="synthetic"))
            world.advance_clock(30)
            offered=opportunities(session,scope="synthetic")
            pact=[x for x in offered
                  if x["report_kind"]=="historical_public_treaty_record"]
            self.assertEqual(1,len(pact))
            self.assertEqual("Tarin",pact[0]["actor"])
            self.assertNotIn("historical_public_treaty_record",
                str(sim.observation_queue.get_all().get("Mera",())))
            base=snapshot(session)
            retained=copy.deepcopy(base)
            decided=stage(base,recipient=pact[0]["recipient"],
                message_id=pact[0]["message_id"],
                report_hash=pact[0]["report_hash"],
                reviewer="Independent review of addressed original public treaty claim",
                scope="synthetic")["packet"]
            self.assertFalse(decided["publication_allowed"])
            self.assertEqual(0,decided["step"]["human_steps"])
            self.assertEqual(base,retained)
            fork=restore(decided["candidate"]["packet"]["world"],
                         factory=lambda:factory([]),scope="synthetic")
            self.assertEqual([],[
                x for x in opportunities(fork,scope="synthetic")
                if x["report_kind"]=="historical_public_treaty_record"])
            self.assertEqual(world.player_location_id,
                             fork[0].ledger.player_location_id)
        finally:
            if fork is not None: close(fork)
            close(session)


if __name__ == "__main__":
    unittest.main()
