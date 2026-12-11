"""Actual native WARM consequences can change own beliefs, not all minds."""
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_NATIVE_REMOTE")=="1",
                     "Requires pinned Concordia native Adventure runtime")
class NativeOffscreenDevelopmentTests(unittest.TestCase):
    def test_native_fired_remote_oath_offers_personal_review_then_closes(self):
        from examples.adventure.story_state import Storylet
        from examples.adventure.world_ledger import NpcTier
        from scripts.native_session_rehearsal import initial, snapshot, close, factory
        from integrations.adventure_offscreen_development import opportunities
        from integrations.adventure_agenda import discover,stage_no_development
        from integrations.adventure_talemate_progression import prepare
        from integrations.adventure_checkpoint import restore
        session=initial([])
        reopened=None
        try:
            sim,_,routes,_,_=session
            w=sim.ledger
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            rec=w.get_npc("Oren")
            loc=rec.location_id
            key="edward.offscreen.oren_local_pledge"
            w.set_world_fact(key,"unfulfilled")
            beat=Storylet(id="oren_kept_pledge",trigger="warm",
                beat="Decide whether to fulfil the established local pledge.",
                once=True,tags=["edward-offscreen"],
                preconditions=[{"npc_present":"Oren"},{"location_is":loc},
                               {"fact_is":[key,"unfulfilled"]}],
                effects=[{"set_fact":[key,"fulfilled"]}])
            w.story.storylets[beat.id]=beat
            offered_move=w.director.choose_warm_move(rec)
            self.assertEqual(beat.id,offered_move.storylet.id)
            previous=w.player_location_id
            result=routes.resolve_warm(w.director,"Oren",offered_move,
                                       "EXECUTE "+beat.id,loc)
            self.assertIn(beat.id,result)
            self.assertEqual("fulfilled",w.to_dict()["world_facts"][key])
            pending=opportunities(sim,scope="synthetic")
            self.assertEqual(1,len(pending))
            self.assertEqual("Oren",pending[0]["actor"])
            base=snapshot(session)
            prior=prepare(base,actor="Oren",reviewed_hashes={
                pending[0]["source_id"]:pending[0]["source_hash"]},
                reviewer="Independent review of Oren's native offscreen action",
                scope="synthetic")["packet"]
            self.assertEqual("Oren",prior["actor"])
            self.assertEqual("offscreen_resolution",prior["sources"][0]["kind"])
            self.assertNotEqual(w.player_name,prior["actor"])
            agenda=discover(base,boundary="continue_world",scope="synthetic")
            choices=[o for o in agenda["packet"]["options"]
                     if o["kind"]=="offscreen_development"]
            self.assertEqual(1,len(choices))
            discarded=stage_no_development(base,agenda,choice=choices[0]["id"],
                reviewer="Independent personal interpretation review",
                reason="One local action did not yet change the NPC's beliefs.",
                scope="synthetic")
            reopened=restore(discarded["packet"]["world"],
                factory=lambda:factory([]),scope="synthetic")
            self.assertEqual(w.player_location_id,previous)
            self.assertEqual([],opportunities(reopened[0],scope="synthetic"))
            self.assertEqual("fulfilled",reopened[0].ledger.to_dict()["world_facts"][key])
            self.assertEqual([], [e for e in reopened[0].ledger.get_narrative_log()
                                  if e["kind"]=="player_action"])
        finally:
            if reopened is not None: close(reopened)
            close(session)


if __name__=="__main__":
    unittest.main()
