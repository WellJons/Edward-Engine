"""Native world review boundary; no real model or canon."""
import copy
import os
import unittest
from scripts.native_session_rehearsal import FIRST,INVALID
from scripts.native_turn import propose
from integrations.adventure_turn_review import approve,validate_candidate,validate_approval


@unittest.skipUnless(os.getenv("EDWARD_REQUIRE_NATIVE_TURN_REVIEW")=="1","Native review CI")
class NativeTurnReviewTests(unittest.TestCase):
    def test_new_cast_request_permission_is_only_explicit_for_local_story_npcs(self):
        from scripts.native_session_rehearsal import initial,close
        from scripts.native_turn import foreground_context
        session=initial([])
        try:
            sim=session[0]
            player=foreground_context(sim,actor=sim.ledger.player_name,allow_cast_request=True)
            npc=foreground_context(sim,actor="Tarin")
            allowed=foreground_context(sim,actor="Tarin",allow_cast_request=True)
            self.assertNotIn("allow_cast_request",player)
            self.assertNotIn("allow_cast_request",npc)
            self.assertTrue(allowed["allow_cast_request"])
        finally:
            close(session)

    def test_remote_story_step_uses_existing_report_instead_of_second_npc_decision(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from scripts.native_turn import complete_remote_story_step
        session=(SimpleNamespace(),None,None,None,None)
        report={"recipient":"recipient","message_id":7,"report_hash":"hash"}
        with patch("integrations.adventure_world_initiative.opportunities",
                   return_value=[{"kind":"remote_initiative","actor":"Oren"}]), \
             patch("integrations.adventure_regional_response.opportunities",return_value=[report]) as offers, \
             patch("integrations.adventure_regional_response.respond_in_session") as response, \
             patch("integrations.adventure_turn_review.advance_world_step") as ordinary, \
             patch("scripts.native_turn.story_checkpoint",return_value={"packet":{}}), \
             patch("integrations.adventure_turn_review.stage_autonomous",return_value={"packet":{"entries":[]}}), \
             patch("integrations.adventure_turn_review._player_death",return_value=None):
            self.assertTrue(complete_remote_story_step(session,base_world={"packet":{}},
                profile={"mode":"astra_shared_synthetic"}))
            offers.assert_called_once_with(session,scope="synthetic",actor_filter="Oren")
            response.assert_called_once_with(session,recipient="recipient",message_id=7,
                report_hash="hash",reviewer="Native synthetic story response",scope="synthetic")
            ordinary.assert_not_called()

    def test_remote_resolver_context_uses_actor_site_not_player_site(self):
        from scripts.native_session_rehearsal import initial,close
        from scripts.native_turn import foreground_context
        session=initial([])
        try:
            sim=session[0]
            w=sim.ledger
            remote=foreground_context(sim,actor="Oren",allow_cast_request=True,
                prior_turns=[])
            self.assertTrue(remote["remote_scene"])
            self.assertEqual(remote["location"],w.get_location(w.get_npc("Oren").location_id).name)
            self.assertIn("Oren",[r["name"] for r in remote["present"]])
            self.assertNotIn("Tarin",[r["name"] for r in remote["present"]])
            for key in ("player_inventory","player_capability","prior_visible_encounters","allow_cast_request"):
                self.assertNotIn(key,remote)
            self.assertIn("acting_capability",remote)
            self.assertIsNone(remote["approved_route"])
        finally:
            close(session)

    def test_background_activity_is_bounded_by_actual_elapsed_time(self):
        from unittest.mock import patch
        from scripts.native_session_rehearsal import initial,close
        from scripts.native_turn import complete_story_background
        session=initial([])
        try:
            w=session[0].ledger
            kwargs={"origin":w.player_location_id,"destination":None,
                "before_minute":w.clock_minutes-30,"profile":{"mode":"fixture"}}
            with patch("scripts.native_turn.local_addressed",return_value=set()),patch(
                    "scripts.native_turn.complete_remote_story_step",return_value=True) as step:
                self.assertFalse(complete_story_background(session,**(kwargs|{"before_minute":w.clock_minutes-29})))
                self.assertFalse(complete_story_background(session,**kwargs,training={"visible":"combat"}))
                step.assert_not_called()
                self.assertTrue(complete_story_background(session,**kwargs))
                step.assert_called_once()
            with patch("scripts.native_turn.local_addressed",return_value={"Tarin"}),patch(
                    "scripts.native_turn.complete_remote_story_step") as step:
                self.assertFalse(complete_story_background(session,**kwargs))
                step.assert_not_called()
        finally:
            close(session)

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


    def test_native_restore_preserves_non_dominant_last_winning_voice(self):
        from scripts.native_session_rehearsal import initial,factory,snapshot,close
        from integrations.adventure_checkpoint import restore,restore_native_voice_winners
        from examples.adventure.world_ledger import DEFAULT_WORLD_LEDGER_COMPONENT_KEY
        from examples.adventure.roster_manager import DEFAULT_ROSTER_COMPONENT_KEY
        from examples.adventure.adventure_specific_components import DEFAULT_NPC_SUBMIND_COUNCIL_COMPONENT_KEY
        session=initial([]);restored=None
        try:
            world=session[0].ledger;actor="Tarin"
            rec=world.get_npc(actor)
            dominant=rec.dominant_sub_mind().name
            other=next(v.name for v in rec.sub_minds.values() if v.rank<rec.dominant_sub_mind().rank)
            world.update_npc_sub_minds(actor,last_winning_voice=other)
            saved=snapshot(session);original=copy.deepcopy(saved)
            restored=restore(copy.deepcopy(saved),factory=lambda:factory([]),scope="synthetic")
            game=restored[0]
            self.assertEqual(other,game.ledger.get_npc(actor).last_winning_voice)
            native=saved["packet"]["native_adventure"]
            parts=native["game_masters"][game.game_master.name]["components"]["context_components"]
            record=parts[DEFAULT_WORLD_LEDGER_COMPONENT_KEY]
            # Reproduce the upstream per-voice setter's last write after
            # council restore, regardless of parallel component order.
            actual=game.ledger.get_npc(actor)
            game.ledger.update_npc_sub_minds(actor,sub_minds=actual.sub_minds)
            self.assertEqual(dominant,game.ledger.get_npc(actor).last_winning_voice)
            restore_native_voice_winners(game,native,record)
            self.assertEqual(other,game.ledger.get_npc(actor).last_winning_voice)
            bad=copy.deepcopy(native)
            council=bad["game_masters"][game.game_master.name]["components"]["context_components"][DEFAULT_ROSTER_COMPONENT_KEY]["live_entity_states"][actor]["context_components"][DEFAULT_NPC_SUBMIND_COUNCIL_COMPONENT_KEY]
            council["last_winning_voice"]=dominant
            with self.assertRaisesRegex(ValueError,"council and ledger disagree"):
                restore_native_voice_winners(game,bad,record)
            self.assertEqual(saved,original)
        finally:
            if restored is not None:close(restored)
            close(session)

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


    def test_native_offscreen_choice_changes_world_without_automatic_knowledge(self):
        import time
        from concordia.components.game_master.switch_act import DEFAULT_RESOLUTION_COMPONENT_KEY
        from examples.adventure.story_state import Storylet
        from examples.adventure.world_ledger import NpcTier
        from scripts.native_session_rehearsal import initial,close
        from examples.adventure.runner import RichLocalMockModel
        from concordia.typing.entity import free_action_spec
        class ChoiceModel(RichLocalMockModel):
            decision="DEFER NOW"
            def sample_text(self,prompt,**kwargs):
                if "Reply exactly EXECUTE diagnostic_supply_pledge" in prompt:
                    return self.decision
                return super().sample_text(prompt,**kwargs)
        model=ChoiceModel()
        session=initial([],model=model)
        try:
            sim,resources,routes,notices,macro=session
            world=sim.ledger
            # Keep the actor at his actual remote location for this fixture.
            routes.set_open("watch_house","storehouse",False)
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            npc=world.get_npc("Oren")
            loc=npc.location_id
            self.assertNotEqual(loc,world.player_location_id)
            fact="edward.offscreen.supply_commitment"
            marker="PRIVATE_SUPPLY_PLEDGE_927"
            world.set_world_fact(fact,"open")
            beat=Storylet(id="diagnostic_supply_pledge",trigger="warm",
                beat="Decide whether to set aside the agreed repair allocation.",
                tags=["edward-offscreen"],once=True,
                preconditions=[{"npc_present":"Oren"},{"location_is":loc},
                               {"fact_is":[fact,"open"]}],
                effects=[{"set_fact":[fact,marker]}])
            world.story.storylets[beat.id]=beat
            director=world.director
            resolver=sim.game_master.get_component(DEFAULT_RESOLUTION_COMPONENT_KEY)
            # Original native choice path. No second scheduler or world.
            move=director.choose_warm_move(npc)
            self.assertEqual(move.storylet,beat)
            def value(): return world.to_dict()["world_facts"][fact]
            def run(move,action):
                return resolver._resolve_warm_turn("Oren",action,move,loc,time.perf_counter())
            local_before=copy.deepcopy(world.get_location(world.player_location_id).recent_events)
            props_before=copy.deepcopy(world.get_location(world.player_location_id).affordances)
            rel_before=copy.deepcopy(world.get_npc("Mera").relationships)
            rumors_before=world.get_rumors()
            actor=sim.roster.get_live_entity("Oren")
            decision=actor.act(free_action_spec(call_to_action=move.call_to_action,
                                                tag="diagnostic"))
            self.assertIn("DEFER NOW",decision)
            self.assertEqual(run(move,decision),"")
            self.assertEqual(value(),"open")
            self.assertEqual(world.story.fired.get(beat.id,0),0)
            # A free-text claim does not count as a completed event.
            self.assertEqual(run(move,"I already burned the ferry."),"")
            self.assertEqual(value(),"open")
            self.assertNotIn("burned the ferry",world.build_scene_context())
            self.assertIn("offscreen_intention",[e["kind"] for e in world.get_narrative_log()])
            # Stale offered condition cannot commit.
            world.set_world_fact(fact,"cancelled")
            self.assertEqual(run(move,"EXECUTE "+beat.id),"")
            self.assertEqual(value(),"cancelled")
            world.set_world_fact(fact,"open")
            move=director.choose_warm_move(world.get_npc("Oren"))
            start=world.clock_minutes
            model.decision="EXECUTE "+beat.id
            actor=sim.roster.get_live_entity("Oren")
            decision=actor.act(free_action_spec(call_to_action=move.call_to_action,
                                                tag="diagnostic"))
            self.assertIn(model.decision,decision)
            self.assertEqual(run(move,decision),"")
            self.assertEqual(world.clock_minutes,start+1)
            self.assertEqual(value(),marker)
            self.assertEqual(world.story.fired.get(beat.id,0),1)
            event=next(e for e in world.get_narrative_log() if e["kind"]=="offscreen_resolution")
            self.assertEqual(event["actor"],"Oren")
            self.assertEqual(event["location_id"],loc)
            self.assertIn(marker,event["text"])
            self.assertEqual(run(move,"EXECUTE "+beat.id),"")
            self.assertEqual(sum(e["kind"]=="offscreen_resolution" for e in world.get_narrative_log()),1)
            self.assertEqual(world.get_location(world.player_location_id).recent_events,local_before)
            self.assertEqual(world.get_location(world.player_location_id).affordances,props_before)
            self.assertEqual(world.get_npc("Mera").relationships,rel_before)
            self.assertEqual(world.get_rumors(),rumors_before)
            self.assertNotIn(marker,world.build_scene_context())
            own_queue=sim.observation_queue.get_all()
            self.assertIn(marker,str(own_queue.get("Oren",[])))
            for name in (world.player_name,"Tarin","Mera"):
                self.assertNotIn(marker,str(own_queue.get(name,[])))
            # The existing trusted directed transport can report the event
            # later; delivery is a claim, not automatic shared world knowledge.
            notices.send(sender="integration-test-session-s",recipient="integration-test-session-r",
                claim=marker,evidence=f"fixture:offscreen:{event['id']}")
            world.advance_clock(29)
            self.assertNotIn(marker,str(sim.observation_queue.get_all().get('Tarin',[])))
            world.advance_clock(1)
            self.assertIn(marker,str(sim.observation_queue.get_all().get("Tarin",[])))
            self.assertNotIn(marker,str(sim.observation_queue.get_all().get(world.player_name,[])))
            self.assertNotIn(marker,str(sim.observation_queue.get_all().get("Mera",[])))
        finally:
            close(session)


    def test_native_independent_deadlines_survive_restore_without_global_finale(self):
        import json
        from examples.adventure.story_state import Storylet
        from scripts.native_session_rehearsal import initial,close,snapshot,factory
        from integrations.adventure_checkpoint import restore
        session=initial([])
        fork=None
        try:
            world=session[0].ledger
            start=world.clock_minutes
            loc="watch_house"
            # An old short-adventure countdown must not end the saga or
            # broadcast its authored secret atmosphere.
            world.story.doom.total_minutes=10
            world.story.tone.doom_hard=True
            world.story.doom.stages[-1].world_effect="PRIVATE_GLOBAL_DOOM_814"
            keys={name:"edward.offscreen."+name for name in
                  ("pledge","council","cancelled","expired","unsafe")}
            for key in keys.values():
                world.set_world_fact(key,"open")
            def add(name,due,value,extra=(),effects=None):
                key=keys[name]
                beat=Storylet(id="deadline_"+name,trigger="doom",once=True,
                    tags=["edward-timed"],beat="PRIVATE_TIMED_BEAT_"+name,
                    preconditions=[{"location_is":loc},{"clock_minute_gte":due},
                                   {"fact_is":[key,"open"]},*extra],
                    effects=effects if effects is not None else [{"set_fact":[key,value]}])
                world.story.storylets[beat.id]=beat
            add("pledge",start+10,"lapsed")
            add("council",start+20,"convened",
                extra=[{"fact_is":[keys["pledge"],"lapsed"]}])
            add("cancelled",start+10,"lapsed")
            add("expired",start+12,"occurred",extra=[{"clock_minute_lt":start+15}])
            add("unsafe",start+10,"closed",effects=[{"end_run":"failure"}])
            # Deliberately separate an independent cancelled cause.
            world.set_world_fact(keys["cancelled"],"fulfilled")
            world.advance_clock(9)
            self.assertEqual(world.to_dict()["world_facts"][keys["pledge"]],"open")
            saved=snapshot(session)
            fork=restore(json.loads(json.dumps(saved)),factory=lambda:factory([]),scope="synthetic")
            w=fork[0].ledger
            self.assertEqual(w.clock_minutes,start+9)
            w.advance_clock(1)
            facts=w.to_dict()["world_facts"]
            self.assertEqual(facts[keys["pledge"]],"lapsed")
            self.assertEqual(facts[keys["council"]],"open")
            self.assertEqual(facts[keys["cancelled"]],"fulfilled")
            self.assertFalse(w.story.ended)
            self.assertEqual(world.to_dict()["world_facts"][keys["pledge"]],"open")
            w.advance_clock(10)  # expired interval is not reconstructed
            self.assertEqual(w.to_dict()["world_facts"][keys["council"]],"convened")
            self.assertEqual(w.to_dict()["world_facts"][keys["expired"]],"open")
            self.assertEqual(w.to_dict()["world_facts"][keys["unsafe"]],"open")
            w.advance_clock(1)
            events=[e for e in w.get_narrative_log() if e["kind"]=="timed_resolution"]
            self.assertEqual([json.loads(e["text"])["beat"] for e in events],
                             ["deadline_pledge","deadline_council"])
            self.assertEqual([json.loads(e["text"])["minute"] for e in events],
                             [start+10,start+20])
            self.assertTrue(all(e["location_id"]==loc for e in events))
            self.assertFalse(w.story.ended)
            self.assertNotIn("PRIVATE_GLOBAL_DOOM_814",w.build_scene_context())
            self.assertNotIn("PRIVATE_TIMED_BEAT",w.build_scene_context())
            self.assertNotIn("PRIVATE_TIMED_BEAT",str(w.get_narrative_log()))
            self.assertNotIn("deadline_council",str(fork[0].observation_queue.get_all()))
            saved2=snapshot(fork)
            close(fork)
            fork=None
            fork=restore(json.loads(json.dumps(saved2)),factory=lambda:factory([]),scope="synthetic")
            fork[0].ledger.advance_clock(1)
            self.assertEqual(sum(e["kind"]=="timed_resolution"
                for e in fork[0].ledger.get_narrative_log()),2)
        finally:
            if fork: close(fork)
            close(session)


    def test_native_timed_commitment_spends_actual_stock_or_stalls(self):
        import json
        from examples.adventure.story_state import Storylet
        from scripts.native_session_rehearsal import initial,close,snapshot,factory
        from integrations.adventure_checkpoint import restore
        session=initial([])
        fork=None
        try:
            world,resources=session[0].ledger,session[1]
            stock=resources.ledger
            loc="watch_house"
            source="site:watch_house:granary"
            target="site:watch_house:reserve"
            remote="site:river_station:reserve"
            stock.deposit(source,"grain",5)
            stock.deposit(target,"grain",1)
            stock.deposit(remote,"grain",1)
            with self.assertRaises(ValueError):
                from integrations.adventure_resources import ResourceBinding
                ResourceBinding(world,scope="synthetic")
            start=world.clock_minutes
            keys={name:"edward.offscreen."+name for name in
                  ("delivery","shortage","impossible","remote","unknown")}
            for key in keys.values():
                world.set_world_fact(key,"open")
            def add(name,due,value,extra=(),transfer=None):
                key=keys[name]
                effects=[{"set_fact":[key,value]}]
                if transfer:
                    effects.append({"edward_transfer":transfer})
                beat=Storylet(id="resource_"+name,trigger="doom",once=True,
                    tags=["edward-timed"],beat="Private local commitment.",
                    preconditions=[{"location_is":loc},{"clock_minute_gte":due},
                                   {"fact_is":[key,"open"]},*extra],effects=effects)
                world.story.storylets[beat.id]=beat
            add("delivery",start+10,"fulfilled",
                extra=[{"stock_at_least":[source,"grain",4]}],
                transfer=[source,target,"grain",4])
            add("shortage",start+15,"active",
                extra=[{"stock_below":[source,"grain",3]}])
            add("impossible",start+16,"fulfilled",
                transfer=[source,target,"grain",2])
            add("remote",start+10,"fulfilled",
                transfer=[source,remote,"grain",1])
            add("unknown",start+10,"active",
                extra=[{"stock_below":["site:watch_house:unknown","grain",1]}])
            world.advance_clock(9)
            saved=snapshot(session)
            fork=restore(json.loads(json.dumps(saved)),factory=lambda:factory([]),scope="synthetic")
            w,ledger=fork[0].ledger,fork[1].ledger
            w.advance_clock(1)
            self.assertEqual(ledger.stock(source,"grain"),1)
            self.assertEqual(ledger.stock(target,"grain"),5)
            self.assertEqual(ledger.stock(remote,"grain"),1)
            self.assertTrue(ledger.is_conserved())
            w.advance_clock(6)
            facts=w.to_dict()["world_facts"]
            self.assertEqual(facts[keys["delivery"]],"fulfilled")
            self.assertEqual(facts[keys["shortage"]],"active")
            for name in ("impossible","remote","unknown"):
                self.assertEqual(facts[keys[name]],"open")
                self.assertEqual(w.story.fired.get("resource_"+name,0),0)
            self.assertEqual(ledger.stock(source,"grain"),1)
            events=[json.loads(e["text"]) for e in w.get_narrative_log()
                    if e["kind"]=="timed_resolution"]
            self.assertEqual([e["beat"] for e in events],["resource_delivery","resource_shortage"])
            self.assertEqual(events[0]["transfer"]["amount"],4)
            self.assertEqual(events[0]["transfer"]["source_after"],1)
            flows=[f for f in ledger.flows() if f.kind=="transfer"
                and f.reason.startswith("storylet:resource_delivery:")]
            self.assertEqual(len(flows),1)
            self.assertEqual(flows[0].amount,4)
            self.assertEqual(stock.stock(source,"grain"),5)
            self.assertNotIn("resource_shortage",str(fork[0].observation_queue.get_all()))
            saved2=snapshot(fork)
            close(fork)
            fork=None
            fork=restore(json.loads(json.dumps(saved2)),factory=lambda:factory([]),scope="synthetic")
            w,ledger=fork[0].ledger,fork[1].ledger
            w.advance_clock(1)
            self.assertEqual(ledger.stock(source,"grain"),1)
            self.assertEqual(ledger.stock(target,"grain"),5)
            self.assertTrue(ledger.is_conserved())
            self.assertEqual(sum(e["kind"]=="timed_resolution" for e in w.get_narrative_log()),2)
        finally:
            if fork: close(fork)
            close(session)


    def test_native_failed_resource_resolution_cannot_publish_partial_branch(self):
        from unittest.mock import patch
        from examples.adventure.story_state import Storylet
        from scripts.native_session_rehearsal import initial,close,snapshot
        session=initial([])
        try:
            world,resources=session[0].ledger,session[1]
            source,target="site:watch_house:granary","site:watch_house:reserve"
            resources.ledger.deposit(source,"grain",5)
            resources.ledger.deposit(target,"grain",1)
            key="edward.offscreen.failed_transfer"
            world.set_world_fact(key,"open")
            beat=Storylet(id="resource_failure",trigger="doom",once=True,
                tags=["edward-timed"],beat="Private local commitment.",
                preconditions=[{"location_is":"watch_house"},
                    {"clock_minute_gte":world.clock_minutes+1},{"fact_is":[key,"open"]}],
                effects=[{"set_fact":[key,"fulfilled"]},
                         {"edward_transfer":[source,target,"grain",4]}])
            world.story.storylets[beat.id]=beat
            with patch.object(world.director,"fire_storylet",side_effect=RuntimeError("test failure")):
                with self.assertRaises(RuntimeError):
                    world.advance_clock(1)
            self.assertEqual(resources.ledger.stock(source,"grain"),1)
            self.assertEqual(world.to_dict()["world_facts"][key],"open")
            self.assertIsNotNone(session[2].last_rejection)
            with self.assertRaisesRegex(ValueError,"Unresolved rejected proposal"):
                snapshot(session)
        finally:
            close(session)


    def test_native_trade_shipment_capacity_route_and_exact_arrival(self):
        import json
        from concordia.contrib.components.game_master.stock_flow_ledger import Link
        from examples.adventure.story_state import Storylet
        from scripts.native_session_rehearsal import initial,close,snapshot,factory
        from integrations.adventure_checkpoint import restore
        session=initial([])
        fork=None
        try:
            world,resources,routes=session[0].ledger,session[1],session[2]
            stock=resources.ledger
            origin,destination="watch_house","storehouse"
            source,target="site:watch_house:granary","site:storehouse:reserve"
            link="diagnostic_grain_road"
            stock.deposit(source,"grain",8)
            stock.deposit(target,"grain",1)
            stock.add_link(Link(link,source,target,"grain",capacity=4,latency=4))
            start=world.clock_minutes
            keys={name:"edward.offscreen.trade_"+name for name in
                  ("first","second","received","received_second","wrong_receipt","wrong_place")}
            for key in keys.values():
                world.set_world_fact(key,"open")
            def add(name,location,extra=(),shipment=None):
                key=keys[name]
                effects=[{"set_fact":[key,"resolved"]}]
                if shipment:
                    effects.append({"edward_ship":[link,shipment]})
                beat=Storylet(id="trade_"+name,trigger="doom",once=True,
                    tags=["edward-timed"],beat="Private trade commitment.",
                    preconditions=[{"location_is":location},{"clock_minute_gte":start+1},
                        {"fact_is":[key,"open"]},*extra],effects=effects)
                world.story.storylets[beat.id]=beat
            add("first",origin,shipment=4)
            add("second",origin,shipment=2)
            add("received",destination,[{"shipment_delivered":["trade_first",link,4]}])
            add("received_second",destination,[{"shipment_delivered":["trade_second",link,2]}])
            add("wrong_receipt",destination,[{"shipment_delivered":["trade_first",link,2]}])
            add("wrong_place",origin,[{"shipment_delivered":["trade_first",link,4]}])
            routes.set_open(origin,destination,False)
            world.advance_clock(60)
            self.assertEqual(stock.stock(source,"grain"),8)
            routes.set_open(origin,destination,True)
            world.advance_clock(1)  # tick latency would deliver one minute too early
            self.assertEqual(stock.stock(source,"grain"),8)
            world.advance_clock(59)
            self.assertEqual(stock.stock(source,"grain"),4)
            self.assertEqual(stock.stock(target,"grain"),1)
            self.assertEqual(stock.in_transit("grain"),4)
            self.assertEqual(world.story.fired.get("trade_second",0),0)
            self.assertEqual(world.story.fired.get("trade_received",0),0)
            saved=snapshot(session)
            fork=restore(json.loads(json.dumps(saved)),factory=lambda:factory([]),scope="synthetic")
            w,ledger=fork[0].ledger,fork[1].ledger
            self.assertEqual(ledger.in_transit("grain"),4)
            w.advance_clock(60)
            self.assertEqual(ledger.in_transit("grain"),6)
            self.assertEqual(ledger.stock(source,"grain"),2)
            w.advance_clock(179)
            self.assertEqual(ledger.stock(target,"grain"),1)
            self.assertEqual(w.story.fired.get("trade_received",0),0)
            w.advance_clock(1)
            self.assertEqual(ledger.stock(target,"grain"),5)
            self.assertEqual(ledger.in_transit("grain"),2)
            self.assertEqual(w.story.fired.get("trade_received",0),1)
            self.assertEqual(w.story.fired.get("trade_received_second",0),0)
            w.advance_clock(60)
            self.assertEqual(ledger.stock(target,"grain"),7)
            self.assertEqual(ledger.in_transit("grain"),0)
            self.assertTrue(ledger.is_conserved())
            self.assertEqual(w.story.fired.get("trade_received_second",0),1)
            self.assertEqual(w.story.fired.get("trade_wrong_receipt",0),0)
            self.assertEqual(w.story.fired.get("trade_wrong_place",0),0)
            flows=[f for f in ledger.flows() if f.reason=="storylet-shipment:trade_first"]
            self.assertEqual([(f.kind,f.amount) for f in flows],[("ship",4),("deliver",4)])
            self.assertEqual(flows[1].tick-flows[0].tick,4)
            self.assertEqual(stock.stock(target,"grain"),1)  # original fork unchanged
            self.assertNotIn("trade_received",str(fork[0].observation_queue.get_all()))
            saved2=snapshot(fork)
            close(fork)
            fork=None
            fork=restore(json.loads(json.dumps(saved2)),factory=lambda:factory([]),scope="synthetic")
            fork[0].ledger.advance_clock(60)
            self.assertEqual(fork[1].ledger.stock(target,"grain"),7)
            self.assertEqual(fork[0].ledger.story.fired.get("trade_received",0),1)
        finally:
            if fork: close(fork)
            close(session)


    def test_native_warm_npc_can_choose_lower_weight_alternative(self):
        import time
        from concordia.components.game_master.switch_act import DEFAULT_RESOLUTION_COMPONENT_KEY
        from concordia.typing.entity import free_action_spec
        from examples.adventure.runner import RichLocalMockModel
        from examples.adventure.story_state import Storylet
        from examples.adventure.world_ledger import NpcTier
        from scripts.native_session_rehearsal import initial,close
        class ChoiceModel(RichLocalMockModel):
            def sample_text(self,prompt,**kwargs):
                if "EXECUTE diagnostic_keep_reserve" in prompt:
                    return "EXECUTE diagnostic_keep_reserve"
                return super().sample_text(prompt,**kwargs)
        session=initial([],model=ChoiceModel())
        try:
            sim,resources,routes,notices,macro=session
            world=sim.ledger
            routes.set_open("watch_house","storehouse",False)
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            npc=world.get_npc("Oren")
            loc=npc.location_id
            key="edward.offscreen.trade_policy"
            world.set_world_fact(key,"undecided")
            for id,weight,outcome in [("sell_reserve",9,"sold"),("keep_reserve",1,"kept")]:
                beat=Storylet(id="diagnostic_"+id,trigger="warm",once=True,
                    weight=weight,tags=["edward-offscreen"],beat=id.replace("_"," "),
                    preconditions=[{"npc_present":"Oren"},{"location_is":loc},
                                   {"fact_is":[key,"undecided"]}],
                    effects=[{"set_fact":[key,outcome]}])
                world.story.storylets[beat.id]=beat
            director=world.director
            move=director.choose_warm_move(npc)
            self.assertEqual(move.storylet.id,"diagnostic_sell_reserve")
            self.assertEqual(len(move.offered),2)
            self.assertIn("EXECUTE diagnostic_keep_reserve",move.call_to_action)
            resolver=sim.game_master.get_component(DEFAULT_RESOLUTION_COMPONENT_KEY)
            # Changing a lower-weight offer after it was presented must
            # invalidate the digest, even if the native ID is unchanged.
            changed=world.story.storylets["diagnostic_keep_reserve"]
            changed.effects=[{"set_fact":[key,"seized"]}]
            resolver._resolve_warm_turn("Oren","EXECUTE diagnostic_keep_reserve",
                                       move,loc,time.perf_counter())
            self.assertEqual(world.to_dict()["world_facts"][key],"undecided")
            changed.effects=[{"set_fact":[key,"kept"]}]
            move=director.choose_warm_move(world.get_npc("Oren"))
            actor=sim.roster.get_live_entity("Oren")
            decision=actor.act(free_action_spec(call_to_action=move.call_to_action,
                                                tag="diagnostic"))
            resolver._resolve_warm_turn("Oren",decision,move,loc,time.perf_counter())
            self.assertEqual(world.to_dict()["world_facts"][key],"kept")
            self.assertEqual(world.story.fired.get("diagnostic_keep_reserve",0),1)
            self.assertEqual(world.story.fired.get("diagnostic_sell_reserve",0),0)
            self.assertNotIn("diagnostic_keep_reserve",
                str(sim.observation_queue.get_all().get(world.player_name,[])))
        finally:
            close(session)


    def test_native_political_mandate_revocation_and_unilateral_stance(self):
        import json
        import time
        from concordia.components.game_master.switch_act import DEFAULT_RESOLUTION_COMPONENT_KEY
        from examples.adventure.story_state import Storylet
        from examples.adventure.world_ledger import NpcTier
        from scripts.native_session_rehearsal import initial,close,snapshot,factory
        from integrations.adventure_checkpoint import restore
        session=initial([])
        fork=None
        try:
            sim,resources,routes,notices,macro=session
            world=sim.ledger
            origin,dest="watch_house","storehouse"
            routes.set_open(origin,dest,False)
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            fac=world.story.factions["ferrymen"]
            opponent=world.story.factions["watch"]
            asset="road_watch_house_storehouse"
            fac.assets.extend([asset,"diplomacy"])
            road_key="edward.offscreen.mandate.ferrymen."+asset
            diplomacy_key="edward.offscreen.mandate.ferrymen.diplomacy"
            road_result="edward.offscreen.road_decision"
            diplomacy_result="edward.offscreen.stance_decision"
            world.set_world_fact(road_result,"open")
            world.set_world_fact(diplomacy_result,"open")
            road=Storylet(id="political_reopen",trigger="warm",once=True,
                tags=["edward-offscreen"],beat="Consider reopening the authorized route.",
                preconditions=[{"npc_present":"Oren"},{"location_is":origin},
                    {"mandate_is":["ferrymen",asset,"Oren"]},{"fact_is":[road_result,"open"]}],
                effects=[{"set_fact":[road_result,"ordered"]},
                    {"edward_road_order":["ferrymen",origin,dest,False,True]}])
            stance=Storylet(id="political_stance",trigger="warm",once=True,
                tags=["edward-offscreen"],beat="Consider a unilateral protest.",
                preconditions=[{"npc_present":"Oren"},{"location_is":origin},
                    {"mandate_is":["ferrymen","diplomacy","Oren"]},
                    {"fact_is":[diplomacy_result,"open"]}],
                effects=[{"set_fact":[diplomacy_result,"ordered"]},
                    {"edward_diplomatic_stance":["ferrymen","watch",-1,-5,
                                               "PRIVATE_POLITICAL_PROTEST_931"]}])
            world.story.storylets.update({road.id:road,stance.id:stance})
            director=world.director
            resolver=sim.game_master.get_component(DEFAULT_RESOLUTION_COMPONENT_KEY)
            def offer():
                return director.choose_warm_move(world.get_npc("Oren"))
            def execute(move,id):
                return resolver._resolve_warm_turn("Oren","EXECUTE "+id,move,
                    origin,time.perf_counter())
            # Membership and a controlled asset alone are insufficient.
            self.assertIsNone(offer().storylet)
            world.set_world_fact(road_key,"Oren")
            move=offer()
            self.assertEqual(move.storylet.id,road.id)
            world.set_world_fact(road_key,"Revoked")
            execute(move,road.id)
            self.assertFalse(routes.routes[(origin,dest)].open)
            self.assertEqual(world.story.fired.get(road.id,0),0)
            world.set_world_fact(diplomacy_key,"Oren")
            move=offer()
            self.assertEqual(move.storylet.id,stance.id)
            execute(move,stance.id)
            self.assertEqual(fac.standing["watch"],-5)
            self.assertEqual(opponent.standing["ferrymen"],-1)
            self.assertNotIn("PRIVATE_POLITICAL_PROTEST_931",str(opponent.recent_actions))
            self.assertNotIn("turf_war_ferrymen_watch",world.to_dict()["world_facts"])
            self.assertNotIn("PRIVATE_POLITICAL_PROTEST_931",director.notes_for_scene())
            self.assertNotIn("PRIVATE_POLITICAL_PROTEST_931",
                str(sim.observation_queue.get_all().get(world.player_name,[])))
            self.assertIn("PRIVATE_POLITICAL_PROTEST_931",
                str(sim.observation_queue.get_all().get("Oren",[])))
            # Authority and faction state use the existing native checkpoint.
            world.set_world_fact(road_key,"Oren")
            saved=snapshot(session)
            fork=restore(json.loads(json.dumps(saved)),factory=lambda:factory([]),scope="synthetic")
            fs,_,fr,_,_=fork
            fw=fs.ledger
            self.assertEqual(fw.story.factions["ferrymen"].standing["watch"],-5)
            self.assertEqual(fw.story.factions["watch"].standing["ferrymen"],-1)
            move=fw.director.choose_warm_move(fw.get_npc("Oren"))
            self.assertEqual(move.storylet.id,road.id)
            fr.resolve_warm(fw.director,"Oren",move,"EXECUTE "+road.id,origin)
            self.assertTrue(fr.routes[(origin,dest)].open)
            self.assertFalse(routes.routes[(origin,dest)].open)
            self.assertEqual(fw.story.fired[road.id],1)
            # Foreground model output cannot grant its own mandate.
            rejection=fr.review_foreground({"world_facts":{road_key:fw.player_name}},
                                          fw.player_name,None)
            self.assertIn("reviewed resolution",rejection)
            self.assertEqual(fw.to_dict()["world_facts"][road_key],"Oren")
        finally:
            if fork: close(fork)
            close(session)


    def test_native_disputed_control_differs_from_lawful_transfer(self):
        import json
        from examples.adventure.story_state import Storylet
        from examples.adventure.world_ledger import NpcTier
        from scripts.native_session_rehearsal import initial,close,snapshot,factory
        from integrations.adventure_checkpoint import restore
        session=initial([])
        forks=[]
        try:
            sim,resources,routes,notices,macro=session
            world=sim.ledger
            loc,dest="watch_house","storehouse"
            routes.set_open(loc,dest,False)
            world.apply_delta({"move_to":"north","advance_minutes":15},
                              acting_entity="Tarin",narrative_event="")
            sim.roster.rebalance_tiers()
            for name in ("Oren","Tarin"):
                sim.roster.rehydrate_from_cold(name,target_tier=NpcTier.WARM)
                self.assertEqual(world.get_npc(name).location_id,loc)
                self.assertEqual(world.get_npc(name).tier,NpcTier.WARM)
            faction="ferrymen"
            asset="road_watch_house_storehouse"
            world.story.factions[faction].assets.append(asset)
            title="edward.offscreen.mandate."+faction+"."+asset
            control="edward.offscreen.control."+faction+"."+asset
            willing="edward.offscreen.willing."+faction+"."+asset
            outcome="edward.offscreen.handover_decision"
            old_order="edward.offscreen.old_order"
            new_order="edward.offscreen.new_order"
            world.set_world_fact(title,"Oren")
            for key in (willing,outcome,old_order,new_order):
                world.set_world_fact(key,"open")
            def add(id,actor,conditions,effects,tags=()):
                beat=Storylet(id=id,trigger="warm",once=True,
                    tags=["edward-offscreen",*tags],beat="Private local choice "+id,
                    preconditions=[{"npc_present":actor},{"location_is":loc},*conditions],
                    effects=effects)
                world.story.storylets[id]=beat
            add("accept_control","Tarin",[{"fact_is":[willing,"open"]}],
                [{"set_fact":[willing,"Tarin"]}],["edward-accept-control"])
            for mode in ("control","lawful"):
                condition="control_is" if mode=="control" else "mandate_is"
                add("handover_"+mode,"Oren",[{"npc_present":"Tarin"},
                    {condition:[faction,asset,"Oren"]},{"fact_is":[outcome,"open"]}],
                    [{"set_fact":[outcome,mode]},
                     {"edward_control_handover":[faction,asset,"Oren","Tarin","accept_control",mode]}])
            add("former_order","Oren",[{"mandate_is":[faction,asset,"Oren"]},
                {"fact_is":[old_order,"open"]}],
                [{"set_fact":[old_order,"ordered"]},
                 {"edward_road_order":[faction,loc,dest,False,True]}])
            add("controller_order","Tarin",[{"control_is":[faction,asset,"Tarin"]},
                {"fact_is":[new_order,"open"]}],
                [{"set_fact":[new_order,"ordered"]},
                 {"edward_road_order":[faction,loc,dest,False,True]}])
            def offer(s,name):
                return self._political_offer(s,name)
            def execute(s,name,move,id):
                return s[2].resolve_warm(s[0].ledger.director,name,move,"EXECUTE "+id,loc)
            def offered(move,id):
                return id in [item[0] for item in getattr(move,"offered",())]
            self.assertFalse(offered(offer(session,"Oren"),"handover_control"))
            # A bare willingness fact without the independent native choice
            # and receipt is not acceptance.
            world.set_world_fact(willing,"Tarin")
            self.assertFalse(offered(offer(session,"Oren"),"handover_control"))
            world.set_world_fact(willing,"open")
            execute(session,"Tarin",offer(session,"Tarin"),"accept_control")
            self.assertEqual(world.to_dict()["world_facts"][willing],"Tarin")
            self.assertEqual(world.story.fired["accept_control"],1)
            saved=snapshot(session)
            for mode in ("control","lawful"):
                fork=restore(json.loads(json.dumps(saved)),factory=lambda:factory([]),scope="synthetic")
                forks.append(fork)
                w=fork[0].ledger
                stale=offer(fork,"Oren")
                self.assertTrue(offered(stale,"handover_"+mode))
                result=execute(fork,"Oren",stale,"handover_"+mode)
                self.assertTrue(result)
                facts=w.to_dict()["world_facts"]
                self.assertEqual(facts[control],"Tarin")
                self.assertEqual(facts[title],"Oren" if mode=="control" else "Tarin")
                self.assertEqual(facts[willing],"consumed")
                self.assertFalse(offered(offer(fork,"Oren"),"former_order"))
                execute(fork,"Oren",stale,"former_order")
                self.assertFalse(fork[2].routes[(loc,dest)].open)
                self.assertTrue(offered(offer(fork,"Tarin"),"controller_order"))
                execute(fork,"Tarin",offer(fork,"Tarin"),"controller_order")
                self.assertTrue(fork[2].routes[(loc,dest)].open)
                self.assertEqual(w.story.fired["handover_"+mode],1)
                self.assertNotIn("handover_"+mode,str(fork[0].observation_queue.get_all().get(w.player_name,[])))
                saved2=snapshot(fork)
                restored=restore(json.loads(json.dumps(saved2)),factory=lambda:factory([]),scope="synthetic")
                forks.append(restored)
                self.assertEqual(restored[0].ledger.to_dict()["world_facts"][control],"Tarin")
                self.assertTrue(restored[2].routes[(loc,dest)].open)
            self.assertEqual(world.to_dict()["world_facts"][title],"Oren")
            self.assertNotIn(control,world.to_dict()["world_facts"])
            self.assertFalse(routes.routes[(loc,dest)].open)
        finally:
            for fork in reversed(forks): close(fork)
            close(session)


    def test_native_contested_control_requires_reviewed_current_displacement(self):
        import json
        from examples.adventure.story_state import Storylet
        from examples.adventure.world_ledger import NpcTier
        from integrations.adventure_physical import PhysicalBinding
        from integrations.adventure_checkpoint import restore
        from scripts.native_session_rehearsal import initial,close,snapshot,factory
        session=initial([])
        forks=[]
        try:
            sim,resources,routes,notices,macro=session
            world=sim.ledger
            loc,dest="watch_house","storehouse"
            routes.set_open(loc,dest,False)
            world.apply_delta({"move_to":"north","advance_minutes":15},
                              acting_entity="Tarin",narrative_event="")
            sim.roster.rebalance_tiers()
            for name in ("Oren","Tarin"):
                sim.roster.rehydrate_from_cold(name,target_tier=NpcTier.WARM)
            routes.physical.close()
            physical=PhysicalBinding(routes,resources,{
                "Tarin":{"holder":"body:tarin","abilities":{
                    "diagnostic_contact":{"status":"established","source":"fixture:reviewed",
                        "limits":"Synthetic local contact only","cost":{}}}},
                "Oren":{"holder":"body:oren","abilities":{}}
            },scope="synthetic")
            faction,asset="ferrymen","road_watch_house_storehouse"
            world.story.factions[faction].assets.append(asset)
            title="edward.offscreen.mandate."+faction+"."+asset
            control="edward.offscreen.control."+faction+"."+asset
            decision="edward.offscreen.disputed_control"
            world.set_world_fact(title,"Oren")
            world.set_world_fact(decision,"open")
            aid="integration-test-political-contact"
            iid="integration-test-political-injury"
            beat=Storylet(id="disputed_control",trigger="warm",once=True,
                tags=["edward-offscreen","edward-reviewed-displacement"],
                beat="Decide whether to assume disputed local control.",
                preconditions=[{"npc_present":"Tarin"},{"npc_present":"Oren"},
                    {"location_is":loc},{"fact_is":[decision,"open"]}],
                effects=[{"set_fact":[decision,"disputed"]},
                    {"edward_control_displacement":[faction,asset,"Oren","Tarin",aid,iid]}])
            world.story.storylets[beat.id]=beat
            def offer(s):
                return self._political_offer(s,"Tarin")
            def offered(s):
                return beat.id in [x[0] for x in getattr(offer(s),"offered",())]
            self.assertFalse(offered(session))
            physical.attempt(id=aid,actor="Tarin",ability="diagnostic_contact",target="Oren",
                controller="world",action="Attempt diagnostic contact.",evidence="fixture:attempt")
            physical.respond(incoming=aid,id="integration-test-political-response",actor="Oren",
                ability=None,controller="world",action="No response.",cue="Observed attempt.",
                evidence="fixture:response")
            self.assertFalse(offered(session))
            physical.review_interaction(aid,result="contact",evidence="fixture:confirmed-contact")
            self.assertFalse(offered(session))
            physical.record_injury(id=iid,attempt=aid,description="Reviewed movement restriction.",
                blocks=[],prevents_movement=True,evidence="fixture:reviewed-injury",
                min_recovery_minutes=1)
            self.assertTrue(offered(session))
            self.assertNotIn(control,world.to_dict()["world_facts"])
            saved=snapshot(session)
            for recovered in (True,False):
                fork=restore(json.loads(json.dumps(saved)),factory=lambda:factory([]),scope="synthetic")
                forks.append(fork)
                w,fr=fork[0].ledger,fork[2]
                move=offer(fork)
                self.assertTrue(offered(fork))
                if recovered:
                    w.advance_clock(1)
                    fr.physical.recover(iid,evidence="fixture:reviewed-recovery")
                    self.assertFalse(offered(fork))
                result=fr.resolve_warm(w.director,"Tarin",move,"EXECUTE "+beat.id,loc)
                if recovered:
                    self.assertEqual(json.loads(result)["status"],"blocked")
                    self.assertNotIn(control,w.to_dict()["world_facts"])
                    self.assertEqual(w.story.fired.get(beat.id,0),0)
                else:
                    self.assertTrue(result)
                    self.assertEqual(w.to_dict()["world_facts"][control],"Tarin")
                    self.assertEqual(w.to_dict()["world_facts"][title],"Oren")
                    self.assertEqual(json.loads(result)["political"]["physical_receipt"]["injury"],iid)
                    self.assertEqual(w.story.fired[beat.id],1)
                    self.assertFalse(offered(fork))
                    self.assertNotIn("disputed_control",
                        str(fork[0].observation_queue.get_all().get(w.player_name,[])))
            self.assertNotIn(control,world.to_dict()["world_facts"])
        finally:
            for fork in reversed(forks): close(fork)
            close(session)


    def _local_political_fixture(self,*,treaty=False,session=None):
        from examples.adventure.world_ledger import NpcTier
        from integrations.adventure_physical import PhysicalBinding
        from scripts.native_session_rehearsal import initial,close
        session=initial([]) if session is None else session
        try:
            sim,resources,routes,_,_=session
            w=sim.ledger
            loc,dest="watch_house","storehouse"
            routes.set_open(loc,dest,False)
            names=("Tarin","Mera") if treaty else ("Tarin","Oren")
            for name in names:
                if w.get_npc(name).location_id!=loc:
                    w.apply_delta({"move_to":"north","advance_minutes":15},acting_entity=name,narrative_event="")
            sim.roster.rebalance_tiers()
            for name in names:
                sim.roster.rehydrate_from_cold(name,target_tier=NpcTier.WARM)
                self.assertEqual(w.get_npc(name).location_id,loc)
                self.assertEqual(w.get_npc(name).tier,NpcTier.WARM)
            routes.physical.close()
            PhysicalBinding(routes,resources,{
                name:{"holder":"body:"+name.lower(),"abilities":{
                    "diagnostic_contact":{"status":"established","source":"fixture:reviewed",
                        "limits":"Synthetic local contact only","cost":{}}}}
                for name in names},scope="synthetic")
            return session
        except Exception:
            close(session)
            raise

    def _political_offer(self,s,actor):
        # Exercise sequential native actor rehydration with only one Warm
        # slot, as the real default emotional fixture is configured.
        from examples.adventure.world_ledger import NpcTier
        sim=s[0]
        w=sim.ledger
        npc=w.get_npc(actor)
        if npc is not None and npc.tier!=NpcTier.DEAD and npc.location_id=="watch_house":
            for other in w.npcs_in_tier(NpcTier.WARM):
                if other.name!=actor:
                    sim.roster.hibernate_to_cold(other.name)
            sim.roster.demote_to_warm(actor)
        return w.director.choose_warm_move(w.get_npc(actor))

    def test_offscreen_npcs_start_unscripted_dialogue_without_inventing_agreement(self):
        from examples.adventure.runner import RichLocalMockModel
        from scripts.native_session_rehearsal import initial,close,snapshot,factory
        from integrations.adventure_turn_review import advance_world_step
        from integrations.adventure_talemate_progression import prepare
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_talemate_scene import _entry
        from core.turns import digest
        from examples.adventure import roster_manager,world_ledger
        from concordia.components.agent.memory import DEFAULT_MEMORY_COMPONENT_KEY
        import json
        class DialogueModel(RichLocalMockModel):
            choice=""
            def sample_text(self,prompt,**kwargs):
                if "SPEAK TO <exact name>" in prompt:
                    return self.choice
                return super().sample_text(prompt,**kwargs)
        model=DialogueModel()
        session=self._local_political_fixture(treaty=True,session=initial([],model=model))
        restored=None
        try:
            sim=session[0];w=sim.ledger
            move=self._political_offer(session,"Tarin")
            self.assertIn("Mera",move.recipients)
            self.assertNotIn(w.player_name,move.recipients)
            facts=w.to_dict()["world_facts"].copy()
            before=sim.player_steps_completed
            model.choice="SPEAK TO Mera: I refuse to support your proposed levy."
            advance_world_step(sim,actor="Tarin",scope="synthetic")
            rows=[e for e in w.get_narrative_log() if e["kind"]=="offscreen_address"]
            self.assertEqual(len(rows),1)
            self.assertEqual(json.loads(rows[0]["text"])["address"],
                {"recipient":"Mera","words":"I refuse to support your proposed levy."})
            self.assertIn("I refuse to support your proposed levy.",str(sim.observation_queue.get_all().get("Mera",())))
            self.assertNotIn("I refuse to support your proposed levy.",str(sim.observation_queue.get_all().get(w.player_name,())))
            self.assertEqual(facts,w.to_dict()["world_facts"])
            self.assertEqual(before,sim.player_steps_completed)
            saved=snapshot(session)
            exact={rows[0]["id"]:digest(_entry(rows[0]))}
            for actor in ("Tarin","Mera"):
                brief=prepare(saved,actor=actor,reviewed_hashes=exact,
                    reviewer="Fixture independent dialogue review",scope="synthetic")["packet"]
                self.assertEqual("offscreen_address",brief["sources"][0]["kind"])
                self.assertEqual(actor,brief["actor"])
            with self.assertRaises(ValueError):
                prepare(saved,actor="Oren",reviewed_hashes=exact,
                    reviewer="Fixture unrelated NPC",scope="synthetic")
            with self.assertRaises(ValueError):
                prepare(saved,actor=w.player_name,reviewed_hashes=exact,
                    reviewer="Fixture absent player",scope="synthetic")
            # A different real NPC now owns the response, not the sender.
            self._political_offer(session,"Mera")
            model.choice="SPEAK TO Tarin: Then explain who will pay the workers."
            advance_world_step(sim,actor="Mera",scope="synthetic")
            rows=[e for e in w.get_narrative_log() if e["kind"]=="offscreen_address"]
            self.assertEqual([e["actor"] for e in rows],["Tarin","Mera"])
            self.assertIn("Then explain who will pay the workers.",str(sim.observation_queue.get_all().get("Tarin",())))
            self.assertEqual(facts,w.to_dict()["world_facts"])
            self.assertEqual(before,sim.player_steps_completed)
            # The addressed observation was actually consumed into Mera's
            # original individual bank. Native hibernation and reload must
            # retain it, not reconstruct it from an omniscient journal.
            self._political_offer(session,"Mera")
            mera=sim.roster.get_live_entity("Mera")
            self.assertIsNotNone(mera)
            memory=mera.get_component(DEFAULT_MEMORY_COMPONENT_KEY)
            memory.update()
            self.assertIn("I refuse to support your proposed levy.",str(roster_manager.extract_entity_memories(mera)))
            sim.roster.hibernate_to_cold("Mera")
            restored=restore(json.loads(json.dumps(snapshot(session))),
                factory=lambda:factory([],model=model),scope="synthetic")
            peer=restored[0].roster.rehydrate_from_cold("Mera",target_tier=world_ledger.NpcTier.WARM)
            self.assertIn("I refuse to support your proposed levy.",str(roster_manager.extract_entity_memories(peer)))
            self.assertNotIn("I refuse to support your proposed levy.",str(
                roster_manager.extract_entity_memories(restored[0].player_entity)))
            # An unoffered target cannot receive an invented conversation.
            self._political_offer(session,"Tarin")
            model.choice="SPEAK TO "+w.player_name+": You must obey."
            advance_world_step(sim,actor="Tarin",scope="synthetic")
            self.assertEqual(2,len([e for e in w.get_narrative_log() if e["kind"]=="offscreen_address"]))
        finally:
            if restored is not None:close(restored)
            close(session)

    def _political_execute(self,s,actor,id,move=None,*,native=False):
        w=s[0].ledger
        if move is None:
            move=self._political_offer(s,actor)
        if native:
            import time
            from concordia.components.game_master.switch_act import DEFAULT_RESOLUTION_COMPONENT_KEY
            resolver=s[0].game_master.get_component(DEFAULT_RESOLUTION_COMPONENT_KEY)
            return resolver._resolve_warm_turn(actor,"EXECUTE "+id,move,"watch_house",time.perf_counter())
        return s[2].resolve_warm(w.director,actor,move,"EXECUTE "+id,"watch_house")

    def _political_has(self,s,actor,id):
        return id in [x[0] for x in getattr(self._political_offer(s,actor),"offered",())]

    def _agreement_diagnostic(self,s,terms,actor,id):
        from integrations.adventure_political import _parties,_offer_receipt,plan
        from integrations.adventure_offscreen import _allowed
        w=s[0].ledger
        npc=w.get_npc(actor)
        b=w.story.storylets[id]
        loc="watch_house"
        return {"minute":w.clock_minutes,"expires":terms["expires"],
            "parties":[(n,w.get_npc(n).tier.value,w.get_npc(n).location_id)
                for n in (terms["proposer"],terms["recipient"])],
            "parties_ok":_parties(w,terms,loc),
            "receipt_ok":_offer_receipt(w,"make_offer",terms,loc),
            "allowed":_allowed(b,npc),
            "eligible":b in w.director.eligible("warm",location_id=loc,npc_name=actor),
            "plan":plan(w,b,b.effects[1],actor,loc),
            "facts":{k:v for k,v in w.to_dict()["world_facts"].items() if k.startswith("edward.offscreen.")},
            "native_offer":w.story.storylets["make_offer"].effects,
            "offer_log":[e for e in w.get_narrative_log() if e["kind"]=="offscreen_resolution"]}

    def _political_beat(self,w,id,actor,conditions,effect,tags,*,location="watch_house"):
        from examples.adventure.story_state import Storylet
        fact="edward.offscreen.event."+id
        w.set_world_fact(fact,"open")
        beat=Storylet(id=id,trigger="warm",once=True,beat="Private local choice "+id,
            tags=["edward-offscreen",*tags],
            preconditions=[{"npc_present":actor},{"location_is":location},
                {"fact_is":[fact,"open"]},*conditions],
            effects=[{"set_fact":[fact,"resolved"]},effect])
        w.story.storylets[id]=beat
        return beat

    def test_native_succession_requires_death_recognition_and_established_successor(self):
        import json
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_political import review_death_notice
        from scripts.native_session_rehearsal import close,snapshot,factory
        s=self._local_political_fixture()
        forks=[]
        try:
            sim,_,routes,_,_=s
            w=sim.ledger
            faction,asset="ferrymen","road_watch_house_storehouse"
            w.story.factions[faction].assets.append(asset)
            title="edward.offscreen.mandate."+faction+"."+asset
            control="edward.offscreen.control."+faction+"."+asset
            successor="edward.offscreen.successor."+faction+"."+asset
            w.set_world_fact(title,"Oren")
            w.set_world_fact(successor,"Tarin")
            did="integration-test-succession-death"
            self._political_beat(w,"succeed_road","Tarin",
                [{"fact_is":[successor,"Tarin"]}],
                {"edward_succession":[faction,asset,"Oren","Tarin",did]},
                ["edward-reviewed-succession"])
            self.assertFalse(self._political_has(s,"Tarin","succeed_road"))
            p=routes.physical
            a=p.attempt(id="integration-test-succession-contact",actor="Tarin",
                ability="diagnostic_contact",target="Oren",controller="world",
                action="Attempt diagnostic contact.",evidence="fixture:attempt")
            p.respond(incoming=a.id,id="integration-test-succession-response",actor="Oren",
                ability=None,controller="world",action="No response.",cue="Observed attempt.",
                evidence="fixture:response")
            p.review_interaction(a.id,result="contact",evidence="fixture:contact")
            i=p.record_injury(id="integration-test-succession-injury",attempt=a.id,
                description="Reviewed terminal injury.",blocks=[],prevents_movement=True,
                evidence="fixture:injury",min_recovery_minutes=1)
            p.record_death(sim,id=did,incoming=a.id,injury=i.id,
                evidence="fixture:death",scope="synthetic")
            self.assertFalse(self._political_has(s,"Tarin","succeed_road"))
            self.assertEqual(w.to_dict()["world_facts"][title],"Oren")
            review_death_notice(sim,deceased="Oren",viewer="Tarin",
                                evidence="fixture:recognized-death",scope="synthetic")
            self.assertTrue(self._political_has(s,"Tarin","succeed_road"))
            self.assertIn("Oren has died",str(sim.observation_queue.get_all().get("Tarin",[])))
            self.assertNotIn("Oren has died",str(sim.observation_queue.get_all().get(w.player_name,[])))
            saved=snapshot(s)
            for contested in (True,False):
                fork=restore(json.loads(json.dumps(saved)),factory=lambda:factory([]),scope="synthetic")
                forks.append(fork)
                fw=fork[0].ledger
                move=self._political_offer(fork,"Tarin")
                if contested:
                    fw.set_world_fact(control,"Other controller")
                    self.assertFalse(self._political_has(fork,"Tarin","succeed_road"))
                result=self._political_execute(fork,"Tarin","succeed_road",move)
                if contested:
                    self.assertEqual(json.loads(result)["status"],"blocked")
                    self.assertEqual(fw.to_dict()["world_facts"][title],"Oren")
                else:
                    self.assertEqual(json.loads(result)["political"]["death_receipt"],did)
                    self.assertEqual(fw.to_dict()["world_facts"][title],"Tarin")
                    self.assertEqual(fw.to_dict()["world_facts"][control],"Tarin")
                    self.assertEqual(fw.story.fired["succeed_road"],1)
                    self.assertIsNone(fork[0].roster.get_live_entity("Oren"))
                    self.assertFalse(self._political_has(fork,"Tarin","succeed_road"))
            self.assertEqual(w.to_dict()["world_facts"][title],"Oren")
        finally:
            for fork in reversed(forks): close(fork)
            close(s)

    def _install_local_agreement(self,s,kind):
        from core.turns import digest
        w=s[0].ledger
        proposer,recipient=("Tarin","Mera") if kind=="treaty" else ("Tarin","Oren")
        terms={"id":"diagnostic_"+kind,"kind":kind,"proposer":proposer,
            "recipient":recipient,"location":"watch_house",
            "expires":w.clock_minutes+20,"terms":"Private diagnostic "+kind+" terms."}
        if kind=="bribe":
            asset="road_watch_house_storehouse"
            w.story.factions["ferrymen"].assets.append(asset)
            w.set_world_fact("edward.offscreen.mandate.ferrymen."+asset,recipient)
            terms.update(faction="ferrymen",asset=asset,resource="coin",amount=3)
            s[1].ledger.deposit("body:tarin","coin",5)
            s[1].ledger.deposit("body:oren","coin",1)
        else:
            for f,actor in (("ferrymen",proposer),("watch",recipient)):
                w.story.factions[f].assets.append("diplomacy")
                w.set_world_fact("edward.offscreen.mandate."+f+".diplomacy",actor)
            terms.update(proposer_faction="ferrymen",recipient_faction="watch")
        key="edward.offscreen.agreement."+terms["id"]
        w.set_world_fact(key,"open")
        self._political_beat(w,"make_offer",proposer,[{"npc_present":recipient}],
            {"edward_offer":terms},["edward-local-agreement"])
        for accept in (True,False):
            self._political_beat(w,"accept_offer" if accept else "decline_offer",recipient,
                [{"npc_present":proposer}],
                {"edward_answer":["make_offer",copy.deepcopy(terms),accept]},["edward-local-agreement"])
        self._political_beat(w,"repudiate_offer",recipient,[{"npc_present":proposer}],
            {"edward_repudiate":["make_offer",copy.deepcopy(terms),"accept_offer",recipient]},
            ["edward-local-agreement"])
        return terms,key,digest(terms)

    def test_native_corrupt_offer_requires_two_choices_and_conserved_private_payment(self):
        import json
        from integrations.adventure_checkpoint import restore
        from scripts.native_session_rehearsal import close,snapshot,factory
        s=self._local_political_fixture()
        forks=[]
        try:
            sim,res,routes,_,_=s
            w=sim.ledger
            terms,key,h=self._install_local_agreement(s,"bribe")
            self.assertFalse(self._political_has(s,"Oren","accept_offer"))
            w.set_world_fact(key,"pending:"+h)
            self.assertFalse(self._political_has(s,"Oren","accept_offer"))
            w.set_world_fact(key,"open")
            self._political_execute(s,"Tarin","make_offer",native=True)
            self.assertEqual(w.to_dict()["world_facts"][key],"pending:"+h)
            self.assertEqual(res.ledger.stock("body:tarin","coin"),5)
            self.assertIn("Tarin proposes",str(sim.observation_queue.get_all().get("Oren",[])))
            self.assertIn("3 coin",str(sim.observation_queue.get_all().get("Oren",[])))
            self.assertIn("3 coin",self._political_offer(s,"Oren").call_to_action)
            self.assertEqual(w.get_npc("Tarin").tier.value,"cold")
            self.assertNotIn("diagnostic_bribe",str(sim.observation_queue.get_all().get(w.player_name,[])))
            saved=snapshot(s)
            for mode in ("decline","insufficient","accept"):
                fork=restore(json.loads(json.dumps(saved)),factory=lambda:factory([]),scope="synthetic")
                forks.append(fork)
                fw,stock=fork[0].ledger,fork[1].ledger
                if mode=="insufficient":
                    stock.transfer("body:tarin","body:oren","coin",4,reason="fixture:separate-payment")
                    self.assertFalse(self._political_has(fork,"Oren","accept_offer"))
                    self.assertEqual(fw.to_dict()["world_facts"][key],"pending:"+h)
                    continue
                self.assertTrue(self._political_has(fork,"Oren",mode+"_offer"),
                    self._agreement_diagnostic(fork,terms,"Oren",mode+"_offer"))
                self._political_execute(fork,"Oren",mode+"_offer",native=True)
                self.assertEqual(fw.to_dict()["world_facts"][key],
                                 ("signed:" if mode=="accept" else "declined:")+h)
                self.assertEqual(stock.stock("body:tarin","coin"),2 if mode=="accept" else 5)
                self.assertEqual(stock.stock("body:oren","coin"),4 if mode=="accept" else 1)
                self.assertTrue(stock.is_conserved())
                self.assertFalse(fork[2].routes[("watch_house","storehouse")].open)
                self.assertFalse(self._political_has(fork,"Oren","accept_offer"))
                self.assertNotIn("diagnostic_bribe",str(fork[0].observation_queue.get_all().get(fw.player_name,[])))
                saved2=snapshot(fork)
                other=restore(json.loads(json.dumps(saved2)),factory=lambda:factory([]),scope="synthetic")
                forks.append(other)
                self.assertEqual(other[1].ledger.stock("body:oren","coin"),4 if mode=="accept" else 1)
                if mode=="accept":
                    self.assertTrue(self._political_has(other,"Oren","repudiate_offer"))
                    self._political_execute(other,"Oren","repudiate_offer",native=True)
                    self.assertEqual(other[0].ledger.to_dict()["world_facts"][key],"repudiated:"+h)
                    self.assertEqual(other[1].ledger.stock("body:tarin","coin"),2)
                    self.assertEqual(other[1].ledger.stock("body:oren","coin"),4)
                    self.assertFalse(other[2].routes[("watch_house","storehouse")].open)
                    self.assertIn("Oren repudiates",str(other[0].observation_queue.get_all().get("Tarin",[])))
                    self.assertFalse(self._political_has(other,"Oren","repudiate_offer"))
                else:
                    self.assertFalse(self._political_has(other,"Oren","repudiate_offer"))
            self.assertEqual(res.ledger.stock("body:tarin","coin"),5)
        finally:
            for fork in reversed(forks): close(fork)
            close(s)

    def test_native_bilateral_agreement_exact_terms_deadline_and_revoked_mandate(self):
        import json
        from integrations.adventure_checkpoint import restore
        from scripts.native_session_rehearsal import close,snapshot,factory
        s=self._local_political_fixture(treaty=True)
        forks=[]
        try:
            w=s[0].ledger
            terms,key,h=self._install_local_agreement(s,"treaty")
            asset="road_watch_house_storehouse"
            w.story.factions["watch"].assets.append(asset)
            w.set_world_fact("edward.offscreen.mandate.watch."+asset,"Mera")
            self._political_beat(w,"honor_agreement","Mera",
                [{"mandate_is":["watch",asset,"Mera"]},{"fact_is":[key,"signed:"+h]}],
                {"edward_road_order":["watch","watch_house","storehouse",False,True]},[])
            self.assertFalse(self._political_has(s,"Mera","honor_agreement"))
            self.assertFalse(self._political_has(s,"Mera","accept_offer"))
            self._political_execute(s,"Tarin","make_offer",native=True)
            self.assertEqual(w.to_dict()["world_facts"][key],"pending:"+h)
            self.assertIn("Tarin proposes",str(s[0].observation_queue.get_all().get("Mera",[])))
            saved=snapshot(s)
            for mode in ("changed","expired","revoked","decline","accept"):
                fork=restore(json.loads(json.dumps(saved)),factory=lambda:factory([]),scope="synthetic")
                forks.append(fork)
                fw=fork[0].ledger
                move=self._political_offer(fork,"Mera")
                self.assertTrue(self._political_has(fork,"Mera","accept_offer"),
                    self._agreement_diagnostic(fork,terms,"Mera","accept_offer"))
                if mode=="changed":
                    fw.story.storylets["accept_offer"].effects[1]["edward_answer"][1]["terms"]="Different terms."
                elif mode=="expired":
                    fw.advance_clock(terms["expires"]-fw.clock_minutes)
                elif mode=="revoked":
                    fw.set_world_fact("edward.offscreen.mandate.ferrymen.diplomacy","Revoked")
                if mode in ("changed","expired","revoked"):
                    self.assertFalse(self._political_has(fork,"Mera","accept_offer"))
                    self._political_execute(fork,"Mera","accept_offer",move)
                    self.assertEqual(fw.to_dict()["world_facts"][key],"pending:"+h)
                    self.assertEqual(fw.story.fired.get("accept_offer",0),0)
                    continue
                self._political_execute(fork,"Mera",mode+"_offer",native=True)
                self.assertEqual(fw.to_dict()["world_facts"][key],
                                 ("signed:" if mode=="accept" else "declined:")+h)
                self.assertEqual(fw.story.factions["ferrymen"].standing["watch"],-1)
                self.assertEqual(fw.story.factions["watch"].standing["ferrymen"],-1)
                self.assertFalse(self._political_has(fork,"Mera","accept_offer"))
                self.assertNotIn("diagnostic_treaty",str(fork[0].observation_queue.get_all().get(fw.player_name,[])))
                saved2=snapshot(fork)
                other=restore(json.loads(json.dumps(saved2)),factory=lambda:factory([]),scope="synthetic")
                forks.append(other)
                self.assertEqual(other[0].ledger.to_dict()["world_facts"][key],
                                 ("signed:" if mode=="accept" else "declined:")+h)
                if mode=="accept":
                    self.assertFalse(other[2].routes[("watch_house","storehouse")].open)
                    self.assertTrue(self._political_has(other,"Mera","honor_agreement"))
                    self._political_execute(other,"Mera","honor_agreement")
                    self.assertTrue(other[2].routes[("watch_house","storehouse")].open)
                    self._political_execute(other,"Mera","repudiate_offer",native=True)
                    self.assertEqual(other[0].ledger.to_dict()["world_facts"][key],"repudiated:"+h)
                    self.assertTrue(other[2].routes[("watch_house","storehouse")].open)
                    self.assertEqual(other[0].ledger.story.factions["ferrymen"].standing["watch"],-1)
                else:
                    self.assertFalse(self._political_has(other,"Mera","honor_agreement"))
            self.assertEqual(w.to_dict()["world_facts"][key],"pending:"+h)
        finally:
            for fork in reversed(forks): close(fork)
            close(s)


    def test_native_private_political_receipts_never_enter_player_review(self):
        import json
        from core.turns import digest
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_talemate_scene import _entry
        from integrations.adventure_turn_review import stage
        from integrations.adventure_narrative_context import export_context,checked_context
        from scripts.native_session_rehearsal import initial,turn,snapshot,close,factory
        actions=[FIRST]
        s=initial(actions)
        fork=None
        try:
            # Prepare actual local parties before the world clock starts
            # their routines; never teleport an NPC already in transit.
            s=self._local_political_fixture(session=s)
            public=turn(s,FIRST,actions)
            sim,resources,routes,_,_=s
            w=sim.ledger
            terms,key,h=self._install_local_agreement(s,"bribe")
            self._political_execute(s,"Tarin","make_offer",native=True)
            self._political_execute(s,"Oren","accept_offer",native=True)
            self.assertEqual(w.to_dict()["world_facts"][key],"signed:"+h)
            self.assertEqual(resources.ledger.stock("body:oren","coin"),4)
            private=[e for e in w.get_narrative_log()
                     if e["kind"]=="offscreen_resolution" and terms["id"] in e["text"]]
            self.assertEqual(len(private),2)
            self.assertTrue(all(e["id"]>public["packet"]["action"]["id"] for e in private))
            checkpoint=snapshot(s)
            candidate=stage(checkpoint,base=None,action=FIRST,scope="synthetic")
            p=candidate["packet"]
            offered={e["entry"]["id"] for e in p["entries"]}
            self.assertFalse(offered.intersection(e["id"] for e in private))
            selected={e["id"]:digest(e) for e in public["packet"]["consequences"]}
            kw=dict(base=None,world_hash=checkpoint["sha256"],
                    evidence="fixture:private agreement and public inspection",scope="synthetic")
            for event in private:
                with self.assertRaises(ValueError):
                    approve(candidate,reviewed_hashes=selected|{event["id"]:digest(_entry(event))},**kw)
            approved=approve(candidate,reviewed_hashes=selected,**kw)
            projected=checked_context(export_context(candidate,approved,base=None))
            for marker in (terms["id"],terms["terms"],"body:oren"):
                self.assertNotIn(marker,json.dumps(projected))
                self.assertNotIn(marker,w.build_scene_context())
                self.assertNotIn(marker,str(sim.observation_queue.get_all().get(w.player_name,[])))
            fork=restore(json.loads(json.dumps(checkpoint)),factory=lambda:factory([]),scope="synthetic")
            self.assertEqual(fork[0].ledger.to_dict()["world_facts"][key],"signed:"+h)
            self.assertEqual(fork[1].ledger.stock("body:oren","coin"),4)
            self.assertNotIn(terms["terms"],fork[0].ledger.build_scene_context())
        finally:
            if fork is not None: close(fork)
            close(s)


    def test_native_treaty_report_is_source_bound_delayed_and_historical(self):
        import json
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_political import review_treaty_report
        from integrations.adventure_transport import Channel,NoticeBinding
        from integrations.adventure_talemate_knowledge import export_received_report
        from scripts.native_session_rehearsal import close,snapshot,factory
        from examples.adventure.world_ledger import NpcTier
        s=self._local_political_fixture(treaty=True)
        fork=None
        try:
            sim,res,routes,old,macro=s
            w=sim.ledger
            # Third-party recipient travels on the original native route.
            # Do not place an omniscient observer at the negotiation.
            routes.set_open("watch_house","storehouse",True)
            if w.get_npc("Oren").tier!=NpcTier.COLD:
                sim.roster.hibernate_to_cold("Oren")
            self.assertTrue(routes.journeys._depart("Oren","storehouse"))
            w.advance_clock(240)
            self.assertEqual(w.get_npc("Oren").location_id,"storehouse")
            routes.set_open("watch_house","storehouse",False)
            sender="integration-test-diplomatic-author"
            recipient="integration-test-diplomatic-recipient"
            old.close()
            notices=NoticeBinding(w,[Channel(sender,recipient,30)],scope="synthetic",
                                  simulation=sim,recipient_entities={recipient:"Oren"})
            s=(sim,res,routes,notices,macro)
            terms,key,h=self._install_local_agreement(s,"treaty")
            self._political_execute(s,"Tarin","make_offer",native=True)
            offer=next(e for e in reversed(w.get_narrative_log())
                       if e["kind"]=="offscreen_resolution" and terms["id"] in e["text"])
            with self.assertRaises(ValueError):
                review_treaty_report(w,event_id=offer["id"],author="Tarin",scope="synthetic")
            self._political_execute(s,"Mera","accept_offer",native=True)
            answer=next(e for e in reversed(w.get_narrative_log())
                        if e["kind"]=="offscreen_resolution" and terms["id"] in e["text"])
            self.assertEqual(w.to_dict()["world_facts"][key],"signed:"+h)
            for actor in ("Tarin","Oren"):
                with self.assertRaises(ValueError):
                    review_treaty_report(w,event_id=answer["id"],author=actor,scope="synthetic")
            with self.assertRaises(ValueError):
                review_treaty_report(w,event_id=answer["id"]+100000,author="Mera",scope="synthetic")
            report=review_treaty_report(w,event_id=answer["id"],author="Mera",scope="synthetic")
            self.assertIn(terms["terms"],report["claim"])
            self.assertNotIn(terms["terms"],str(sim.observation_queue.get_all().get("Oren",[])))
            sent=w.clock_minutes
            mid=notices.send(sender=sender,recipient=recipient,**report)
            self.assertEqual(notices.received(recipient),"")
            # A new political decision does not rewrite the message in transit.
            self._political_execute(s,"Mera","repudiate_offer",native=True)
            self.assertEqual(w.to_dict()["world_facts"][key],"repudiated:"+h)
            self.assertEqual(review_treaty_report(w,event_id=answer["id"],author="Mera",scope="synthetic"),report)
            saved=snapshot(s)
            fork=restore(json.loads(json.dumps(saved)),factory=lambda:factory([]),scope="synthetic")
            fw,fn=fork[0].ledger,fork[3]
            self.assertLess(fw.clock_minutes,sent+30)
            fw.advance_clock(sent+29-fw.clock_minutes)
            self.assertEqual(fn.received(recipient),"")
            fw.advance_clock(1)
            received=export_received_report(fn,run_id="integration-test-diplomatic-run",
                                            recipient=recipient,message_id=mid,scope="synthetic")
            self.assertEqual(received["packet"]["actor"],"Oren")
            self.assertEqual(received["packet"]["report"]["claim"],report["claim"])
            self.assertEqual(received["packet"]["report"]["evidence"],report["evidence"])
            self.assertEqual(received["packet"]["report"]["sent_minute"],sent)
            self.assertIn(terms["terms"],str(fork[0].observation_queue.get_all().get("Oren",[])))
            self.assertNotIn(terms["terms"],str(fork[0].observation_queue.get_all().get(fw.player_name,[])))
            self.assertEqual(fw.to_dict()["world_facts"][key],"repudiated:"+h)
            self.assertEqual(notices.received(recipient),"")
        finally:
            if fork is not None: close(fork)
            close(s)


    def test_native_treaty_courier_choice_and_remote_reaction_are_independent(self):
        self.exercise_native_treaty_courier()

    def test_native_treaty_sender_can_conceal_terms_and_relay_claim(self):
        self.exercise_native_treaty_courier(mode="withhold_terms")

    def test_native_treaty_sender_can_lie_and_recipient_relay_without_global_truth_change(self):
        self.exercise_native_treaty_courier(mode="false_rejection")

    def exercise_native_treaty_courier(self,*,mode="accurate"):
        """Same real source used by the independent Talemate process."""
        import json
        import time
        from concordia.components.game_master.switch_act import DEFAULT_RESOLUTION_COMPONENT_KEY
        from concordia.typing.entity import free_action_spec
        from examples.adventure.runner import RichLocalMockModel
        from examples.adventure.world_ledger import NpcTier
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_couriers import CourierBinding
        from integrations.adventure_journeys import JourneyBinding,transit_id
        from integrations.adventure_transport import Channel,NoticeBinding
        from integrations.adventure_travel_policy import TravelPolicy
        from scripts.native_session_rehearsal import initial,close,snapshot,factory
        from integrations.adventure_talemate_knowledge import export_received_report
        class ChoiceModel(RichLocalMockModel):
            choice="DEFER NOW"
            def sample_text(self,prompt,**kwargs):
                if ("EXECUTE entrust_treaty_report" in prompt
                    or "EXECUTE acknowledge_treaty_report" in prompt
                    or "EXECUTE relay_treaty_report" in prompt):
                    return self.choice
                return super().sample_text(prompt,**kwargs)
        model=ChoiceModel()
        s=self._local_political_fixture(treaty=True,session=initial([],model=model,diplomacy_fixture=True))
        fork=None
        def choose(session,name):
            sim=session[0]
            w=sim.ledger
            for other in w.npcs_in_tier(NpcTier.WARM):
                if other.name!=name:
                    sim.roster.hibernate_to_cold(other.name)
            sim.roster.demote_to_warm(name)
            return w.director.choose_warm_move(w.get_npc(name))
        def offered(move,id):
            return id in [x[0] for x in getattr(move,"offered",())]
        def decide(session,name,decision,move=None):
            sim=session[0]
            move=choose(session,name) if move is None else move
            model.choice=decision
            actor=sim.roster.get_live_entity(name)
            action=actor.act(free_action_spec(call_to_action=move.call_to_action,tag="diagnostic"))
            self.assertIn(decision,action)
            resolver=sim.game_master.get_component(DEFAULT_RESOLUTION_COMPONENT_KEY)
            resolver._resolve_warm_turn(name,action,move,sim.ledger.get_npc(name).location_id,time.perf_counter())
        try:
            sim,res,routes,old,macro=s
            w=sim.ledger
            self.assertEqual(w.get_npc("Lio").location_id,"storehouse")
            self.assertEqual(w.get_npc("Oren").location_id,"watch_house")
            self.assertFalse(routes.journeys.pending())
            routes.journeys.close()
            policy=TravelPolicy(routes,res,[{"origin":"watch_house","destination":"storehouse",
                "mode":"foot","provisions":{"food":2}}],{"Oren":{"holder":"npc:oren","modes":["foot"]}},
                scope="synthetic")
            journeys=JourneyBinding(routes,scope="synthetic",policy=policy)
            sender="integration-test-treaty-courier-author"
            recipient="integration-test-treaty-courier-recipient"
            mid="integration-test-treaty-courier-mission"
            old.close()
            notices=NoticeBinding(w,[Channel(sender,recipient,0,mode="contact")],scope="synthetic",
                                  simulation=sim,recipient_entities={recipient:"Lio"})
            s=(sim,res,routes,notices,macro)
            couriers=CourierBinding(journeys,notices,{sender:"Mera"},scope="synthetic")
            res.ledger.deposit("npc:oren","food",1)
            terms,key,h=self._install_local_agreement(s,"treaty")
            dispatch={"answer":"accept_offer","id":mid,"sender":sender,"courier":"Oren",
                      "recipient":recipient,"destination":"storehouse","lifetime":480,"mode":mode}
            self._political_beat(w,"entrust_treaty_report","Mera",[{"npc_present":"Oren"}],
                {"edward_treaty_dispatch":dispatch},["edward-treaty-dispatch"])
            if mode!="accurate":
                self._political_beat(w,"entrust_truthful_alternative","Mera",[{"npc_present":"Oren"}],
                    {"edward_treaty_dispatch":dispatch|{"mode":"accurate"}},["edward-treaty-dispatch"])
            self._political_beat(w,"acknowledge_treaty_report","Lio",[],
                {"edward_treaty_reaction":mid},["edward-treaty-reaction"],location="storehouse")
            self._political_beat(w,"relay_treaty_report","Lio",[{"npc_present":"Oren"}],
                {"edward_report_relay":{"mission":mid,"target":"Oren"}},["edward-report-relay"],location="storehouse")
            self._political_beat(w,"unauthorized_relay","Oren",[{"npc_present":"Lio"}],
                {"edward_report_relay":{"mission":mid,"target":"Lio"}},["edward-report-relay"],location="storehouse")
            send_fact="edward.offscreen.event.entrust_treaty_report"
            response_fact="edward.offscreen.event.acknowledge_treaty_report"
            self.assertFalse(offered(choose(s,"Mera"),"entrust_treaty_report"))
            self.assertFalse(offered(choose(s,"Lio"),"acknowledge_treaty_report"))
            self._political_execute(s,"Tarin","make_offer",native=True)
            self._political_execute(s,"Mera","accept_offer",native=True)
            self.assertEqual(w.to_dict()["world_facts"][key],"signed:"+h)
            self.assertFalse(offered(choose(s,"Mera"),"entrust_treaty_report"))  # closed road
            routes.set_open("watch_house","storehouse",True)
            move=choose(s,"Mera")
            self.assertTrue(offered(move,"entrust_treaty_report"))
            if mode!="accurate":
                self.assertTrue(offered(move,"entrust_truthful_alternative"))
                self.assertIn("withhold its terms" if mode=="withhold_terms" else "Knowingly claim",move.call_to_action)
            decide(s,"Mera","DEFER NOW",move)
            self.assertIsNone(couriers.mission(mid))
            self.assertEqual(w.to_dict()["world_facts"][send_fact],"open")
            decide(s,"Mera","EXECUTE entrust_treaty_report")
            self.assertIsNone(couriers.mission(mid))  # insufficient supplies
            self.assertEqual(res.ledger.stock("npc:oren","food"),1)
            self.assertEqual(w.story.fired.get("entrust_treaty_report",0),0)
            res.ledger.deposit("npc:oren","food",4)
            decide(s,"Mera","EXECUTE entrust_treaty_report")
            mission=couriers.mission(mid)
            self.assertIsNotNone(mission)
            self.assertEqual(mission.status,"traveling")
            if mode=="accurate":
                self.assertIn(terms["terms"],mission.claim)
            else:
                self.assertNotIn(terms["terms"],mission.claim)
                self.assertIn("having rejected" if mode=="false_rejection" else "having accepted",mission.claim)
                self.assertEqual(w.story.fired.get("entrust_truthful_alternative",0),0)
            self.assertEqual(w.to_dict()["world_facts"][key],"signed:"+h)
            self.assertEqual(res.ledger.stock("npc:oren","food"),3)
            self.assertEqual(w.get_npc("Oren").location_id,transit_id("Oren"))
            self.assertEqual(w.story.fired["entrust_treaty_report"],1)
            self.assertFalse(offered(choose(s,"Mera"),"entrust_treaty_report"))
            self.assertFalse(offered(choose(s,"Lio"),"acknowledge_treaty_report"))
            self.assertEqual(notices.received(recipient),"")
            # Actual repudiation after dispatch cannot rewrite the sealed report.
            self._political_execute(s,"Mera","repudiate_offer",native=True)
            self.assertEqual(w.to_dict()["world_facts"][key],"repudiated:"+h)
            routes.set_open("watch_house","storehouse",False)
            saved=snapshot(s)
            fork=restore(json.loads(json.dumps(saved)),
                         factory=lambda:factory([],model=model,diplomacy_fixture=True),scope="synthetic")
            fresh,stock,rr,nn,mm=fork
            fw=fresh.ledger
            cc=rr.journeys.couriers
            fw.advance_clock(10)
            self.assertEqual(cc.mission(mid).status,"traveling")
            self.assertFalse(offered(choose(fork,"Lio"),"acknowledge_treaty_report"))
            self.assertEqual(nn.received(recipient),"")
            rr.set_open("watch_house","storehouse",True)
            remaining=rr.journeys.pending()["Oren"].due-fw.clock_minutes
            fw.advance_clock(remaining-1)
            self.assertEqual(nn.received(recipient),"")
            fw.advance_clock(1)
            delivered=cc.mission(mid)
            self.assertEqual(delivered.status,"delivered")
            run_id="integration-test-treaty-courier-run"+("" if mode=="accurate" else "-"+mode.replace("_","-"))
            envelope=export_received_report(nn,run_id=run_id,
                recipient=recipient,message_id=delivered.receipt,scope="synthetic")
            packet=envelope["packet"]
            self.assertEqual(packet["actor"],"Lio")
            self.assertEqual(packet["report"]["claim"],mission.claim)
            self.assertEqual(packet["report"]["contact"]["author"],"Mera")
            self.assertEqual(packet["report"]["contact"]["courier"],"Oren")
            self.assertIn(mission.claim,str(fresh.observation_queue.get_all().get("Lio",[])))
            if mode!="accurate":
                self.assertNotIn(terms["terms"],str(fresh.observation_queue.get_all().get("Lio",[])))
            self.assertNotIn(terms["terms"],str(fresh.observation_queue.get_all().get(fw.player_name,[])))
            self.assertEqual(fw.to_dict()["world_facts"][response_fact],"open")
            # A real delivered packet alone cannot forge the authored
            # political decision that triggered dispatch.
            fw.story.fired["entrust_treaty_report"]=0
            self.assertFalse(offered(choose(fork,"Lio"),"acknowledge_treaty_report"))
            fw.story.fired["entrust_treaty_report"]=1
            move=choose(fork,"Lio")
            self.assertTrue(offered(move,"acknowledge_treaty_report"))
            self.assertIn(mission.claim,move.call_to_action)
            if mode!="accurate":
                self.assertNotIn(terms["terms"],move.call_to_action)
                self.assertNotIn("Knowingly claim",move.call_to_action)
            self.assertIn("not verified current status",move.call_to_action)
            decide(fork,"Lio","DEFER NOW",move)
            self.assertEqual(fw.to_dict()["world_facts"][response_fact],"open")
            decide(fork,"Lio","EXECUTE acknowledge_treaty_report")
            self.assertEqual(fw.to_dict()["world_facts"][response_fact],"resolved")
            self.assertEqual(fw.story.fired["acknowledge_treaty_report"],1)
            # Native directed speech goes only to the actual local addressee.
            self.assertFalse(offered(choose(fork,"Oren"),"unauthorized_relay"))
            move=choose(fork,"Lio")
            self.assertTrue(offered(move,"relay_treaty_report"))
            self.assertNotIn(mission.claim,str(fresh.observation_queue.get_all().get("Oren",[])))
            decide(fork,"Lio","DEFER NOW",move)
            self.assertNotIn(mission.claim,str(fresh.observation_queue.get_all().get("Oren",[])))
            decide(fork,"Lio","EXECUTE relay_treaty_report")
            queue=fresh.observation_queue.get_all()
            self.assertIn(mission.claim,str(queue.get("Oren",[])))
            self.assertIn("second-hand report attributed to Mera",str(queue.get("Oren",[])))
            for name in ("Tarin",fw.player_name):
                self.assertNotIn(mission.claim,str(queue.get(name,[])))
            if mode!="accurate":
                self.assertNotIn(terms["terms"],str(queue.get("Oren",[])))
            self.assertEqual(fw.story.fired["relay_treaty_report"],1)
            self.assertFalse(offered(choose(fork,"Lio"),"relay_treaty_report"))
            # Transfer actual addressed speech to the native memory system,
            # then restore it after hibernation, without granting direct
            # original-source knowledge or modifying the world's truth.
            from examples.adventure import roster_manager
            from concordia.components.game_master import make_observation
            from concordia.typing import entity
            choose(fork,"Oren")
            carrier=fresh.roster.get_live_entity("Oren")
            comp=fresh.game_master.get_component(make_observation.DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY)
            spec=entity.ActionSpec(call_to_action=make_observation.DEFAULT_CALL_TO_MAKE_OBSERVATION.format(name="Oren"),
                output_type=entity.OutputType.MAKE_OBSERVATION,tag="diagnostic")
            observation=comp.pre_act(spec)
            self.assertIn(mission.claim,observation)
            carrier.observe(observation)
            self.assertIn(mission.claim,str(roster_manager.extract_entity_memories(carrier)))
            self.assertNotIn(mission.claim,str(roster_manager.extract_entity_memories(fresh.player_entity)))
            fresh.roster.hibernate_to_cold("Oren")
            follow=restore(json.loads(json.dumps(snapshot(fork))),
                           factory=lambda:factory([],model=model,diplomacy_fixture=True),scope="synthetic")
            try:
                choose(follow,"Oren")
                actor=follow[0].roster.get_live_entity("Oren")
                self.assertIn(mission.claim,str(roster_manager.extract_entity_memories(actor)))
                self.assertFalse(offered(choose(follow,"Oren"),"unauthorized_relay"))
                self.assertNotIn(mission.claim,str(roster_manager.extract_entity_memories(follow[0].player_entity)))
                self.assertEqual(follow[0].ledger.to_dict()["world_facts"][key],"repudiated:"+h)
            finally:
                close(follow)
            self.assertEqual(fw.to_dict()["world_facts"][key],"repudiated:"+h)
            self.assertEqual(stock.ledger.stock("npc:oren","food"),3)
            self.assertEqual(couriers.mission(mid).status,"traveling")
            self.assertEqual(notices.received(recipient),"")
            return envelope
        finally:
            if fork is not None: close(fork)
            close(s)


    def test_native_autonomous_local_and_offscreen_steps_need_no_human_input(self):
        import json
        from examples.adventure.runner import RichLocalMockModel
        from examples.adventure.story_state import Storylet
        from examples.adventure.world_ledger import NpcTier
        from integrations.adventure_turn_review import (advance_world_step,stage_autonomous,
            approve_autonomous,prepare_successor)
        from integrations.adventure_checkpoint import restore
        from scripts.native_session_rehearsal import initial,close,snapshot,factory
        class WorldModel(RichLocalMockModel):
            def sample_text(self,prompt,**kwargs):
                if "EXECUTE diagnostic_independent_work" in prompt:
                    return "EXECUTE diagnostic_independent_work"
                if "Take one meaningful next action or speak first" in prompt:
                    return "Tarin says, 'We need to repair the landing before evening.'"
                return super().sample_text(prompt,**kwargs)
        model=WorldModel()
        session=initial([],model=model)
        other=None
        try:
            sim,res,routes,notices,macro=session
            w=sim.ledger
            initial_steps=sim.player_steps_completed
            original_actions=[e for e in w.get_narrative_log() if e["kind"]=="player_action"]
            routes.set_open("watch_house","storehouse",False)
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            key="edward.offscreen.independent_work"
            w.set_world_fact(key,"open")
            beat=Storylet(id="diagnostic_independent_work",trigger="warm",once=True,
                beat="Count remaining private reserve supplies.",tags=["edward-offscreen"],
                preconditions=[{"npc_present":"Oren"},{"location_is":"watch_house"},{"fact_is":[key,"open"]}],
                effects=[{"set_fact":[key,"resolved"]}])
            w.story.storylets[beat.id]=beat
            base=snapshot(session)
            with self.assertRaisesRegex(ValueError,"still alive"):
                prepare_successor(base,successor="Tarin",scope="synthetic")
            with self.assertRaises(ValueError):
                advance_world_step(sim,actor=w.player_name,scope="synthetic")
            advance_world_step(sim,actor="Oren",scope="synthetic")
            self.assertEqual(w.to_dict()["world_facts"][key],"resolved")
            candidate=stage_autonomous(snapshot(session),base=base,scope="synthetic")
            self.assertFalse(candidate["packet"]["entries"])
            a=approve_autonomous(candidate,base=base,world_hash=candidate["packet"]["world"]["sha256"],
                reviewed_hashes={},boundary="continue_world",evidence="fixture:private independent work",
                scope="synthetic")
            self.assertEqual(a["packet"]["visible"],[])
            self.assertNotIn("diagnostic_independent_work",json.dumps(a))
            base2=candidate["packet"]["world"]
            advance_world_step(sim,actor="Tarin",scope="synthetic")
            self.assertEqual(sim.player_steps_completed,initial_steps)
            self.assertEqual([e for e in w.get_narrative_log() if e["kind"]=="player_action"],original_actions)
            candidate2=stage_autonomous(snapshot(session),base=base2,scope="synthetic")
            selected={e["entry"]["id"]:e["hash"] for e in candidate2["packet"]["entries"]}
            self.assertTrue(selected)
            with self.assertRaises(ValueError):
                approve_autonomous(candidate2,base=base2,world_hash=candidate2["packet"]["world"]["sha256"],
                    reviewed_hashes=selected,boundary="successor_choice",evidence="fixture:invalid",
                    scope="synthetic")
            a2=approve_autonomous(candidate2,base=base2,world_hash=candidate2["packet"]["world"]["sha256"],
                reviewed_hashes=selected,boundary="player_decision",evidence="fixture:local NPC initiative",
                scope="synthetic")
            self.assertIn("Tarin",str(a2["packet"]["visible"]))
            self.assertNotIn("diagnostic_independent_work",json.dumps(a2))
            base3=candidate2["packet"]["world"]
            other=restore(json.loads(json.dumps(base3)),factory=lambda:factory([],model=model),scope="synthetic")
            advance_world_step(other[0],minutes=5,scope="synthetic")
            candidate3=stage_autonomous(snapshot(other),base=base3,scope="synthetic")
            self.assertEqual(candidate3["packet"]["viewer"],w.player_name)
            self.assertEqual(other[0].player_steps_completed,initial_steps)
            # A new input invented on a world-only continuation fails review.
            other[0].ledger.record_player_action("Invented voluntary move.")
            with self.assertRaisesRegex(ValueError,"invent a human action"):
                stage_autonomous(snapshot(other),base=base3,scope="synthetic")
        finally:
            if other: close(other)
            close(session)

    def test_native_terminal_world_preserves_existing_successor_selection(self):
        import json
        from examples.adventure.world_ledger import NpcTier
        from integrations.adventure_turn_review import prepare_successor,advance_world_step,stage_autonomous,approve_autonomous
        from integrations.adventure_checkpoint import restore
        from scripts.native_session_rehearsal import initial,close,snapshot,factory
        from examples.adventure import roster_manager
        session=initial([])
        other=None
        try:
            sim,res,routes,notices,macro=session
            w=sim.ledger
            actor=w.player_name
            old=sim.roster.get_live_entity("Tarin")
            old.observe("SUCCESSOR_PRIVATE_MEMORY_883")
            sim.player_entity.observe("DECEASED_PRIVATE_MEMORY_992")
            p=routes.physical
            c=p.record_condition(id="integration-test-protagonist-illness",actor=actor,kind="illness",
                origin="fixture:reviewed-condition",description="Serious illness",blocks=["walk"],
                prevents_movement=True,evidence="fixture:diagnosed",min_recovery_minutes=60)
            p.record_condition_death(sim,id="integration-test-protagonist-death",condition=c.id,
                evidence="fixture:reviewed-terminal",scope="synthetic")
            base=snapshot(session)
            choice=prepare_successor(base,successor="Tarin",scope="synthetic")
            self.assertFalse(choice["packet"]["controller_migrated"])
            self.assertEqual(choice["packet"]["world"],base["sha256"])
            self.assertEqual(choice["packet"]["successor"],"Tarin")
            self.assertNotIn("DECEASED_PRIVATE_MEMORY_992",json.dumps(choice))
            with self.assertRaises(ValueError):
                prepare_successor(base,successor=actor,scope="synthetic")
            other=restore(json.loads(json.dumps(base)),factory=lambda:factory([]),scope="synthetic")
            fresh=other[0]
            self.assertIn("SUCCESSOR_PRIVATE_MEMORY_883",str(roster_manager.extract_entity_memories(fresh.roster.get_live_entity("Tarin"))))
            self.assertNotIn("DECEASED_PRIVATE_MEMORY_992",str(roster_manager.extract_entity_memories(fresh.roster.get_live_entity("Tarin"))))
            advance_world_step(fresh,minutes=5,scope="synthetic")
            world=snapshot(other)
            staged=stage_autonomous(world,base=base,scope="synthetic")
            approved=approve_autonomous(staged,base=base,world_hash=world["sha256"],reviewed_hashes={},
                boundary="successor_choice",evidence="fixture:terminal control boundary",scope="synthetic")
            self.assertEqual(approved["packet"]["visible"],[])
            self.assertNotEqual(prepare_successor(world,successor="Tarin",scope="synthetic")["packet"]["world"],choice["packet"]["world"])
            self.assertFalse(fresh.ledger.story.ended)
        finally:
            if other: close(other)
            close(session)


    def test_local_initiative_prioritizes_actual_witness_without_player_question(self):
        from examples.adventure.runner import RichLocalMockModel
        from integrations.adventure_turn_review import (advance_world_step,next_local_initiative,
            stage_autonomous,approve_autonomous)
        from integrations.adventure_emotions import queue_reviewed_turning_point,SALIENT_TAG
        from integrations.adventure_talemate_scene import _entry
        from core.turns import digest
        from scripts.native_session_rehearsal import initial,close,snapshot
        class WorldModel(RichLocalMockModel):
            def __init__(self):
                super().__init__()
                self.choices=[]
            def sample_text(self,prompt,**kwargs):
                if "Take one meaningful next action or speak first" in prompt:
                    self.choices.append(prompt)
                    return "Mera calls to the guards to secure the landing."
                return super().sample_text(prompt,**kwargs)
        model=WorldModel()
        s=initial([],model=model)
        try:
            sim,res,routes,notices,macro=s
            w=sim.ledger
            event=w.append_narrative_entry(kind="scene_resolution",actor=w.player_name,
                text="A reviewed impossible light crosses the ridge.",location_id=w.player_location_id)
            kw=dict(event_id=event["id"],source_hash=digest(_entry(event)),kind="extraordinary",
                scope="synthetic",evidence="fixture:reviewed direct perception")
            with self.assertRaises(ValueError):
                queue_reviewed_turning_point(sim,viewer="Oren",**kw)
            queue_reviewed_turning_point(sim,viewer="Mera",**kw)
            self.assertEqual(next_local_initiative(sim,scope="synthetic"),"Mera")
            base=snapshot(s)
            steps=sim.player_steps_completed
            result=advance_world_step(sim,local_initiative=True,scope="synthetic")
            self.assertEqual(result["actor"],"Mera")
            self.assertEqual(sim.player_steps_completed,steps)
            self.assertTrue(model.choices)
            self.assertIn("Do not wait for a question",model.choices[0])
            self.assertIn("not a character dossier",model.choices[0])
            self.assertIn("A reviewed impossible light crosses the ridge.",model.choices[0])
            self.assertNotIn("fixture:reviewed direct perception",model.choices[0])
            self.assertFalse(any(x.startswith(SALIENT_TAG) for x in sim.observation_queue.get_all().get("Mera",[])))
            candidate=stage_autonomous(snapshot(s),base=base,scope="synthetic")
            selected={e["entry"]["id"]:e["hash"] for e in candidate["packet"]["entries"]}
            self.assertTrue(selected)
            approved=approve_autonomous(candidate,base=base,world_hash=candidate["packet"]["world"]["sha256"],
                reviewed_hashes=selected,boundary="player_decision",evidence="fixture:local initiative",
                scope="synthetic")
            self.assertIn("Mera",str(approved["packet"]["visible"]))
            self.assertNotIn("salience_review",str(approved))
        finally:
            close(s)


    def test_selected_capability_routes_existing_native_step_on_disposable_fork(self):
        from examples.adventure.runner import RichLocalMockModel
        from scripts.native_session_rehearsal import initial,close,snapshot,factory
        from integrations.engine_capabilities import request,resolve,stage_selected_world_step
        from integrations.adventure_turn_review import approve_autonomous
        class WorldModel(RichLocalMockModel):
            def sample_text(self,prompt,**kwargs):
                if "Take one meaningful next action or speak first" in prompt:
                    return "I call the workers to inspect the crossing."
                return super().sample_text(prompt,**kwargs)
        model=WorldModel()
        session=initial([],model=model)
        try:
            base=snapshot(session)
            b=request("npc_initiative",scope="synthetic")
            sel=resolve(b,{"request_hash":b["hash"],"choice":"local-initiative",
                "reason":"Use the existing native local initiative adapter."})
            args=dict(base=base,world_hash=base["sha256"],boundary="continue_world",
                scope="synthetic",factory=lambda:factory([],model=model))
            with self.assertRaises(ValueError):
                stage_selected_world_step(b,sel,**(args|{"boundary":"player_decision"}))
            with self.assertRaises(ValueError):
                stage_selected_world_step(b,sel,**(args|{"world_hash":"wrong"}))
            staged=stage_selected_world_step(b,sel,**args)["packet"]
            self.assertEqual(staged["status"],"candidate_needs_director_review")
            self.assertFalse(staged["publication_allowed"])
            self.assertFalse(staged["live_enabled"])
            self.assertEqual(staged["step"]["human_steps"],0)
            # The pinned generic Simulation.make_checkpoint_data increments
            # its serialization counter on capture, even without a world step.
            # Compare every other field, not two distinct capture receipts.
            import json
            from integrations.adventure_checkpoint import validate
            original=validate(base)
            current=validate(snapshot(session))
            before=copy.deepcopy(original)
            after=copy.deepcopy(current)
            old_macro=json.loads(before["macro"].pop("native_checkpoint_json"))
            new_macro=json.loads(after["macro"].pop("native_checkpoint_json"))
            self.assertEqual(new_macro.pop("checkpoint_counter"),old_macro.pop("checkpoint_counter")+1)
            self.assertEqual(new_macro,old_macro)
            self.assertEqual(after["native_adventure"].pop("checkpoint_counter"),
                             before["native_adventure"].pop("checkpoint_counter")+1)
            self.assertEqual(after,before)
            candidate=staged["candidate"]
            p=candidate["packet"]
            self.assertGreater(p["minute"],base["packet"]["minute"])
            self.assertEqual(p["base"],base["sha256"])
            approved=approve_autonomous(candidate,base=base,world_hash=p["world"]["sha256"],
                reviewed_hashes={e["entry"]["id"]:e["hash"] for e in p["entries"]},
                boundary="player_decision",evidence="fixture:review selected capability",scope="synthetic")
            self.assertEqual(approved["packet"]["boundary"],"player_decision")
        finally:
            close(session)


    def test_selected_macro_capability_delivers_private_crisis_without_player_input(self):
        from scripts.native_session_rehearsal import initial,close,snapshot,factory
        from integrations.engine_capabilities import request,resolve,stage_selected_macro_report
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_talemate_knowledge import export_received_report
        from integrations.adventure_turn_review import approve_autonomous
        session=initial([])
        other=None
        try:
            sim,_,_,notices,macro=session
            planet=macro._context.planet
            polity=sorted(planet.civ.polities)[0]
            planet.civ.polities[polity].food_ratio=0.6
            base=snapshot(session)
            retained=copy.deepcopy(base)
            brief=request("politics",scope="synthetic")
            sel=resolve(brief,{"request_hash":brief["hash"],"choice":"polity-crises",
                "reason":"Detect an actual native polity crisis and route a private report."})
            sender="integration-test-session-s"
            recipient="integration-test-session-r"
            args=dict(base=base,world_hash=base["sha256"],boundary="continue_world",scope="synthetic",
                sender=sender,recipient=recipient,minutes=30,polity=polity,authorized_sender=sender)
            with self.assertRaises(ValueError):
                stage_selected_macro_report(brief,sel,**(args|{"authorized_sender":"integration-test-not-authorized"}))
            result=stage_selected_macro_report(brief,sel,**args)["packet"]
            self.assertEqual(result["status"],"candidate_needs_director_review")
            self.assertEqual(result["step"]["human_steps"],0)
            self.assertEqual(base,retained)
            self.assertEqual(sim.ledger.clock_minutes,base["packet"]["minute"])
            self.assertEqual(notices.received(recipient),"")
            candidate=result["candidate"]
            p=candidate["packet"]
            self.assertEqual(p["entries"],[])
            review=approve_autonomous(candidate,base=base,world_hash=p["world"]["sha256"],
                reviewed_hashes={},boundary="continue_world",evidence="fixture:private crisis dispatch",scope="synthetic")
            self.assertEqual(review["packet"]["visible"],[])
            other=restore(p["world"],factory=lambda:factory([]),scope="synthetic")
            packet=export_received_report(other[3],run_id="integration-test-crisis",recipient=recipient,
                message_id=result["dispatch_id"],scope="synthetic")["packet"]
            self.assertEqual(packet["actor"],"Tarin")
            self.assertIn("historical_polity_crisis_report",packet["report"]["claim"])
            self.assertIn("famine",packet["report"]["claim"])
            self.assertIn("historical_polity_crisis_report",str(other[0].observation_queue.get_all().get("Tarin",[])))
            self.assertNotIn("historical_polity_crisis_report",str(other[0].observation_queue.get_all().get("Mera",[])))
        finally:
            if other: close(other)
            close(session)
