"""Pinned original Concordia: remote actor acts before (not instead of) Ed."""
import copy
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_NATIVE_REMOTE")=="1",
                     "Requires pinned real Concordia Adventure fixture")
class NativeReviewedWorldPreludeTests(unittest.TestCase):
    def test_story_prelude_executes_real_eligible_warm_actor_on_native_checkpoint(self):
        from unittest.mock import patch
        from examples.adventure.world_ledger import NpcTier
        from scripts.native_session_rehearsal import initial,snapshot,close
        from scripts.native_turn import complete_remote_story_step
        from integrations.adventure_world_initiative import opportunities
        from integrations.adventure_turn_review import stage_autonomous
        session=initial([])
        try:
            sim=session[0];w=sim.ledger
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            # The opening can contain a more urgent local cue. Select an
            # actually eligible remote opportunity for this branch test;
            # the untouched ranking is independently tested in its suite.
            offered=opportunities(sim,scope="synthetic",limit=3)
            remote=[o for o in offered if o["kind"]=="remote_initiative" and o["actor"]=="Oren"]
            self.assertEqual(len(remote),1)
            base=snapshot(session);retained=copy.deepcopy(base)
            rumors=copy.deepcopy(w.get_rumors())
            local=copy.deepcopy(w.get_location(w.player_location_id).to_dict())
            with patch("integrations.adventure_world_initiative.opportunities",return_value=remote):
                self.assertTrue(complete_remote_story_step(session,base_world=base,profile={"mode":"fixture"}))
            after=snapshot(session)
            candidate=stage_autonomous(after,base=base,scope="synthetic")["packet"]
            self.assertGreater(candidate["minute"],base["packet"]["minute"])
            self.assertEqual([],candidate["entries"])
            self.assertEqual(base,retained)
            self.assertEqual(0,sim.player_steps_completed)
            self.assertEqual(rumors,w.get_rumors())
            self.assertEqual(local,w.get_location(w.player_location_id).to_dict())
        finally:
            close(session)

    def test_real_warm_npc_world_step_precedes_next_explicit_human_turn(self):
        from examples.adventure.world_ledger import NpcTier
        from scripts.native_session_rehearsal import initial,factory,snapshot,close
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_agenda import discover,stage
        from integrations.adventure_turn_review import approve_autonomous
        from integrations.adventure_talemate_checkpoint import (
            native_journal,match_journal_extension)
        parent=initial([])
        subsequent=None
        try:
            sim=parent[0]
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            base=snapshot(parent)
            original_ledger=copy.deepcopy(sim.ledger.to_dict())
            agenda=discover(base,boundary="continue_world",scope="synthetic")
            matched=[x for x in agenda["packet"]["options"]
                     if x["kind"]=="remote_initiative" and x["args"]["actor"]=="Oren"]
            self.assertEqual(1,len(matched))
            proposal=stage(base,agenda,choice=matched[0]["id"],
                reviewer="Independent native remote world controller",
                scope="synthetic")
            result=proposal["packet"]["result"]
            self.assertEqual(0,result["step"]["human_steps"])
            self.assertEqual("Oren",result["step"]["actor"])
            auto=result["candidate"]
            self.assertEqual([],auto["packet"]["entries"])
            remote_world=auto["packet"]["world"]
            receipt=approve_autonomous(auto,base=base,
                world_hash=remote_world["sha256"],
                reviewed_hashes={},boundary="continue_world",
                evidence="Native remote actor operated on a private fork, no direct Ed observations.",
                scope="synthetic")
            self.assertEqual([],receipt["packet"]["visible"])
            # Native Deep Time increments its diagnostic checkpoint_counter
            # merely when snapshotting; compare original GAME state instead.
            self.assertEqual(original_ledger,sim.ledger.to_dict())
            self.assertEqual(0,sim.player_steps_completed)
            # The next REAL human action is the first player action after
            # this offscreen state, without a fabricated wait instruction.
            action="Inspect the ferry gate."
            choices=[action]
            subsequent=restore(copy.deepcopy(remote_world),
                                factory=lambda:factory(choices),scope="synthetic")
            game=subsequent[0]
            before=game.player_steps_completed
            game.play(max_steps=before+1,verbose=False)
            self.assertEqual([],choices)
            self.assertEqual(before+1,game.player_steps_completed)
            after=snapshot(subsequent)
            old,old_log=native_journal(remote_world)
            new,new_log=native_journal(after)
            ext=match_journal_extension(old_log,new_log)
            actions=[e for e in ext if e["kind"]=="player_action"]
            self.assertEqual(1,len(actions))
            self.assertEqual(action,actions[0]["text"])
            self.assertEqual(old["player"],actions[0]["actor"])
            self.assertGreaterEqual(new["minute"],old["minute"])
            self.assertFalse(any(e["kind"]=="player_action" for e in
                                 match_journal_extension(
                                   native_journal(base)[1],
                                   native_journal(remote_world)[1])))
        finally:
            if subsequent is not None:
                close(subsequent)
            close(parent)


if __name__=="__main__":
    unittest.main()
