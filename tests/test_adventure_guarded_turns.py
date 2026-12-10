"""The patched native resolver, not merely direct ledger calls."""
import importlib.util
import json
import os
from pathlib import Path
import time
import unittest

from integrations.adventure_routes import Route, RouteBinding, RouteViolation

native=importlib.util.find_spec("concordia") is not None
patched=os.getenv("EDWARD_REQUIRE_GUARDED_TURNS")=="1"
if patched and not native:
    raise RuntimeError("Patched native Concordia required")


@unittest.skipUnless(patched,"Dedicated patched native CI")
class GuardedTurns(unittest.TestCase):
    def factory(self,delta,action,*,bind=True):
        from examples.adventure import adventure_prefab,runner,story_state
        from concordia.components.agent.human_act_component import HumanActComponent
        class Model(runner.RichLocalMockModel):
            def __init__(self):
                super().__init__()
                self.resolutions=[]
            def sample_text(self,prompt,**kwargs):
                if "Putative Action by" in prompt:
                    self.resolutions.append(prompt)
                    return json.dumps({"narrative_event":"PROPOSED_EFFECT_710",
                                       "delta":delta})
                return super().sample_text(prompt,**kwargs)
        model=Model()
        root=Path(__file__).resolve().parents[1]
        bible=story_state.WorldBible.from_json_path(
            str(root/"fixtures"/"adventure"/"frontier_station.json"))
        actions=[action]
        def read(_):
            if not actions: raise AssertionError("Unexpected extra input")
            return actions.pop(0)
        sim=adventure_prefab.AdventureSimulation(
            model=model,player_act_component=HumanActComponent(input_reader=read),
            enable_async_npc_plan=False,bible=bible)
        # Existing graph, not model-invented route. The destination contains
        # a secret diagnostic marker that may only be observed after arrival.
        sim.ledger.expand_location("watch_house",description="DESTINATION_ONLY_714",exits={"south":"River Station"})
        bound=RouteBinding(sim.ledger,[Route("river_station","watch_house",15),
                Route("river_station","storehouse",30),Route("watch_house","river_station",15)],scope="synthetic") if bind else None
        return sim,model,bound,actions

    def test_native_player_route_is_one_shot_and_elapsed(self):
        action="Walk north."
        sim,model,bound,actions=self.factory(
            {"move_to":"north","advance_minutes":15},action)
        try:
            t=sim.ledger.clock_minutes
            bound.authorize_player_move(action,"north")
            with self.assertRaises(RouteViolation):
                bound.snapshot_routes()
            sim.play(max_steps=1,verbose=False)
            self.assertEqual(actions,[])
            self.assertEqual(sim.player_steps_completed,1)
            self.assertEqual(sim.ledger.player_location_id,"watch_house")
            self.assertGreaterEqual(sim.ledger.clock_minutes-t,15)
            self.assertIsNone(bound.last_rejection)
            self.assertEqual(len(model.resolutions),1)
            self.assertNotIn("DESTINATION_ONLY_714",model.resolutions[0])
            self.assertIn("minimum 15 elapsed minutes",model.resolutions[0])
            log=sim.ledger.get_narrative_log()
            entry=next(e for e in log if e["kind"]=="player_action")
            self.assertEqual(entry["text"],action)
            self.assertEqual(entry["location_id"],"river_station")
            self.assertTrue(any(e["kind"]=="arrival" and e["location_id"]=="watch_house" for e in log))
            self.assertIsNone(bound.take_player_move(action))
            self.assertTrue(bound.snapshot_routes())
        finally:
            bound.close()
            sim.stop()

    def test_reject_entire_native_proposal_before_world_delta(self):
        for action,delta,permit,closed in (
            ("Look at the gate.",{"move_to":"north","advance_minutes":15},False,False),
            ("Walk north.",{"move_to":"west","advance_minutes":30},True,False),
            ("Walk north.",{"move_to":"north","advance_minutes":2},True,False),
            ("Walk north.",{"move_to":"north","advance_minutes":15},True,True),
            ("Look.",{"new_exits":{"magic":"Remote capital"},"advance_minutes":3},False,False),
        ):
            with self.subTest(action=action,delta=delta,closed=closed):
                delta=dict(delta,add_inventory=["UNREVIEWED_ITEM_713"])
                sim,model,bound,_=self.factory(delta,action)
                try:
                    world=sim.ledger
                    if permit: bound.authorize_player_move(action,"north")
                    if closed: bound.set_open("river_station","watch_house",False)
                    t=world.clock_minutes
                    inventory=list(world.to_dict()["player_inventory"])
                    # Directly invoke the actual resolver's foreground path
                    # to exclude unrelated background clock advancements.
                    result=sim.scene_resolver._resolve_foreground_turn(
                        world.player_name,action,time.perf_counter())
                    self.assertIn("review required",result)
                    self.assertIsNotNone(bound.last_rejection)
                    self.assertEqual(world.clock_minutes,t)
                    self.assertEqual(world.player_location_id,"river_station")
                    self.assertEqual(world.to_dict()["player_inventory"],inventory)
                    self.assertNotIn("PROPOSED_EFFECT_710",str(world.get_narrative_log()))
                    self.assertNotIn("remote_capital",world.all_locations())
                    self.assertIsNone(bound.take_player_move(action))
                    with self.assertRaisesRegex(RouteViolation,"Unresolved rejected proposal"):
                        bound.snapshot_routes()
                finally:
                    bound.close()
                    sim.stop()

    def test_invalid_full_play_does_not_commit_model_movement(self):
        sim,model,bound,actions=self.factory(
            {"move_to":"north","advance_minutes":15},"Look.")
        try:
            sim.play(max_steps=1,verbose=False)
            self.assertEqual(actions,[])
            self.assertEqual(sim.player_steps_completed,1)
            self.assertEqual(sim.ledger.player_location_id,"river_station")
            self.assertIsNotNone(bound.last_rejection)
            self.assertNotIn("PROPOSED_EFFECT_710",str(sim.ledger.get_narrative_log()))
        finally:
            bound.close()
            sim.stop()

    def test_cold_routines_do_not_teleport_and_remote_inventory_guard(self):
        from examples.adventure import world_ledger
        sim,model,bound,_=self.factory({},"Look.")
        try:
            world=sim.ledger
            sim.roster.hibernate_to_cold("Oren")
            # Move the trusted test setup only after removing the binding,
            # then reinstall the same native guard at the new boundary.
            bound.close()
            world.move_entity("Oren","watch_house")
            bound=RouteBinding(world,[Route("river_station","watch_house",15)],scope="synthetic")
            hour=world.clock_minutes//60%24
            self.assertEqual(world.get_npc("Oren").routine_location_for_hour(hour),"Storehouse")
            self.assertEqual(sim.director.step_cold_routines(),[])
            self.assertEqual(world.get_npc("Oren").location_id,"watch_house")
            self.assertIn("Remote NPC",bound.review_foreground(
                {"remove_inventory":["a writ"],"advance_minutes":1},"Oren",None))
        finally:
            bound.close()
            sim.stop()

    def test_native_guarded_save_restore_with_pending_resources_and_notice(self):
        from concordia.contrib.components.game_master.stock_flow_ledger import Link
        from integrations.adventure_resources import ResourceBinding
        from integrations.adventure_transport import NoticeBinding,Channel
        from integrations.adventure_macro import MacroBinding
        from integrations.adventure_checkpoint import capture,restore
        action="Walk north."
        sim,model,bound,actions=self.factory({"move_to":"north","advance_minutes":15},action)
        stock=inbox=macro=None
        restored=None
        try:
            world=sim.ledger
            stock=ResourceBinding(world,scope="synthetic",minutes_per_tick=60)
            stock.ledger.deposit("fixture:mill","grain",5)
            stock.ledger.add_link(Link("road","fixture:mill","fixture:town","grain",capacity=2,latency=2))
            stock.apply_resolved({"kind":"ship","link":"road","amount":2,"evidence":"fixture:dispatch"})
            sender="integration-test-scribe"
            recipient="integration-test-recipient"
            inbox=NoticeBinding(world,[Channel(sender,recipient,120)],scope="synthetic",
                simulation=sim,recipient_entities={recipient:"Tarin"})
            inbox.send(sender=sender,recipient=recipient,claim="PRIVATE_TRAVEL_REPORT_817",evidence="fixture:event")
            macro=MacroBinding(world,minutes_per_cycle=60,scope="synthetic")
            bound.authorize_player_move(action,"north")
            sim.play(max_steps=1,verbose=False)
            macro.sync()
            self.assertEqual(world.player_location_id,"watch_house")
            self.assertEqual(stock.ledger.in_transit("grain"),2)
            self.assertEqual(inbox.received(recipient),"")
            bound.set_open("watch_house","river_station",False)
            saved= capture(sim,resources=stock,routes=bound,notices=inbox,macro=macro,scope="synthetic")
            restored=restore(json.loads(json.dumps(saved,allow_nan=False)),
                factory=lambda:self.factory({"move_to":"south","advance_minutes":15},"Walk south.",bind=False)[0],
                scope="synthetic")
            fresh,rs,rb,rn,rm=restored
            self.assertEqual(fresh.ledger.player_location_id,"watch_house")
            self.assertEqual(fresh.ledger.clock_minutes,world.clock_minutes)
            self.assertFalse(rb.routes[("watch_house","river_station")].open)
            self.assertEqual(rs.ledger.in_transit("grain"),2)
            self.assertEqual(rn.received(recipient),"")
            fresh.ledger.advance_clock(120)
            rm.sync()
            self.assertEqual(rs.ledger.stock("fixture:town","grain"),2)
            self.assertIn("PRIVATE_TRAVEL_REPORT_817",rn.received(recipient))
            self.assertEqual(stock.ledger.in_transit("grain"),2)
            self.assertEqual(inbox.received(recipient),"")
            with self.assertRaises(RouteViolation):
                rb.authorize_player_move("Walk south.","south")
            before=fresh.ledger.clock_minutes
            result=fresh.scene_resolver._resolve_foreground_turn(
                fresh.ledger.player_name,"Walk south.",time.perf_counter())
            self.assertIn("review required",result)
            self.assertEqual(fresh.ledger.clock_minutes,before)
            self.assertEqual(fresh.ledger.player_location_id,"watch_house")
            with self.assertRaisesRegex(RouteViolation,"Unresolved rejected proposal"):
                capture(fresh,resources=rs,routes=rb,notices=rn,macro=rm,scope="synthetic")
        finally:
            if restored:
                fresh,rs,rb,rn,rm=restored
                for binding in (rm,rn,rb,rs): binding.close()
                fresh.stop()
            for binding in (macro,inbox,stock,bound):
                if binding: binding.close()
            sim.stop()
