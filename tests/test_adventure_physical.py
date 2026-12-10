"""Native stock, guarded movement and combined save for reviewed physical state."""
import importlib.util
import json
import os
import unittest
from integrations.adventure_physical import PhysicalBinding
from integrations.adventure_routes import Route,RouteBinding,RouteViolation
from integrations.adventure_resources import ResourceBinding
from integrations.adventure_transport import NoticeBinding,Channel
from integrations.adventure_macro import MacroBinding
from integrations.adventure_checkpoint import capture,restore
from integrations.adventure_journeys import JourneyBinding

native=importlib.util.find_spec("concordia") is not None
enabled=os.getenv("EDWARD_REQUIRE_SCHEDULED_JOURNEYS")=="1"

def ability(status="established",cost=None):
    return {"status":status,"source":"fixture:reviewed-source","limits":"Fixture local contact only",
            "cost":cost or {}}

@unittest.skipUnless(enabled and native,"Dedicated patched native CI")
class PhysicalTests(unittest.TestCase):
    def factory(self):
        from test_adventure_journeys import JourneyTests
        return JourneyTests().factory()

    def session(self):
        sim=self.factory()
        w=sim.ledger
        resources=ResourceBinding(w,scope="synthetic")
        resources.ledger.deposit("body:player","mana",6)
        resources.ledger.deposit("body:player","stamina",2)
        routes=RouteBinding(w,[Route("river_station","watch_house",15),
            Route("watch_house","storehouse",30)],scope="synthetic")
        phys=PhysicalBinding(routes,resources,{
            w.player_name:{"holder":"body:player","abilities":{
                "fire":ability(cost={"mana":4,"stamina":2}),"flight":ability("conditional"),
                "sword":ability("forbidden"),"walk":ability()}},
            "Tarin":{"holder":"body:tarin","abilities":{"strike":ability()}},
            "Oren":{"holder":"body:oren","abilities":{"walk":ability()}}
        },scope="synthetic")
        notices=NoticeBinding(w,[Channel("integration-test-s","integration-test-r",60)],scope="synthetic")
        macro=MacroBinding(w,scope="synthetic",minutes_per_cycle=60)
        return sim,resources,routes,notices,macro

    def close(self,s):
        sim,res,routes,notices,macro=s
        for b in (macro,notices,routes,res): b.close()
        sim.stop()

    def test_native_attempt_cost_player_permission_and_eligibility(self):
        session=self.session()
        sim,res,routes,_,_=session
        p=routes.physical
        actor=sim.ledger.player_name
        kw=dict(id="integration-test-fire",actor=actor,ability="fire",target="Tarin",
                controller="player",action="Use fire.",evidence="fixture:attempt")
        try:
            self.assertEqual(p.eligibility(actor,"flight","player")["status"],"needs_resolution")
            self.assertEqual(p.eligibility(actor,"sword","player")["status"],"rejected")
            self.assertEqual(p.eligibility(actor,"unknown","player")["status"],"rejected")
            self.assertEqual(p.eligibility(actor,"fire","world")["status"],"rejected")
            self.assertFalse(p.eligibility(actor,"fire","player")["outcome_guaranteed"])
            with self.assertRaises(ValueError): p.attempt(**kw)
            p.authorize_player(id=kw["id"],ability="fire",target="Tarin",action=kw["action"])
            with self.assertRaises(ValueError): p.snapshot()
            with self.assertRaises(ValueError): p.attempt(**(kw|{"action":"Different action."}))
            self.assertEqual(res.ledger.stock("body:player","mana"),6)
            p.authorize_player(id=kw["id"],ability="fire",target="Tarin",action=kw["action"])
            a=p.attempt(**kw)
            self.assertEqual(p.attempt(**kw),a)
            self.assertEqual(res.ledger.stock("body:player","mana"),2)
            self.assertEqual(res.ledger.stock("body:player","stamina"),0)
            self.assertEqual(p.injuries("Tarin"),())
            self.assertTrue(res.ledger.is_conserved())
            self.assertEqual(p.eligibility(actor,"fire","player")["reason"],"insufficient_resources")
            with self.assertRaises(ValueError): p.attempt(**(kw|{"evidence":"changed"}))
        finally:
            self.close(session)

    def test_reviewed_injury_blocks_native_movement_and_survives_restore(self):
        session=self.session()
        other=None
        sim,res,routes,notices,macro=session
        p=routes.physical
        w=sim.ledger
        try:
            a=p.attempt(id="integration-test-strike",actor="Tarin",ability="strike",
                target=w.player_name,controller="world",action="Strike.",evidence="fixture:attempt")
            i=p.record_injury(id="integration-test-injury",attempt=a.id,description="Reviewed leg injury",
                blocks=["walk"],prevents_movement=True,evidence="fixture:outcome",min_recovery_minutes=60)
            self.assertEqual(p.eligibility(w.player_name,"walk","player")["reason"],"injury_blocks_ability")
            with self.assertRaises(RouteViolation):
                routes.authorize_player_move("Walk north.","north")
            with self.assertRaises(RouteViolation):
                w.apply_delta({"move_to":"north","advance_minutes":15},acting_entity=w.player_name,narrative_event="")
            self.assertEqual(w.player_location_id,"river_station")
            with self.assertRaises(ValueError): p.recover(i.id,evidence="fixture:early")
            w.advance_clock(30)
            macro.sync()
            saved=capture(sim,resources=res,routes=routes,notices=notices,macro=macro,scope="synthetic")
            other=restore(json.loads(json.dumps(saved)),factory=self.factory,scope="synthetic")
            fresh,rs,rr,rn,rm=other
            q=rr.physical
            self.assertEqual(q.injuries(fresh.ledger.player_name),(i,))
            fresh.ledger.advance_clock(30)
            self.assertTrue(q.movement_blocked(fresh.ledger.player_name))
            q.recover(i.id,evidence="fixture:reviewed-recovery")
            self.assertFalse(q.movement_blocked(fresh.ledger.player_name))
            self.assertTrue(p.movement_blocked(w.player_name))
            fresh.ledger.apply_delta({"move_to":"north","advance_minutes":15},
                acting_entity=fresh.ledger.player_name,narrative_event="")
            self.assertEqual(fresh.ledger.player_location_id,"watch_house")
            self.assertEqual(w.player_location_id,"river_station")
        finally:
            if other: self.close(other)
            self.close(session)

    def test_remote_attempt_and_injured_cold_routine(self):
        session=self.session()
        sim,res,routes,notices,macro=session
        w=sim.ledger
        p=routes.physical
        try:
            with self.assertRaises(ValueError):
                p.attempt(id="integration-test-remote",actor="Tarin",ability="strike",
                    target="Oren",controller="world",action="Strike.",evidence="fixture:remote")
            # Actual local encounter in the watch house before the NPC routine.
            w.apply_delta({"move_to":"north","advance_minutes":15},
                acting_entity="Tarin",narrative_event="")
            a=p.attempt(id="integration-test-local",actor="Tarin",ability="strike",
                target="Oren",controller="world",action="Strike.",evidence="fixture:local")
            p.record_injury(id="integration-test-oren-injury",attempt=a.id,description="Leg injury",
                blocks=["walk"],prevents_movement=True,evidence="fixture:outcome",min_recovery_minutes=60)
            j=JourneyBinding(routes,scope="synthetic")
            w.advance_clock(60)
            self.assertNotIn("Oren",j.pending())
            self.assertEqual(w.get_npc("Oren").location_id,"watch_house")
            p.recover("integration-test-oren-injury",evidence="fixture:recovery")
            w.advance_clock(1)
            self.assertIn("Oren",j.pending())
            w.advance_clock(30)
            self.assertEqual(w.get_npc("Oren").location_id,"storehouse")
        finally:
            self.close(session)

    def test_native_model_cannot_overwrite_physical_status(self):
        import time
        from test_adventure_guarded_turns import GuardedTurns
        sim,model,routes,actions=GuardedTurns().factory(
            {"player_status":"Completely healed by unexplained magic.",
             "add_inventory":["UNREVIEWED_REWARD"],"advance_minutes":5},"Wait.")
        res=ResourceBinding(sim.ledger,scope="synthetic")
        p=PhysicalBinding(routes,res,{sim.ledger.player_name:{
            "holder":"body:player","abilities":{"walk":ability()}}},scope="synthetic")
        try:
            w=sim.ledger
            before=w.clock_minutes
            inventory=list(w.to_dict()["player_inventory"])
            result=sim.scene_resolver._resolve_foreground_turn(w.player_name,"Wait.",time.perf_counter())
            self.assertIn("review required",result)
            self.assertIn("Physical state",routes.last_rejection["reason"])
            self.assertEqual(w.clock_minutes,before)
            self.assertEqual(w.to_dict()["player_inventory"],inventory)
            self.assertNotIn("Completely healed",str(w.get_narrative_log()))
            with self.assertRaises(RouteViolation):
                routes.snapshot_routes()
        finally:
            routes.close()
            res.close()
            sim.stop()
