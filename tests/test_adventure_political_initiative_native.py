"""Use original Concordia StoryDirector to choose political action or defer.

No fixture commits a coup by decree. The actual character's native action
must choose an eligible authored event and native guard must validate power.
"""
import copy
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_NATIVE_POLITICS")=="1",
                     "Requires pinned Concordia native Adventure runtime")
class NativePoliticalInitiativeTests(unittest.TestCase):
    def test_existing_remote_actor_can_consider_politics_without_forced_success(self):
        from examples.adventure.story_state import Storylet
        from examples.adventure.world_ledger import NpcTier
        from scripts.native_session_rehearsal import initial,snapshot,close,factory
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_political_initiative import opportunities,stage
        from integrations.adventure_agenda import discover
        session=initial([])
        restored=None
        try:
            sim=session[0];w=sim.ledger
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            fac=w.story.factions["ferrymen"]
            rival=w.story.factions["watch"]
            if "diplomacy" not in fac.assets:
                fac.assets.append("diplomacy")
            mandate="edward.offscreen.mandate.ferrymen.diplomacy"
            w.set_world_fact(mandate,"Oren")
            key="edward.offscreen.fixture_political_offer"
            w.set_world_fact(key,"unresolved")
            original=fac.standing["watch"]
            target=original-1 if original>-5 else original+1
            beat=Storylet(id="oren_political_agency_candidate",
                trigger="warm",once=True,tags=["edward-offscreen"],
                beat="Weigh the consequences of a unilateral diplomatic refusal.",
                preconditions=[{"npc_present":"Oren"},
                    {"location_is":"watch_house"},
                    {"mandate_is":["ferrymen","diplomacy","Oren"]},
                    {"fact_is":[key,"unresolved"]}],
                effects=[{"set_fact":[key,"considered"]},
                    {"edward_diplomatic_stance":["ferrymen","watch",
                        original,target,"Oren chooses an individual diplomatic stance."]}])
            w.story.storylets[beat.id]=beat
            offered=opportunities(sim,scope="synthetic")
            o=next(x for x in offered if x["actor"]=="Oren")
            self.assertIn("diplomatic_stance",o["kinds"])
            before=snapshot(session); kept=copy.deepcopy(before)
            agenda=discover(before,boundary="continue_world",scope="synthetic")
            choices=[x for x in agenda["packet"]["options"]
                    if x["kind"]=="native_political_initiative"
                    and x["args"]["actor"]=="Oren"]
            self.assertEqual(1,len(choices))
            proposed=stage(before,actor="Oren",offers_hash=o["offers_hash"],
                reviewer="Independent source review: actor may accept or refuse",
                scope="synthetic")["packet"]
            self.assertEqual("Oren",proposed["actor"])
            self.assertFalse(proposed["publication_allowed"])
            self.assertEqual(0,proposed["step"]["human_steps"])
            self.assertEqual(before,kept)
            self.assertEqual(original,fac.standing["watch"])
            fork=proposed["candidate"]["packet"]
            self.assertEqual([],fork["entries"])
            restored=restore(fork["world"],factory=lambda:factory([]),scope="synthetic")
            after=restored[0].ledger
            if proposed["political_receipts"]:
                self.assertEqual(target,after.story.factions["ferrymen"].standing["watch"])
                self.assertEqual(original,rival.standing["ferrymen"] if False else
                    w.story.factions["ferrymen"].standing["watch"])
                self.assertEqual(1,after.story.fired.get(beat.id,0))
            else:
                self.assertEqual(original,after.story.factions["ferrymen"].standing["watch"])
            self.assertFalse(any(x["kind"]=="player_action" and
                x["id"]>max((e["id"] for e in w.get_narrative_log()),default=0)
                for x in after.get_narrative_log()))
        finally:
            if restored is not None: close(restored)
            close(session)


if __name__=="__main__":
    unittest.main()
