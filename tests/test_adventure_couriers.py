"""Real original native courier journey, private observation and joint restore."""
import importlib.util
import json
import os
from pathlib import Path
import unittest

from integrations.adventure_routes import Route,RouteBinding,RouteViolation
from integrations.adventure_journeys import JourneyBinding,transit_id
from integrations.adventure_travel_policy import TravelPolicy
from integrations.adventure_resources import ResourceBinding
from integrations.adventure_transport import Channel,NoticeBinding
from integrations.adventure_couriers import CourierBinding
from integrations.adventure_macro import MacroBinding
from integrations.adventure_checkpoint import capture,restore
from integrations.adventure_talemate_knowledge import export_received_report

S="integration-test-author"
R="integration-test-recipient"
ID="integration-test-dispatch"
SECRET="SEALED_REPORT_881"
native=importlib.util.find_spec("concordia") is not None
enabled=os.getenv("EDWARD_REQUIRE_SCHEDULED_JOURNEYS")=="1"
if enabled and not native:
    raise RuntimeError("Native journey profile required")

@unittest.skipUnless(enabled,"Dedicated patched native CI")
class CourierTests(unittest.TestCase):
    def factory(self):
        from examples.adventure import adventure_prefab,runner,story_state
        from concordia.components.agent.human_act_component import HumanActComponent
        root=Path(__file__).resolve().parents[1]
        bible=story_state.WorldBible.from_json_path(str(root/"fixtures"/"adventure"/"frontier_station.json"))
        for seed in bible.seed_npcs:
            if seed.name in ("Oren","Mera"):
                seed.location_name="Watch House"
        sim=adventure_prefab.AdventureSimulation(
            model=runner.RichLocalMockModel(),player_name="Diagnostic traveler",
            player_act_component=HumanActComponent(input_reader=lambda _:"Look."),
            enable_async_npc_plan=False,bible=bible)
        sim.ledger.expand_location("watch_house",description="Watch house",exits={"west":"Storehouse","south":"River Station"})
        sim.ledger.expand_location("river_station",description="River crossing",
                                   exits={"east":"Storehouse"})
        sim.roster.hibernate_to_cold("Oren")
        return sim

    def setup_world(self):
        sim=self.factory()
        world=sim.ledger
        resources=ResourceBinding(world,scope="synthetic")
        resources.ledger.deposit("npc:oren","food",5)
        routes=RouteBinding(world,[Route("watch_house","storehouse",30),
            Route("river_station","storehouse",15),Route("watch_house","river_station",15)],scope="synthetic")
        policy=TravelPolicy(routes,resources,
            [{"origin":"watch_house","destination":"storehouse","mode":"foot","provisions":{"food":2}}],
            {"Oren":{"holder":"npc:oren","modes":["foot"]}},scope="synthetic")
        journeys=JourneyBinding(routes,scope="synthetic",policy=policy)
        notices=NoticeBinding(world,[Channel(S,R,0,mode="contact")],scope="synthetic",
            simulation=sim,recipient_entities={R:"Tarin"})
        couriers=CourierBinding(journeys,notices,{S:"Mera"},scope="synthetic")
        macro=MacroBinding(world,scope="synthetic",minutes_per_cycle=60)
        return sim,resources,routes,notices,macro

    def dispatch(self,c,**kwargs):
        return c.dispatch(**({"id":ID,"sender":S,"courier":"Oren","recipient":R,
            "destination":"storehouse","claim":SECRET,"evidence":"fixture:briefing","lifetime":180}|kwargs))

    def close(self,session):
        sim,res,routes,notices,macro=session
        for binding in (macro,notices,routes,res): binding.close()
        sim.stop()

    def test_native_contact_only_wait_restore_deliver_once(self):
        session=self.setup_world()
        other=again=None
        sim,res,routes,notices,macro=session
        w=sim.ledger
        c=routes.journeys.couriers
        try:
            with self.assertRaises(ValueError):
                notices.send(sender=S,recipient=R,claim=SECRET,evidence="fixture:fake")
            start=w.clock_minutes
            mission=self.dispatch(c)
            self.assertEqual(mission.status,"traveling")
            self.assertEqual(self.dispatch(c),mission)
            with self.assertRaises(ValueError):
                self.dispatch(c,claim="changed")
            self.assertEqual(res.ledger.stock("npc:oren","food"),3)
            self.assertEqual(w.get_npc("Oren").location_id,transit_id("Oren"))
            w.advance_clock(10)
            routes.set_open("watch_house","storehouse",False)
            w.advance_clock(40)
            self.assertEqual(notices.received(R),"")
            self.assertEqual(c.mission(ID).status,"traveling")
            routes.set_open("watch_house","storehouse",True)
            w.advance_clock(19)
            self.assertEqual(notices.received(R),"")
            w.advance_clock(1)
            self.assertEqual(w.get_npc("Oren").location_id,"storehouse")
            self.assertEqual(c.mission(ID).status,"waiting")
            self.assertEqual(notices.received(R),"")
            self.assertNotIn(SECRET,str(sim.observation_queue.get_all()))
            with self.assertRaises(ValueError):
                notices._deliver_contact(c.mission(ID),c)
            macro.sync()
            saved=capture(sim,resources=res,routes=routes,notices=notices,macro=macro,scope="synthetic")
            other=restore(json.loads(json.dumps(saved)),factory=self.factory,scope="synthetic")
            fresh,rs,rr,rn,rm=other
            cc=rr.journeys.couriers
            self.assertEqual(cc.mission(ID).status,"waiting")
            self.assertEqual(rn.received(R),"")
            # Recipient arrives by an actual authorized native route.
            fresh.ledger.apply_delta({"move_to":"storehouse","advance_minutes":15},
                acting_entity="Tarin",narrative_event="")
            # The prior clock tick precedes movement. Next actual boundary
            # confirms both NPCs present at the agreed location.
            fresh.ledger.advance_clock(1)
            delivered=cc.mission(ID)
            self.assertEqual(delivered.status,"delivered")
            self.assertEqual(rs.ledger.stock("npc:oren","food"),3)
            report=export_received_report(rn,run_id="integration-test-courier-run",recipient=R,
                message_id=delivered.receipt,scope="synthetic")["packet"]["report"]
            self.assertEqual(report["contact"]["courier"],"Oren")
            self.assertEqual(report["contact"]["author"],"Mera")
            self.assertEqual(report["contact"]["entrusted_minute"],start)
            self.assertEqual(report["contact"]["received_minute"],fresh.ledger.clock_minutes)
            self.assertEqual(report["claim"],SECRET)
            queued=fresh.observation_queue.get_all()
            self.assertEqual(sum(SECRET in x for x in queued["Tarin"]),1)
            for actor in ("Mera","Oren",fresh.ledger.player_name):
                self.assertNotIn(SECRET,str(queued.get(actor,[])))
            fresh.ledger.advance_clock(20)
            self.assertEqual(self.dispatch(cc),delivered)
            self.assertEqual(sum(SECRET in x for x in fresh.observation_queue.get_all()["Tarin"]),1)
            self.assertEqual(c.mission(ID).status,"waiting")
            self.assertEqual(notices.received(R),"")
            # Native observation enters the original individual memory.
            from examples.adventure import roster_manager
            from concordia.components.game_master import make_observation
            from concordia.typing import entity
            fresh.roster.rebalance_tiers()
            actor=fresh.roster.get_live_entity("Tarin")
            if actor is None:
                from examples.adventure.world_ledger import NpcTier
                actor=fresh.roster.rehydrate_from_cold("Tarin",target_tier=NpcTier.WARM)
            comp=fresh.game_master.get_component(make_observation.DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY)
            spec=entity.ActionSpec(call_to_action=make_observation.DEFAULT_CALL_TO_MAKE_OBSERVATION.format(name="Tarin"),
                output_type=entity.OutputType.MAKE_OBSERVATION,tag="diagnostic")
            actor.observe(comp.pre_act(spec))
            self.assertIn(SECRET,str(roster_manager.extract_entity_memories(actor)))
            self.assertNotIn(SECRET,str(roster_manager.extract_entity_memories(fresh.player_entity)))
            rm.sync()
            delivered_save=capture(fresh,resources=rs,routes=rr,notices=rn,macro=rm,scope="synthetic")
            again=restore(json.loads(json.dumps(delivered_save)),factory=self.factory,scope="synthetic")
            third,ts,tr,tn,tm=again
            self.assertEqual(tr.journeys.couriers.mission(ID),delivered)
            third.ledger.advance_clock(1)
            self.assertEqual(tn.received(R).count(SECRET),1)
            self.assertNotIn(SECRET,str(third.observation_queue.get_all()))
            self.assertEqual(ts.ledger.stock("npc:oren","food"),3)
        finally:
            if again: self.close(again)
            if other: self.close(other)
            self.close(session)

    def test_wrong_briefing_expiry_cancel_and_no_receipt(self):
        session=self.setup_world()
        sim,res,routes,notices,macro=session
        c=routes.journeys.couriers
        try:
            with self.assertRaises(ValueError):
                self.dispatch(c,courier="Tarin")
            self.assertEqual(res.ledger.stock("npc:oren","food"),5)
            self.dispatch(c,lifetime=20)
            sim.ledger.advance_clock(30)
            self.assertEqual(c.mission(ID).status,"expired")
            self.assertIsNone(c.mission(ID).receipt)
            self.assertEqual(notices.received(R),"")
            sim.ledger.apply_delta({"move_to":"storehouse","advance_minutes":15},
                acting_entity="Tarin",narrative_event="")
            sim.ledger.advance_clock(1)
            self.assertEqual(notices.received(R),"")
            self.assertEqual(c.cancel(ID).status,"expired")
        finally:
            self.close(session)

    def test_explicit_cancellation_does_not_deliver_or_teleport(self):
        session=self.setup_world()
        sim,res,routes,notices,macro=session
        c=routes.journeys.couriers
        try:
            self.dispatch(c)
            sim.ledger.advance_clock(10)
            canceled=c.cancel(ID)
            self.assertEqual(canceled.status,"canceled")
            self.assertIsNone(canceled.receipt)
            self.assertEqual(sim.ledger.get_npc("Oren").location_id,transit_id("Oren"))
            sim.ledger.apply_delta({"move_to":"storehouse","advance_minutes":15},
                acting_entity="Tarin",narrative_event="")
            sim.ledger.advance_clock(5)
            self.assertEqual(sim.ledger.get_npc("Oren").location_id,"storehouse")
            self.assertEqual(notices.received(R),"")
            self.assertEqual(res.ledger.stock("npc:oren","food"),3)
            self.assertEqual(c.mission(ID),canceled)
        finally:
            self.close(session)
