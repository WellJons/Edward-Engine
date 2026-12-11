"""Actual native Concordia WARM turn must remain private and fairly selectable."""
import copy
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_NATIVE_REMOTE")=="1",
                     "Requires pinned Concordia native Adventure runtime")
class FairRemoteInitiativeTests(unittest.TestCase):
    def test_remote_actor_executes_on_private_fork_not_as_ed_or_public_rumor(self):
        from examples.adventure.world_ledger import NpcTier
        from scripts.native_session_rehearsal import initial, snapshot, close, factory
        from integrations.adventure_world_initiative import opportunities
        from integrations.adventure_agenda import discover, stage
        from integrations.adventure_checkpoint import restore
        session=initial([])
        reopened=None
        try:
            sim=session[0]; w=sim.ledger
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            remote=w.get_npc("Oren")
            self.assertIsNotNone(remote)
            self.assertNotEqual(w.player_location_id,remote.location_id)
            # Original last_active_tick, not an Edward-invented clock, makes
            # this distant resident the next unaddressed world actor.
            # The fixture begins with local addressed/salient context.
            # Personal urgency legitimately outranks a remote actor; prove
            # that the remote actor remains offered, not that it is first.
            offered=opportunities(sim,scope="synthetic",limit=3)
            self.assertTrue(any(x["kind"]=="remote_initiative"
                                and x["actor"]=="Oren" for x in offered))
            previous_loc=copy.deepcopy(w.get_location(w.player_location_id).to_dict())
            previous_rumors=w.get_rumors()
            base=snapshot(session)
            retained=copy.deepcopy(base)
            agenda=discover(base,boundary="continue_world",scope="synthetic")
            matched=[x for x in agenda["packet"]["options"]
                     if x["kind"]=="remote_initiative" and x["args"]["actor"]=="Oren"]
            self.assertEqual(1,len(matched))
            proposal=stage(base,agenda,choice=matched[0]["id"],
                reviewer="Independent review of the real native warm actor and own knowledge",
                scope="synthetic")
            result=proposal["packet"]["result"]
            step=result["step"]
            self.assertEqual("Oren",step["actor"])
            self.assertEqual(0,step["human_steps"])
            self.assertEqual(base,retained)
            target=result["candidate"]["packet"]
            self.assertEqual([],target["entries"])
            self.assertGreater(target["world"]["packet"]["minute"],base["packet"]["minute"])
            reopened=restore(target["world"],factory=lambda:factory([]),scope="synthetic")
            fresh=reopened[0].ledger
            self.assertEqual(previous_rumors,fresh.get_rumors())
            self.assertEqual(previous_loc,
                fresh.get_location(fresh.player_location_id).to_dict())
            self.assertFalse(any(e["kind"]=="player_action" for e in
                fresh.get_narrative_log() if e["id"]>0 and
                e["id"]>max((x["id"] for x in w.get_narrative_log()),default=0)))
        finally:
            if reopened is not None: close(reopened)
            close(session)


if __name__=="__main__":
    unittest.main()
