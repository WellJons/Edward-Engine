"""Original WorldLedger spawn_npc delta request survives native checkpoint."""
import json
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_NATIVE_CAST")=="1",
                     "Requires pinned Concordia Adventure fixture")
class NativeCastRequestTests(unittest.TestCase):
    def test_new_cast_generation_uses_real_native_source_and_survives_restore(self):
        from unittest.mock import Mock
        from scripts.native_session_rehearsal import initial,factory,snapshot,close
        from integrations.adventure_native_cast_requests import capture_resolved,pending,complete_new_cast
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_talemate_creator import FIELDS
        session=initial([]);fresh=None
        try:
            sim=session[0];w=sim.ledger;name="Riven Vale"
            last=max((e["id"] for e in w.get_narrative_log()),default=0)
            model=Mock()
            self.assertIsNone(complete_new_cast(sim,model=model,after_id=last,scope="synthetic"))
            model.sample_text.assert_not_called()
            w.apply_delta({"advance_minutes":5,"spawn_npc":{"name":name,"location_id":w.player_location_id}},
                acting_entity="Tarin",narrative_event="Tarin sends for the courier Riven Vale.")
            receipt=capture_resolved(sim,actor="Tarin",after_id=last,scope="synthetic")[0]
            model.sample_text.return_value="incomplete"
            self.assertIsNone(complete_new_cast(sim,model=model,after_id=last,scope="synthetic"))
            self.assertIsNone(w.get_npc(name))
            self.assertEqual([receipt],pending(w,scope="synthetic"))
            attributes={k:"Ordinary personal background." for k in FIELDS}
            attributes.update(goal="Save for a home of my own.",age="27",height="170 cm",occupation="Courier",
                temperament="Impatient, but listens.",fear_of_loss="My livelihood.",moral_boundary="Never abandon a child.",
                formative_memory="I lost my first parcel in a flood.",limits="No trained combat.",relationships="Unspecified.",secret="I cannot read.",wound="Fear of deep water.")
            model.sample_text.return_value=json.dumps({"name":name,"description":"A short-haired traveler in a patched wool coat.",
                "attributes":attributes,"dialogue_instructions":"Direct and terse.",
                "example_dialogue":[name+": Give me the address.",name+": I will be back by dusk."]})
            minute=w.clock_minutes
            result=complete_new_cast(sim,model=model,after_id=last,scope="synthetic",diagnostic=True)
            self.assertEqual("synthetic_generated_individual",result["status"])
            self.assertEqual(receipt["source_id"],result["source_id"])
            rec=w.get_npc(name)
            self.assertEqual(attributes["goal"],rec.goal)
            self.assertEqual(attributes["secret"],rec.secret)
            self.assertEqual("cold",rec.tier.value)
            self.assertTrue(rec.sub_minds)
            self.assertFalse(rec.relationships)
            self.assertIsNone(sim.roster.get_live_entity(name))
            self.assertEqual([],pending(w,scope="synthetic"))
            self.assertEqual(minute,w.clock_minutes)
            self.assertEqual(0,sim.player_steps_completed)
            self.assertIsNone(complete_new_cast(sim,model=model,after_id=last,scope="synthetic"))
            self.assertEqual(2,model.sample_text.call_count)
            fresh=restore(snapshot(session),factory=lambda:factory([]),scope="synthetic")
            new=fresh[0].ledger.get_npc(name)
            self.assertEqual(rec.goal,new.goal)
            self.assertEqual(rec.formative_memories,new.formative_memories)
            self.assertEqual(rec.traits,new.traits)
            self.assertEqual([],pending(fresh[0].ledger,scope="synthetic"))
        finally:
            if fresh:close(fresh)
            close(session)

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
