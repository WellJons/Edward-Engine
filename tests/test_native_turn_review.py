"""Native world review boundary; no real model or canon."""
import copy
import os
import unittest
from scripts.native_session_rehearsal import FIRST,INVALID
from scripts.native_turn import propose
from integrations.adventure_turn_review import approve,validate_candidate,validate_approval


@unittest.skipUnless(os.getenv("EDWARD_REQUIRE_NATIVE_TURN_REVIEW")=="1","Native review CI")
class NativeTurnReviewTests(unittest.TestCase):
    def test_native_candidate_requires_explicit_review_and_rejects_bad_action(self):
        candidate=propose(FIRST)
        old=copy.deepcopy(candidate)
        p=validate_candidate(candidate,None)
        self.assertEqual(p["revision"],1)
        self.assertEqual(p["action"],FIRST)
        self.assertEqual(p["base"],None)
        selected={e["entry"]["id"]:e["hash"] for e in p["entries"]
                  if e["entry"]["kind"]=="scene_resolution"}
        self.assertTrue(selected)
        kw=dict(base=None,world_hash=p["world"]["sha256"],reviewed_hashes=selected,
                evidence="fixture:review",scope="synthetic")
        with self.assertRaises(ValueError):
            approve(candidate,**(kw|{"reviewed_hashes":{}}))
        with self.assertRaises(ValueError):
            approve(candidate,**(kw|{"scope":"live"}))
        approval=approve(candidate,**kw)
        self.assertEqual(validate_approval(candidate,approval,None)["turn"]["packet"]["action"]["text"],FIRST)
        self.assertEqual(candidate,old)
        bad=copy.deepcopy(candidate)
        bad["packet"]["action"]="Unchosen action."
        with self.assertRaises(ValueError):
            validate_candidate(bad,None)
        with self.assertRaisesRegex(ValueError,"Native proposal rejected"):
            propose(INVALID)


    def test_native_repeated_text_is_distinct_across_ticks_and_actors(self):
        from scripts.native_session_rehearsal import initial,close
        session=initial([])
        try:
            world=session[0].ledger
            a=world.record_player_action("Inspect the same gate.")
            again=world.record_player_action("Inspect the same gate.")
            self.assertEqual(a["id"],again["id"])  # native same-tick submission/resolution
            world.advance_clock(5)
            b=world.record_player_action("Inspect the same gate.")
            self.assertGreater(b["id"],a["id"])
            x=world.append_narrative_entry(kind="npc_resolution",actor="Tarin",text="I agree.")
            y=world.append_narrative_entry(kind="npc_resolution",actor="Mera",text="I agree.")
            self.assertGreater(y["id"],x["id"])
            self.assertEqual(y["actor"],"Mera")
        finally:
            close(session)


    def test_native_storylet_requires_cause_offer_and_explicit_outcome(self):
        from examples.adventure.story_director import StoryDirector
        from examples.adventure.story_state import Storylet
        from scripts.native_session_rehearsal import initial,close
        session=initial([])
        try:
            world=session[0].ledger
            director=StoryDirector(ledger=world)
            loc=world.player_location_id
            beat=Storylet(id="diagnostic_returned_promise",trigger="scene",
                beat="The repairer remembers the old winter promise.",
                once=True,tags=["payoff"],preconditions=[
                    {"fact_is":["diagnostic_promise","open"]},
                    {"location_is":loc},{"npc_present":"Tarin"}],
                effects=[{"set_fact":["diagnostic_promise","recalled"]}])
            world.story.storylets[beat.id]=beat
            world.advance_clock(10)
            def resolve(delta,actor=None):
                return director.on_delta(delta,acting_entity=actor or world.player_name,
                    narrative_event="The traveler checks the gate.",
                    active_location_id=loc)
            def fired():
                return world.story.fired.get(beat.id,0)
            director._last_offered_ids=[beat.id]
            # An offer or a model claim is not sufficient if causes are absent.
            resolve({"beat_used":beat.id})
            self.assertEqual(fired(),0)
            world.set_world_fact("diagnostic_promise","open")
            self.assertIn(beat,director.eligible("scene",location_id=loc))
            director._last_offered_ids=[beat.id]
            resolve({})
            self.assertEqual(fired(),0)
            director._last_offered_ids=[]
            resolve({"beat_used":beat.id})
            self.assertEqual(fired(),0)
            director._last_offered_ids=[beat.id]
            resolve({"beat_used":beat.id},actor="Mera")
            self.assertEqual(fired(),0)
            world.set_world_fact("diagnostic_promise","cancelled")
            resolve({"beat_used":beat.id})
            self.assertEqual(fired(),0)
            world.set_world_fact("diagnostic_promise","open")
            director._last_offered_ids=[beat.id]
            result=resolve({"beat_used":beat.id})
            self.assertEqual(result["beat_used"],beat.id)
            self.assertEqual(fired(),1)
            self.assertEqual(world.to_dict()["world_facts"]["diagnostic_promise"],"recalled")
            resolve({"beat_used":beat.id})
            self.assertEqual(fired(),1)
            self.assertNotIn("old winter promise",str(world.get_narrative_log()))
        finally:
            close(session)
