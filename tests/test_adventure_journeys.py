"""Original routine + native scheduler + native ledger + joint restore."""
import importlib.util
import json
import os
from pathlib import Path
import unittest

from integrations.adventure_routes import Route,RouteBinding,RouteViolation
from integrations.adventure_journeys import JourneyBinding,transit_id

native=importlib.util.find_spec("concordia") is not None
patched=os.getenv("EDWARD_REQUIRE_SCHEDULED_JOURNEYS")=="1"
if patched and not native:
    raise RuntimeError("Scheduled journey native profile required")

@unittest.skipUnless(patched,"Dedicated patched native CI")
class JourneyTests(unittest.TestCase):
    def factory(self):
        from examples.adventure import adventure_prefab,runner,story_state
        from concordia.components.agent.human_act_component import HumanActComponent
        root=Path(__file__).resolve().parents[1]
        bible=story_state.WorldBible.from_json_path(str(root/"fixtures"/"adventure"/"frontier_station.json"))
        for seed in bible.seed_npcs:
            if seed.name=="Oren":
                seed.location_name="Watch House"
        sim=adventure_prefab.AdventureSimulation(
            model=runner.RichLocalMockModel(),player_name="Diagnostic traveler",
            player_act_component=HumanActComponent(input_reader=lambda _:"Look."),
            enable_async_npc_plan=False,bible=bible)
        sim.ledger.expand_location("watch_house",description="Watch house",
                                   exits={"west":"Storehouse","south":"River Station"})
        sim.roster.hibernate_to_cold("Oren")
        return sim

    def bind(self,sim):
        routes=RouteBinding(sim.ledger,[Route("watch_house","storehouse",30),
            Route("river_station","watch_house",15)],scope="synthetic")
        return routes,JourneyBinding(routes,scope="synthetic")

    def test_native_routine_departure_block_resume_and_arrival(self):
        sim=self.factory()
        routes,j=self.bind(sim)
        try:
            world=sim.ledger
            initial=world.clock_minutes
            initial_exits=dict(world.get_location("watch_house").exits)
            self.assertEqual(world.get_npc("Oren").location_id,"watch_house")
            self.assertEqual(world.get_npc("Oren").routine_location_for_hour(initial//60%24),"Storehouse")
            world.advance_clock(1)
            trip=j.pending()["Oren"]
            self.assertEqual(trip.started,initial+1)
            self.assertEqual(trip.due,initial+31)
            self.assertEqual(world.get_npc("Oren").location_id,transit_id("Oren"))
            self.assertNotIn("Oren",[n.name for n in world.npcs_at_location("watch_house")])
            self.assertNotIn("Oren",[n.name for n in world.npcs_at_location("storehouse")])
            sim.roster.rebalance_tiers()
            self.assertIsNone(sim.roster.get_live_entity("Oren"))
            self.assertEqual(sim.topic_obs.access("Oren"),())
            with self.assertRaises(RouteViolation):
                world.apply_delta({"advance_minutes":1},acting_entity="Oren",narrative_event="Illegal.")
            world.advance_clock(10)
            routes.set_open("watch_house","storehouse",False)
            self.assertEqual(j.pending()["Oren"].status,"blocked")
            world.advance_clock(60)
            self.assertEqual(world.get_npc("Oren").location_id,transit_id("Oren"))
            self.assertIsNone(j.pending()["Oren"].due)
            routes.set_open("watch_house","storehouse",True)
            now=world.clock_minutes
            self.assertEqual(j.pending()["Oren"].due,now+30)
            world.advance_clock(29)
            self.assertIn("Oren",j.pending())
            world.advance_clock(1)
            self.assertEqual(world.clock_minutes,now+30)
            self.assertEqual(world.get_npc("Oren").location_id,"storehouse")
            self.assertEqual(j.pending(),{})
            self.assertIn("Oren arrived.",world.get_location("storehouse").recent_events)
            self.assertNotIn("Oren arrived.",str(sim.observation_queue.get_all().get(world.player_name,[])))
            self.assertEqual(world.get_location("watch_house").exits,initial_exits)
            self.assertFalse(world.get_location(transit_id("Oren")).exits)
        finally:
            routes.close()
            sim.stop()

    def test_native_checkpoint_pending_travel_independent_restore(self):
        from integrations.adventure_resources import ResourceBinding
        from integrations.adventure_transport import NoticeBinding,Channel
        from integrations.adventure_macro import MacroBinding
        from integrations.adventure_checkpoint import capture,restore
        sim=self.factory()
        routes,j=self.bind(sim)
        stock=inbox=macro=None
        restored=None
        try:
            world=sim.ledger
            stock=ResourceBinding(world,scope="synthetic")
            inbox=NoticeBinding(world,[Channel("integration-test-s","integration-test-r",60)],scope="synthetic")
            macro=MacroBinding(world,scope="synthetic",minutes_per_cycle=60)
            world.advance_clock(1)
            world.advance_clock(12)
            macro.sync()
            saved=capture(sim,resources=stock,routes=routes,notices=inbox,macro=macro,scope="synthetic")
            restored=restore(json.loads(json.dumps(saved)),factory=self.factory,scope="synthetic")
            fresh,rs,rr,rn,rm=restored
            self.assertEqual(rr.journeys.pending(),j.pending())
            self.assertEqual(fresh.ledger.get_npc("Oren").location_id,transit_id("Oren"))
            fresh.ledger.advance_clock(17)
            self.assertIn("Oren",rr.journeys.pending())
            fresh.ledger.advance_clock(1)
            rm.sync()
            self.assertEqual(fresh.ledger.get_npc("Oren").location_id,"storehouse")
            self.assertEqual(rr.journeys.pending(),{})
            self.assertEqual(world.get_npc("Oren").location_id,transit_id("Oren"))
            self.assertIn("Oren",j.pending())
            self.assertEqual(fresh.ledger.get_location("storehouse").recent_events.count("Oren arrived."),1)
            fresh.ledger.advance_clock(30)
            self.assertEqual(fresh.ledger.get_location("storehouse").recent_events.count("Oren arrived."),1)
        finally:
            if restored:
                fresh,rs,rr,rn,rm=restored
                for binding in (rm,rn,rr,rs): binding.close()
                fresh.stop()
            for binding in (macro,inbox,stock,routes):
                if binding: binding.close()
            sim.stop()

    def test_no_route_no_departure_and_no_unapproved_map(self):
        sim=self.factory()
        routes=RouteBinding(sim.ledger,[Route("river_station","watch_house",15)],scope="synthetic")
        j=JourneyBinding(routes,scope="synthetic")
        try:
            before=set(sim.ledger.all_locations())
            sim.ledger.advance_clock(15)
            self.assertEqual(j.pending(),{})
            self.assertEqual(sim.ledger.get_npc("Oren").location_id,"watch_house")
            self.assertEqual(set(sim.ledger.all_locations()),before)
        finally:
            routes.close()
            sim.stop()
