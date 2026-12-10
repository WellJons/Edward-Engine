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
                return s[0].ledger.director.choose_warm_move(s[0].ledger.get_npc(name))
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
                w=s[0].ledger
                return w.director.choose_warm_move(w.get_npc("Tarin"))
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
