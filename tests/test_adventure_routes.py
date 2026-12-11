"""Native Adventure graph, clock and resource-binding route tests."""
import importlib.util
import json
import os
from pathlib import Path
import unittest

from integrations.adventure_routes import Route, RouteBinding, RouteViolation

native = importlib.util.find_spec("concordia") is not None
if os.getenv("EDWARD_REQUIRE_NATIVE_CONCORDIA") == "1" and not native:
    raise RuntimeError("Native Concordia required")


class ContractTests(unittest.TestCase):
    def test_canon_disabled(self):
        with self.assertRaises(RouteViolation):
            RouteBinding(None,[],scope="canonical")


@unittest.skipUnless(native,"Native Concordia dependency in dedicated CI")
class NativeRouteTests(unittest.TestCase):
    def world(self):
        from examples.adventure.world_ledger import WorldLedger
        world = WorldLedger(premise="Diagnostic only",player_name="Traveler",
            starting_location_name="Station",starting_exits={"north":"Hill","east":"Port"})
        world.expand_location("Hill",description="Hill",exits={"south":"Station"})
        world.expand_location("Port",description="Port")
        world.ensure_stub_location("Far capital")
        return world

    def binding(self, world):
        return RouteBinding(world,[Route("station","hill",20),
                                   Route("hill","station",20),
                                   Route("station","port",240)],scope="synthetic")

    def test_invalid_moves_are_rejected_before_native_mutation(self):
        world = self.world()
        bound = self.binding(world)
        try:
            before = world.to_dict()
            for delta in (
                {"move_to":"Far capital","advance_minutes":300},
                {"move_to":"Unknown city","advance_minutes":300},
                {"move_to":"Port","advance_minutes":2},
                {"move_to":"north","advance_minutes":-1},
                {"move_to":"north","advance_minutes":True},
                {"new_exits":{"magic road":"Far capital"},"advance_minutes":10},
                {"world_facts":{"edward.military.commander.test":"Traveler"},"advance_minutes":1},
                {"world_facts":{"edward.psychology.fake":"invented"},"advance_minutes":1},
                {"world_facts":{"edward.successor.control_history":"forged"},"advance_minutes":1},
                {"world_facts":{"edward.civilian.review.fake":"forged"},"advance_minutes":1},
                {"world_facts":{"edward.macro.treaty.record_hash":"forged"},"advance_minutes":1},
                {"world_facts":{"edward.regional.crisis.fake":"forged"},"advance_minutes":1},
                {"world_facts":{"edward.npc.debut.fake":"forged"},"advance_minutes":1},
                {"world_facts":{"edward.native.frontier.fake":"forged"},"advance_minutes":1},
            ):
                with self.assertRaises(RouteViolation):
                    world.apply_delta(delta,acting_entity="Traveler",narrative_event="Unconfirmed")
                self.assertEqual(world.to_dict(),before)
            with self.assertRaises(RouteViolation):
                world.move_entity("Traveler","port")
            self.assertEqual(world.to_dict(),before)
            bound.set_open("station","port",False)
            with self.assertRaises(RouteViolation):
                world.apply_delta({"move_to":"east","advance_minutes":240},
                                  acting_entity="Traveler",narrative_event="Blocked")
            self.assertEqual(world.to_dict(),before)
        finally:
            bound.close()

    def test_native_clock_route_and_stock_flow_share_elapsed_time(self):
        from integrations.adventure_resources import ResourceBinding
        from concordia.contrib.components.game_master.stock_flow_ledger import Link
        world = self.world()
        routes = self.binding(world)
        stock = ResourceBinding(world,scope="synthetic",minutes_per_tick=60)
        try:
            stock.ledger.deposit("station","grain",5)
            stock.ledger.add_link(Link("delivery","station","port","grain",capacity=3,latency=4))
            stock.apply_resolved({"kind":"ship","link":"delivery","amount":3,"evidence":"fixture:dispatch"})
            start = world.clock_minutes
            with self.assertRaises(RouteViolation):
                world.apply_delta({"move_to":"east","advance_minutes":239},
                    acting_entity="Traveler",narrative_event="Unconfirmed arrival")
            self.assertEqual(stock.ledger.tick,0)
            self.assertEqual(stock.ledger.in_transit("grain"),3)
            result=world.apply_delta({"move_to":"east","advance_minutes":240},
                    acting_entity="Traveler",narrative_event="The traveler reaches the port.")
            self.assertEqual(result["moved_to"],"port")
            self.assertEqual(world.player_location_id,"port")
            self.assertEqual(world.clock_minutes-start,240)
            self.assertEqual(stock.ledger.tick,4)
            self.assertEqual(stock.ledger.stock("port","grain"),3)
            self.assertTrue(stock.ledger.is_conserved())
            checkpoint=json.loads(json.dumps(stock.snapshot(),allow_nan=False))
            restored=ResourceBinding.restore(self.world(),checkpoint,scope="synthetic")
            restored_routes=RouteBinding(restored.world,
                [Route(**r) for r in routes.snapshot_routes()],scope="synthetic")
            try:
                self.assertEqual(restored.world.player_location_id,"port")
                self.assertEqual(restored.ledger.stock("port","grain"),3)
                with self.assertRaises(RouteViolation):
                    restored.world.move_entity("Traveler","station")
            finally:
                restored_routes.close()
                restored.close()
        finally:
            routes.close()
            stock.close()

    def test_real_adventure_npc_route_uses_same_guard(self):
        from examples.adventure import adventure_prefab, runner, story_state
        from concordia.components.agent.human_act_component import HumanActComponent
        root=Path(__file__).resolve().parents[1]
        bible=story_state.WorldBible.from_json_path(str(root/"fixtures"/"adventure"/"frontier_station.json"))
        sim=adventure_prefab.AdventureSimulation(model=runner.RichLocalMockModel(),
            player_act_component=HumanActComponent(input_reader=lambda _: "Look."),
            enable_async_npc_plan=False,bible=bible)
        world=sim.ledger
        bound=RouteBinding(world,[Route("river_station","watch_house",15)],scope="synthetic")
        try:
            self.assertEqual(world.get_npc("Tarin").location_id,"river_station")
            before=world.to_dict()
            with self.assertRaises(RouteViolation):
                world.move_entity("Tarin","watch_house")
            self.assertEqual(world.to_dict(),before)
            with self.assertRaises(RouteViolation):
                world.apply_delta({"move_to":"north","advance_minutes":1},
                    acting_entity="Tarin",narrative_event="Unconfirmed movement")
            self.assertEqual(world.to_dict(),before)
            t=world.clock_minutes
            world.apply_delta({"move_to":"north","advance_minutes":15},
                acting_entity="Tarin",narrative_event="Tarin walks to the watch house.")
            self.assertEqual(world.get_npc("Tarin").location_id,"watch_house")
            self.assertEqual(world.clock_minutes-t,15)
            self.assertEqual(world.player_location_id,"river_station")
        finally:
            bound.close()
            sim.stop()


    def test_empty_reviewed_routes_keep_native_local_play_guarded(self):
        world=self.world()
        bound=RouteBinding(world,[],scope="synthetic")
        try:
            self.assertEqual(bound.snapshot_routes(),[])
            before=world.to_dict()
            with self.assertRaises(RouteViolation):
                world.apply_delta({"move_to":"north","advance_minutes":300},
                    acting_entity="Traveler",narrative_event="Unreviewed travel")
            with self.assertRaises(RouteViolation):
                bound.authorize_player_move("Walk north.","north")
            with self.assertRaises(RouteViolation):
                world.move_entity("Traveler","hill")
            self.assertEqual(world.to_dict(),before)
            world.apply_delta({"advance_minutes":5},acting_entity="Traveler",
                narrative_event="The traveler observes the room.")
            self.assertEqual(world.player_location_id,"station")
            self.assertEqual(world.clock_minutes,before["clock_minutes"]+5)
            self.assertEqual(bound.snapshot_routes(),[])
        finally:
            bound.close()
            world.bus.close()


    def test_detached_legacy_topology_keeps_cyrillic_names_and_no_invented_edges(self):
        from test_canon_migration_geography import geography_fixture
        from test_canon_migration_mapping import pack
        from integrations.canon_migration_mapping import prepare_mapping
        from integrations.canon_migration_geography import prepare_geography,review_route_durations
        from integrations.adventure_migration_topology import build_topology
        data=geography_fixture()
        data["places"][0]["name"]="Гавань"
        data["places"][1]["name"]="Холм"
        data["travel_routes"]=[]
        capture=pack(data)
        identities=prepare_mapping(capture,identities={"human":"Путник","n1":"Моряк","n2":"Писарь"},
            reviewer="fixture identity review")
        mapping=prepare_geography(capture,reviewer="fixture geography review")
        rp=review_route_durations(capture,mapping,locations={"harbor":"harbor","hill":"hill"},
            reviews=[],reviewer="fixture no current routes")
        world,guard=build_topology(capture,mapping,rp,identities,scope="synthetic")
        try:
            self.assertEqual(world.player_name,"Путник")
            self.assertEqual(world.get_location("harbor").name,"Гавань")
            self.assertEqual(world.get_location("hill").name,"Холм")
            self.assertEqual(world.player_location_id,"harbor")
            self.assertEqual(set(world.to_dict()["locations"]),{"harbor","hill"})
            self.assertEqual(guard.snapshot_routes(),[])
            with self.assertRaises(RouteViolation):
                world.move_entity("Путник","hill")
            self.assertEqual(world.clock_minutes,0)
        finally:
            guard.close()
            world.bus.close()
        bad=review_route_durations(capture,mapping,locations={"harbor":"Гавань","hill":"Холм"},
            reviews=[],reviewer="fixture bad slugs")
        with self.assertRaises(ValueError):
            build_topology(capture,mapping,bad,identities,scope="synthetic")
        # A reviewed current route may be represented; historical travel
        # records still cannot produce additional edges or reverse routes.
        data=geography_fixture()
        capture=pack(data)
        identities=prepare_mapping(capture,identities={"human":"Traveler","n1":"Sailor","n2":"Clerk"},
            reviewer="fixture identity")
        mapping=prepare_geography(capture,reviewer="fixture geography")
        row=next(r for r in mapping["packet"]["routes"] if r["id"]=="foot")
        rp=review_route_durations(capture,mapping,locations={"harbor":"harbor","hill":"hill"},
            reviews=[{"route":"foot","source_hash":row["source_hash"],"minutes":60,"evidence":"fixture duration"}],
            reviewer="fixture route review")
        world,guard=build_topology(capture,mapping,rp,identities,scope="synthetic")
        try:
            self.assertEqual(world.get_location("harbor").exits,{"hill":"hill"})
            self.assertEqual(world.get_location("hill").exits,{})
            self.assertEqual(len(guard.snapshot_routes()),1)
        finally:
            guard.close()
            world.bus.close()


    def test_integrated_migration_assembles_native_roster_memory_and_physical_guard(self):
        from test_canon_migration_plan import fixture_inputs
        from integrations.canon_migration_plan import prepare_plan
        from integrations.adventure_migration_assembly import assemble
        args,placements=fixture_inputs()
        plan=prepare_plan(*args,placements=placements,reviewer="fixture")
        world,guard,resources=assemble(*args,plan,scope="synthetic")
        try:
            self.assertEqual(world.player_name,"Путник")
            self.assertEqual(world.player_location_id,"harbor")
            self.assertEqual(set(world.all_npcs()),{"Моряк"})
            self.assertIsNone(world.get_npc("Писарь"))
            rec=world.get_npc("Моряк")
            self.assertEqual(rec.tier.value,"cold")
            self.assertEqual(rec.goal,"Fixture goal n1")
            self.assertIn("ONLY_A_FLASH",str(rec.formative_memories))
            self.assertNotIn("OTHER_ACTOR_SECRET",str(rec.formative_memories))
            self.assertEqual(rec.relationships["Писарь"],"own source")
            self.assertEqual(guard.snapshot_routes(),[])
            self.assertEqual(guard.physical.eligibility("Моряк","revive","world")["reason"],"forbidden")
            self.assertEqual(guard.physical.eligibility("Моряк","flight","world")["status"],"needs_resolution")
            self.assertEqual(guard.physical.eligibility("Моряк","spark","world")["reason"],"injury_blocks_ability")
            self.assertEqual(resources.ledger.stock("body:sailor","mana"),0)
            self.assertEqual(world.clock_minutes,0)
            self.assertEqual(world.get_narrative_log(),[])
            self.assertEqual(guard.physical.injuries("Моряк")[0].kind,"prior_condition")
            with self.assertRaises(RouteViolation):
                world.move_entity("Путник","hill")
        finally:
            guard.close()
            resources.close()
            world.bus.close()
