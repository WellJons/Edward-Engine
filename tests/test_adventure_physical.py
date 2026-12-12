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
            "Tarin":{"holder":"body:tarin","abilities":{"strike":ability(),
                "shield_parry":ability(cost={"stamina":1})|{"requires_stock":{"equipment:shield":1}}},
                "reflexes":{"integration-test-trained-parry":{"cue_kind":"visible_close_swing",
                    "ability":"shield_parry","source":"fixture:established-training"}}},
            "Oren":{"holder":"body:oren","abilities":{"walk":ability()}}
        },scope="synthetic")
        notices=NoticeBinding(w,[Channel("integration-test-s","integration-test-r",60)],scope="synthetic")
        macro=MacroBinding(w,scope="synthetic",minutes_per_cycle=60)
        return sim,resources,routes,notices,macro

    def close(self,s):
        sim,res,routes,notices,macro=s
        for b in (macro,notices,routes,res): b.close()
        sim.stop()

    def test_story_combat_frame_reaches_participant_resolver_only_for_new_exchange(self):
        from scripts.native_session_rehearsal import initial,close
        from scripts.native_turn import foreground_context
        from integrations.adventure_story_combat import combat_baseline,resolve_training,ACTION
        session=initial([],story_combat=True)
        try:
            sim=session[0]
            before=combat_baseline(sim.ledger)
            result=resolve_training(session,ACTION)
            self.assertEqual(result["result"],"blocked")
            player=foreground_context(sim,actor=sim.ledger.player_name,combat_before=before)
            defender=foreground_context(sim,actor="Mera",combat_before=before)
            other=foreground_context(sim,actor="Tarin",combat_before=before)
            self.assertEqual(player["recognized_combat_frame"][0]["result"],"blocked")
            self.assertEqual(defender["recognized_combat_frame"][0]["target"],"Mera")
            self.assertNotIn("recognized_combat_frame",other)
            self.assertNotIn("recognized_combat_frame",foreground_context(sim,actor="Mera",
                combat_before=combat_baseline(sim.ledger)))
        finally:
            close(session)

    def test_story_practice_distinct_defenses_and_fatigue_survive_reload(self):
        from scripts.native_session_rehearsal import initial,factory,snapshot,close
        from integrations.adventure_story_combat import resolve_training,ACTION,DODGE_ACTION
        session=initial([],story_combat=True);fresh=None
        try:
            sim,res,routes,_,_=session
            self.assertEqual("blocked",resolve_training(session,ACTION)["result"])
            self.assertEqual(4,res.ledger.stock("body:player","mana"))
            self.assertEqual(2,res.ledger.stock("body:mera","mana"))
            sim.ledger.advance_clock(1)
            self.assertEqual("avoided",resolve_training(session,"Эд направляет учебный импульс в Тарина.")["result"])
            self.assertEqual(0,res.ledger.stock("body:tarin","stamina"))
            self.assertEqual(2,res.ledger.stock("body:player","mana"))
            fresh=restore(json.loads(json.dumps(snapshot(session))),factory=lambda:factory([]),scope="synthetic")
            game,stock,rt,_,_=fresh
            game.ledger.advance_clock(1)
            self.assertEqual("contact",resolve_training(fresh,DODGE_ACTION)["result"])
            self.assertEqual(0,stock.ledger.stock("body:player","mana"))
            self.assertEqual((),rt.physical.injuries("Tarin"))
            before=rt.physical.snapshot()
            self.assertEqual("unavailable",resolve_training(fresh,ACTION)["result"])
            self.assertEqual(before,rt.physical.snapshot())
            self.assertEqual(2,stock.ledger.stock("body:mera","mana"))
            self.assertTrue(stock.ledger.is_conserved())
            self.assertEqual(3,len(before["outcomes"]))
        finally:
            if fresh is not None:close(fresh)
            close(session)

    def test_story_counter_waits_for_actual_player_decision_across_restore(self):
        from examples.adventure.runner import RichLocalMockModel
        from scripts.native_session_rehearsal import initial,factory,snapshot,close
        from integrations.adventure_story_combat import (resolve_training,counter_opportunity,
            resolve_counter,pending_counter,FREE_ACTION,DEFEND_ACTION,COUNTER,DEFENSE)
        class ChoiceModel(RichLocalMockModel):
            counter=True
            def sample_choice(self,prompt,responses,**kwargs):
                options=list(responses)
                preferred=("Attempt technique: "+COUNTER if self.counter else "Decline all listed techniques.")
                for wanted in (preferred,"Attempt technique: "+DEFENSE):
                    for i,key in enumerate(options):
                        if f"({key}) {wanted}\n" in prompt:
                            return i,key,{}
                return super().sample_choice(prompt,responses,**kwargs)
        model=ChoiceModel();session=initial([],story_combat=True,model=model);fresh=None
        try:
            sim,res,routes,_,_=session
            sim.roster.get_live_entity("Mera").get_act_component()._randomize_choices=False
            result=resolve_training(session,FREE_ACTION)
            sim.ledger.advance_clock(1)
            minute=sim.ledger.clock_minutes
            self.assertTrue(counter_opportunity(session,FREE_ACTION,result))
            saved=snapshot(session)
            incoming=pending_counter(saved["packet"])
            self.assertIsNotNone(incoming)
            self.assertEqual(minute,incoming["minute"])
            self.assertIsNone(routes.physical.response(incoming["id"]))
            remaining=res.ledger.stock("body:mera","mana")
            fresh=restore(json.loads(json.dumps(saved)),factory=lambda:factory([],model=model),scope="synthetic")
            game,stock,rt,_,_=fresh
            self.assertEqual(minute,game.ledger.clock_minutes)
            with self.assertRaisesRegex(ValueError,"ответный учебный импульс"):
                resolve_counter(fresh,"Продолжай")
            self.assertEqual("blocked",resolve_counter(fresh,DEFEND_ACTION)["result"])
            self.assertEqual(3,stock.ledger.stock("body:player","mana"))
            self.assertEqual(remaining,stock.ledger.stock("body:mera","mana"))
            self.assertEqual(minute,game.ledger.clock_minutes)
            self.assertIsNone(pending_counter(snapshot(fresh)["packet"]))
            self.assertIsNone(resolve_counter(fresh,DEFEND_ACTION))
            self.assertTrue(stock.ledger.is_conserved())
        finally:
            if fresh is not None:close(fresh)
            close(session)

    def test_story_free_sparring_uses_native_npc_choice_and_only_spends_if_chosen(self):
        from examples.adventure.runner import RichLocalMockModel
        from scripts.native_session_rehearsal import initial,close
        from integrations.adventure_story_combat import resolve_training,FREE_ACTION,DEFENSE
        class ChoiceModel(RichLocalMockModel):
            decline=True
            def sample_choice(self,prompt,responses,**kwargs):
                options=list(responses)
                wanted="Decline all listed techniques." if self.decline else "Attempt technique: "+DEFENSE
                for i,key in enumerate(options):
                    if f"({key}) {wanted}\n" in prompt:
                        return i,key,{}
                return super().sample_choice(prompt,responses,**kwargs)
        model=ChoiceModel()
        session=initial([],story_combat=True,model=model)
        try:
            sim,res,routes,_,_=session
            sim.roster.get_live_entity("Mera").get_act_component()._randomize_choices=False
            result=resolve_training(session,FREE_ACTION)
            self.assertEqual("contact",result["result"])
            self.assertEqual(3,res.ledger.stock("body:mera","mana"))
            self.assertEqual(4,res.ledger.stock("body:player","mana"))
            self.assertEqual(["Tarin"],result["witnesses"])
            witnesses=routes.physical.snapshot()["witnesses"]
            self.assertEqual({"Mera","Tarin",sim.ledger.player_name},{x["viewer"] for x in witnesses})
            self.assertNotIn("Oren",{x["viewer"] for x in witnesses})
            self.assertIsNone(next(iter(routes.physical._reactions.values())).ability)
            model.decline=False
            sim.ledger.advance_clock(1)
            result=resolve_training(session,FREE_ACTION)
            self.assertEqual("blocked",result["result"])
            self.assertEqual(2,res.ledger.stock("body:mera","mana"))
            self.assertEqual(2,res.ledger.stock("body:player","mana"))
            self.assertEqual(2,len(routes.physical._outcomes))
            self.assertTrue(res.ledger.is_conserved())
        finally:
            close(session)

    def test_authored_multi_defense_uses_actual_npc_choice_and_distinct_contact(self):
        from dataclasses import replace
        from examples.adventure.runner import RichLocalMockModel
        from scripts.native_session_rehearsal import initial,close
        from integrations.adventure_story_combat import (DefenseOption,Contact,FREE_TRAINING,FREE_ACTION,
            COUNTER,COUNTER_SOURCE,DEFENSE,resolve_authored_exchange)
        class ChoiceModel(RichLocalMockModel):
            def sample_choice(self,prompt,responses,**kwargs):
                options=list(responses)
                for i,key in enumerate(options):
                    if f"({key}) Attempt technique: {COUNTER}\n" in prompt:
                        return i,key,{}
                return super().sample_choice(prompt,responses,**kwargs)
        session=initial([],story_combat=True,model=ChoiceModel())
        try:
            sim,res,routes,_,_=session
            sim.roster.get_live_entity("Mera").get_act_component()._randomize_choices=False
            # This is a separate synthetic authored collision, not a rule
            # that an arbitrary counter always defeats another technique.
            exchange=replace(FREE_TRAINING,alternatives=(DefenseOption(COUNTER,COUNTER_SOURCE,
                Contact("avoided","The two test pulses miss each other.")),))
            result=resolve_authored_exchange(session,actor=sim.ledger.player_name,
                target="Mera",action=FREE_ACTION,exchange=exchange)
            self.assertEqual(result["result"],"avoided")
            self.assertEqual(res.ledger.stock("body:player","mana"),4)
            self.assertEqual(res.ledger.stock("body:mera","mana"),2)
            physical=routes.physical.snapshot()
            self.assertEqual(len(physical["reactions"]),1)
            self.assertEqual(physical["reactions"][0]["ability"],COUNTER)
            self.assertEqual(physical["outcomes"][0]["rule"]["defense"],COUNTER)
            self.assertFalse(physical["injuries"])
            sim.ledger.advance_clock(1)
            before=routes.physical.snapshot()
            invalid=replace(exchange,alternatives=(replace(exchange.alternatives[0],source="wrong"),))
            refused=resolve_authored_exchange(session,actor=sim.ledger.player_name,
                target="Mera",action=FREE_ACTION,exchange=invalid)
            self.assertEqual(refused["result"],"unavailable")
            self.assertEqual(routes.physical.snapshot(),before)
        finally:
            close(session)

    def test_authored_exchange_reuses_other_techniques_and_persists_harm(self):
        from integrations.adventure_story_combat import Exchange,Contact,InjuryEffect,resolve_authored_exchange
        session=self.session();fresh=None
        try:
            sim,res,routes,notices,macro=session
            actor=sim.ledger.player_name
            # This is an independently authored hazardous encounter, not
            # the harmless story exercise or an inferred universal hit law.
            res.ledger.deposit("body:tarin","equipment:shield",1)
            encounter=Exchange("fire","shield_parry","fixture:hazardous-contact",
                "fixture:reviewed-source","fixture:reviewed-source","visible_close_swing",
                "A visible close-range attack.",
                Contact("blocked","The shield stops the attack."),
                Contact("partial_contact","The impact injures the repairer's leg.",
                    InjuryEffect("Injured leg",("strike",),True,60)))
            result=resolve_authored_exchange(session,actor=actor,target="Tarin",
                action="Attempt fire.",exchange=encounter)
            self.assertEqual("partial_contact",result["result"])
            self.assertEqual(2,res.ledger.stock("body:player","mana"))
            self.assertEqual(0,res.ledger.stock("body:player","stamina"))
            injury=routes.physical.injuries("Tarin")[0]
            self.assertEqual("Injured leg",injury.description)
            self.assertTrue(routes.physical.movement_blocked("Tarin"))
            self.assertEqual("injury_blocks_ability",routes.physical.eligibility("Tarin","strike","world")["reason"])
            sim.ledger.advance_clock(1)
            saved=capture(sim,resources=res,routes=routes,notices=notices,macro=macro,scope="synthetic")
            fresh=restore(json.loads(json.dumps(saved)),factory=self.factory,scope="synthetic")
            q=fresh[2].physical
            self.assertEqual((injury,),q.injuries("Tarin"))
            self.assertTrue(q.movement_blocked("Tarin"))
            self.assertEqual("partial_contact",next(iter(q._outcomes.values())).result)
            self.assertTrue(fresh[1].ledger.is_conserved())
        finally:
            if fresh is not None:self.close(fresh)
            self.close(session)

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


    def test_native_own_physical_report_updates_prompt_without_cross_actor_leak(self):
        from pathlib import Path
        from concordia.components.agent.report_function import ReportFunction
        from concordia.components.agent.human_act_component import HumanActComponent
        from concordia.typing.entity import free_action_spec
        from examples.adventure import runner,story_state,world_ledger
        from integrations.adventure_emotions import make_emotional_adventure
        from integrations.adventure_physical import (PHYSICAL_REPORT_KEY,own_physical_report,
            propose_npc_physical_attempt,execute_npc_physical_proposal)
        root=Path(__file__).resolve().parents[1]
        def factory():
            bible=story_state.WorldBible.from_json_path(
                str(root/"fixtures"/"adventure"/"frontier_station.json"))
            return make_emotional_adventure(model=runner.RichLocalMockModel(),
                player_act_component=HumanActComponent(input_reader=lambda _:"Look."),
                bible=bible,scope="synthetic",physical_context=True)
        sim=factory()
        w=sim.ledger
        res=ResourceBinding(w,scope="synthetic")
        routes=RouteBinding(w,[Route("river_station","watch_house",15)],scope="synthetic")
        notices=NoticeBinding(w,[Channel("integration-test-s","integration-test-r",60)],scope="synthetic")
        macro=MacroBinding(w,scope="synthetic",minutes_per_cycle=60)
        session=(sim,res,routes,notices,macro)
        other=None
        p=PhysicalBinding(routes,res,{
            w.player_name:{"holder":"body:player","abilities":{"fire":ability()}},
            "Tarin":{"holder":"body:tarin","abilities":{
                "TARIN_PRIVATE_TECHNIQUE":ability(cost={"mana":2}),
                "unknown_power":ability("unestablished")}},
            "Mera":{"holder":"body:mera","abilities":{
                "MERA_PRIVATE_TECHNIQUE":ability(cost={"stamina":1})}}
        },scope="synthetic")
        res.ledger.deposit("body:tarin","mana",3)
        res.ledger.deposit("body:mera","stamina",7)
        try:
            a=sim.roster.get_live_entity("Tarin")
            b=sim.roster.get_live_entity("Mera")
            self.assertIsInstance(a.get_component(PHYSICAL_REPORT_KEY),ReportFunction)
            self.assertNotIn(PHYSICAL_REPORT_KEY,sim.player_entity.get_all_context_components())
            before=own_physical_report(w,"Tarin")
            self.assertIn('"mana": 3',before)
            self.assertNotIn("unknown_power",before)
            self.assertNotIn("MERA_PRIVATE_TECHNIQUE",before)
            self.assertNotIn("fixture:reviewed-source",before)
            spec=free_action_spec(call_to_action="What does {name} do?",tag="diagnostic")
            # Exercise actual native prefab act path, not merely report callback.
            # ReportFunction logs the exact context returned by native pre_act.
            reports=[]
            a.get_act_component()._logging_channel=reports.append
            a.act(spec)
            self.assertTrue(any("TARIN_PRIVATE_TECHNIQUE" in str(x) for x in reports))
            self.assertNotIn("MERA_PRIVATE_TECHNIQUE",str(reports))
            other_reports=[]
            b.get_act_component()._logging_channel=other_reports.append
            b.act(spec)
            self.assertTrue(any("MERA_PRIVATE_TECHNIQUE" in str(x) for x in other_reports))
            self.assertNotIn("TARIN_PRIVATE_TECHNIQUE",str(other_reports))
            # Native CHOICE uses the original actor's own prompt and action
            # component. Mock choice order is fixed for reproducibility.
            a.get_act_component()._randomize_choices=False
            b.get_act_component()._randomize_choices=False
            with self.assertRaises(ValueError):
                propose_npc_physical_attempt(sim,id="integration-test-remote-proposal",actor="Tarin",target="Oren",
                    allowed=["TARIN_PRIVATE_TECHNIQUE"],scope="synthetic")
            with self.assertRaises(ValueError):
                propose_npc_physical_attempt(sim,id="integration-test-player-proposal",actor=w.player_name,target="Tarin",
                    allowed=["fire"],scope="synthetic")
            decline=propose_npc_physical_attempt(sim,id="integration-test-decline",actor="Mera",target="Tarin",
                allowed=["TARIN_PRIVATE_TECHNIQUE"],scope="synthetic")
            self.assertIsNone(decline.selected)
            self.assertIsNone(execute_npc_physical_proposal(p,decline,
                id="integration-test-decline",evidence="fixture:decline"))
            self.assertEqual(res.ledger.stock("body:mera","stamina"),7)
            stale=propose_npc_physical_attempt(sim,id="integration-test-stale",actor="Mera",target="Tarin",
                allowed=["MERA_PRIVATE_TECHNIQUE"],scope="synthetic")
            self.assertEqual(stale.selected,"MERA_PRIVATE_TECHNIQUE")
            res.ledger.deposit("body:mera","stamina",1)
            with self.assertRaisesRegex(ValueError,"Stale physical proposal"):
                execute_npc_physical_proposal(p,stale,id="integration-test-stale",
                    evidence="fixture:stale")
            self.assertEqual(res.ledger.stock("body:mera","stamina"),8)
            proposal=propose_npc_physical_attempt(sim,id="integration-test-self-spend",actor="Tarin",target="Mera",
                allowed=["TARIN_PRIVATE_TECHNIQUE","unknown_power","MERA_PRIVATE_TECHNIQUE"],
                scope="synthetic")
            self.assertEqual(proposal.eligible,("TARIN_PRIVATE_TECHNIQUE",))
            self.assertEqual(proposal.selected,"TARIN_PRIVATE_TECHNIQUE")
            self.assertEqual(res.ledger.stock("body:tarin","mana"),3)
            now=w.clock_minutes
            attempt=execute_npc_physical_proposal(p,proposal,
                id="integration-test-self-spend",evidence="fixture:self-spend")
            self.assertEqual(attempt.target,"Mera")
            self.assertEqual(execute_npc_physical_proposal(p,proposal,
                id="integration-test-self-spend",evidence="fixture:self-spend"),attempt)
            with self.assertRaisesRegex(ValueError,"Exact proposal identity"):
                execute_npc_physical_proposal(p,proposal,id="integration-test-other-id",evidence="fixture:self-spend")
            self.assertEqual(w.clock_minutes,now)
            self.assertEqual(p.injuries("Mera"),())
            after=own_physical_report(w,"Tarin")
            self.assertIn('"mana": 1',after)
            self.assertIn("insufficient_resources",after)
            p.authorize_player(id="integration-test-self-injury",ability="fire",target="Tarin",
                action="Use fire.")
            attempt=p.attempt(id="integration-test-self-injury",actor=w.player_name,
                ability="fire",target="Tarin",controller="player",action="Use fire.",
                evidence="fixture:private-cause")
            p.record_injury(id="integration-test-self-wound",attempt=attempt.id,
                description="Private director description",blocks=["TARIN_PRIVATE_TECHNIQUE","unknown_power"],
                prevents_movement=True,evidence="fixture:private-wound",min_recovery_minutes=60)
            injured=own_physical_report(w,"Tarin")
            self.assertIn("injury_blocks_ability",injured)
            self.assertIn('"movement_blocked": true',injured)
            self.assertNotIn("unknown_power",injured)
            self.assertNotIn("Private director description",injured)
            self.assertNotIn("fixture:private",injured)
            sim.roster.hibernate_to_cold("Tarin")
            a=sim.roster.rehydrate_from_cold("Tarin",target_tier=world_ledger.NpcTier.HOT)
            self.assertIsInstance(a.get_component(PHYSICAL_REPORT_KEY),ReportFunction)
            saved=capture(sim,resources=res,routes=routes,notices=notices,macro=macro,
                          scope="synthetic")
            other=restore(json.loads(json.dumps(saved)),factory=factory,scope="synthetic")
            fresh,rs,rr,rn,rm=other
            self.assertEqual(own_physical_report(fresh.ledger,"Tarin"),injured)
            with self.assertRaisesRegex(ValueError,"different physical session"):
                execute_npc_physical_proposal(rr.physical,proposal,
                    id="integration-test-new-session",evidence="fixture:other")
            rs.ledger.deposit("body:tarin","mana",5)
            self.assertIn('"mana": 6',own_physical_report(fresh.ledger,"Tarin"))
            self.assertIn('"mana": 1',own_physical_report(w,"Tarin"))
        finally:
            if other: self.close(other)
            self.close(session)

    def test_report_does_not_deadlock_native_component_thread_on_world_lock(self):
        from concurrent.futures import ThreadPoolExecutor
        from integrations.adventure_physical import own_physical_report
        session=self.session()
        sim,res,routes,_,_=session
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                with sim.ledger.lock:
                    result=pool.submit(own_physical_report,sim.ledger,"Tarin").result(timeout=2)
                    self.assertIn("temporarily unavailable",result)
            self.assertIn("strike",own_physical_report(sim.ledger,"Tarin"))
            with self.assertRaises(ValueError):
                own_physical_report(sim.ledger,sim.ledger.player_name)
        finally:
            self.close(session)


    def test_native_opposed_choice_and_exact_contact_law_survive_restore(self):
        from pathlib import Path
        from concordia.components.agent.human_act_component import HumanActComponent
        from examples.adventure import runner,story_state
        from integrations.adventure_emotions import make_emotional_adventure
        from integrations.adventure_physical import (
            InteractionRule,propose_npc_physical_attempt,execute_npc_physical_proposal)
        root=Path(__file__).resolve().parents[1]
        def factory():
            bible=story_state.WorldBible.from_json_path(
                str(root/"fixtures"/"adventure"/"frontier_station.json"))
            return make_emotional_adventure(model=runner.RichLocalMockModel(),
                player_act_component=HumanActComponent(input_reader=lambda _:"Look."),
                bible=bible,scope="synthetic",physical_context=True)
        sim=factory()
        w=sim.ledger
        res=ResourceBinding(w,scope="synthetic")
        routes=RouteBinding(w,[Route("river_station","watch_house",15)],scope="synthetic")
        notices=NoticeBinding(w,[Channel("integration-test-s","integration-test-r",60)],scope="synthetic")
        macro=MacroBinding(w,scope="synthetic",minutes_per_cycle=60)
        session=(sim,res,routes,notices,macro)
        other=None
        p=PhysicalBinding(routes,res,{
            "Tarin":{"holder":"body:tarin","abilities":{
                "TARIN_SECRET_ATTACK":ability(cost={"mana":2})}},
            "Mera":{"holder":"body:mera","abilities":{
                "ward":ability(cost={"stamina":2}),"unknown_defense":ability("unestablished")}},
        },scope="synthetic")
        res.ledger.deposit("body:tarin","mana",6)
        res.ledger.deposit("body:mera","stamina",2)
        try:
            a=sim.roster.get_live_entity("Tarin")
            b=sim.roster.get_live_entity("Mera")
            a.get_act_component()._randomize_choices=False
            b.get_act_component()._randomize_choices=False
            reports=[]
            b.get_act_component()._logging_channel=reports.append
            first=propose_npc_physical_attempt(sim,id="integration-test-attack-a",
                actor="Tarin",target="Mera",allowed=["TARIN_SECRET_ATTACK"],scope="synthetic")
            incoming=execute_npc_physical_proposal(p,first,id=first.id,evidence="fixture:private-attack")
            self.assertEqual(res.ledger.stock("body:tarin","mana"),4)
            self.assertEqual(p.injuries("Mera"),())
            self.assertIsNone(p.response(incoming.id))
            with self.assertRaises(ValueError):
                propose_npc_physical_attempt(sim,id="integration-test-fake-response",
                    actor="Mera",target="Tarin",allowed=["ward"],scope="synthetic",
                    reaction_to="integration-test-nonexistent",cue="Visible pressure.")
            response=propose_npc_physical_attempt(sim,id="integration-test-response-a",
                actor="Mera",target="Tarin",allowed=["ward","unknown_defense"],scope="synthetic",
                reaction_to=incoming.id,cue="VISIBLE_FLASH_912")
            self.assertEqual(response.eligible,("ward",))
            self.assertEqual(response.selected,"ward")
            self.assertTrue(any("VISIBLE_FLASH_912" in str(x) for x in reports))
            self.assertNotIn("TARIN_SECRET_ATTACK",str(reports))
            self.assertNotIn("fixture:private-attack",str(reports))
            self.assertEqual(res.ledger.stock("body:mera","stamina"),2)
            receipt=execute_npc_physical_proposal(p,response,id=response.id,evidence="fixture:ward")
            self.assertEqual(receipt.incoming,incoming.id)
            self.assertEqual(res.ledger.stock("body:mera","stamina"),0)
            self.assertEqual(execute_npc_physical_proposal(p,response,id=response.id,
                evidence="fixture:ward"),receipt)
            with self.assertRaises(ValueError):
                p.respond(incoming=incoming.id,id="integration-test-double-response",actor="Mera",
                    ability=None,controller="world",action="Decline.",cue="Visible flash.",
                    evidence="fixture:second")
            wound=dict(id="integration-test-exchange-wound",attempt=incoming.id,
                description="Reviewed harm",blocks=["ward"],prevents_movement=False,
                evidence="fixture:injury",min_recovery_minutes=60)
            with self.assertRaisesRegex(ValueError,"no confirmed harmful contact"):
                p.record_injury(**wound)
            rule=InteractionRule("integration-test-ward-law","Tarin","TARIN_SECRET_ATTACK",
                "Mera","ward",("frontal_contact","ward_intact"),"blocked","fixture:law")
            self.assertIsNone(p.resolve_interaction(incoming.id,rules=[rule],
                facts={"frontal_contact":"fixture:geometry"},evidence="fixture:incomplete"))
            facts={"frontal_contact":"fixture:geometry","ward_intact":"fixture:ward-condition"}
            with self.assertRaisesRegex(ValueError,"Ambiguous"):
                p.resolve_interaction(incoming.id,rules=[rule,rule],facts=facts,evidence="fixture:ambiguous")
            outcome=p.resolve_interaction(incoming.id,rules=[rule],facts=facts,evidence="fixture:contact")
            self.assertEqual(outcome.result,"blocked")
            self.assertEqual(p.resolve_interaction(incoming.id,rules=[rule],facts=facts,
                evidence="fixture:contact"),outcome)
            with self.assertRaisesRegex(ValueError,"Conflicting"):
                p.review_interaction(incoming.id,result="contact",evidence="fixture:contradiction")
            with self.assertRaisesRegex(ValueError,"no confirmed harmful contact"):
                p.record_injury(**wound)
            with self.assertRaisesRegex(ValueError,"not a reviewed counterattack"):
                p.record_injury(**(wound|{"attempt":receipt.id}))
            # The next attack is not automatically blocked. Mera has exhausted
            # her ward resource; a failed/declined defense does not imply a hit.
            second=p.attempt(id="integration-test-attack-b",actor="Tarin",
                ability="TARIN_SECRET_ATTACK",target="Mera",controller="world",
                action="Attempt technique.",evidence="fixture:second-attack")
            decline=propose_npc_physical_attempt(sim,id="integration-test-response-b",actor="Mera",
                target="Tarin",allowed=["ward"],scope="synthetic",reaction_to=second.id,
                cue="Another visible flash.")
            self.assertEqual(decline.eligible,())
            self.assertIsNone(decline.selected)
            no_response=execute_npc_physical_proposal(p,decline,id=decline.id,
                evidence="fixture:depleted")
            self.assertIsNone(no_response.ability)
            self.assertEqual(res.ledger.stock("body:mera","stamina"),0)
            self.assertIsNone(p.resolve_interaction(second.id,rules=[rule],facts=facts,
                evidence="fixture:no-matching-law"))
            contact_rule=InteractionRule("integration-test-contact-law","Tarin","TARIN_SECRET_ATTACK",
                "Mera",None,("contact_confirmed",),"contact","fixture:local-contact-law")
            contact=p.resolve_interaction(second.id,rules=[contact_rule],
                facts={"contact_confirmed":"fixture:contact-evidence"},evidence="fixture:second-outcome")
            self.assertEqual(contact.result,"contact")
            self.assertEqual(p.injuries("Mera"),())
            injury=p.record_injury(**(wound|{"attempt":second.id}))
            self.assertEqual(p.injuries("Mera"),(injury,))
            self.assertTrue(res.ledger.is_conserved())
            saved=capture(sim,resources=res,routes=routes,notices=notices,macro=macro,
                          scope="synthetic")
            other=restore(json.loads(json.dumps(saved)),factory=factory,scope="synthetic")
            fresh,rs,rr,rn,rm=other
            q=rr.physical
            self.assertEqual(q.response(incoming.id),receipt)
            self.assertEqual(q.outcome(incoming.id),outcome)
            self.assertEqual(q.response(second.id),no_response)
            self.assertEqual(q.outcome(second.id),contact)
            self.assertEqual(q.injuries("Mera"),(injury,))
            self.assertEqual(rs.ledger.stock("body:mera","stamina"),0)
            self.assertEqual(rs.ledger.stock("body:tarin","mana"),2)
            self.assertEqual(fresh.ledger.clock_minutes,w.clock_minutes)
        finally:
            if other: self.close(other)
            self.close(session)

    def test_exact_human_defense_and_decline_are_not_npc_decisions(self):
        session=self.session()
        sim,res,routes,_,_=session
        w=sim.ledger
        p=routes.physical
        try:
            a=p.attempt(id="integration-test-human-incoming",actor="Tarin",ability="strike",
                target=w.player_name,controller="world",action="Strike.",evidence="fixture:attack")
            kw=dict(incoming=a.id,id="integration-test-human-defense",actor=w.player_name,
                    ability="fire",controller="player",action="Use fire defensively.",
                    cue="Visible strike.",evidence="fixture:human-defense")
            with self.assertRaisesRegex(ValueError,"controller mismatch"):
                p.respond(**(kw|{"controller":"world"}))
            with self.assertRaisesRegex(ValueError,"No matching player response"):
                p.respond(**kw)
            p.authorize_player_response(incoming=a.id,id=kw["id"],ability=kw["ability"],action=kw["action"])
            with self.assertRaisesRegex(ValueError,"Pending player"):
                p.snapshot()
            with self.assertRaisesRegex(ValueError,"No matching player response"):
                p.respond(**(kw|{"action":"Different response."}))
            self.assertEqual(res.ledger.stock("body:player","mana"),6)
            p.authorize_player_response(incoming=a.id,id=kw["id"],ability=kw["ability"],action=kw["action"])
            r=p.respond(**kw)
            self.assertEqual(r.ability,"fire")
            self.assertEqual(p.respond(**kw),r)
            self.assertEqual(res.ledger.stock("body:player","mana"),2)
            result=p.review_interaction(a.id,result="avoided",evidence="fixture:human-outcome")
            self.assertEqual(result.result,"avoided")
            b=p.attempt(id="integration-test-human-incoming-b",actor="Tarin",ability="strike",
                target=w.player_name,controller="world",action="Strike.",evidence="fixture:attack-b")
            no=dict(incoming=b.id,id="integration-test-human-decline",actor=w.player_name,
                    ability=None,controller="player",action="I choose not to respond.",
                    cue="Visible strike.",evidence="fixture:human-decline")
            with self.assertRaisesRegex(ValueError,"No matching player response"):
                p.respond(**no)
            p.authorize_player_response(incoming=b.id,id=no["id"],ability=None,action=no["action"])
            self.assertIsNone(p.respond(**no).ability)
            self.assertIsNone(p.outcome(b.id))
            # Pending at this stopped minute is saveable; after time moves
            # an unresolved exchange cannot be silently saved as completed.
            p.snapshot()
            w.advance_clock(1)
            with self.assertRaisesRegex(ValueError,"Unresolved response"):
                p.snapshot()
        finally:
            self.close(session)


    def test_native_equipment_availability_disarm_and_recovery_of_item(self):
        from integrations.adventure_physical import own_physical_report
        session=self.session()
        sim,res,routes,_,_=session
        w=sim.ledger
        p=routes.physical
        try:
            res.ledger.deposit("body:tarin","stamina",3)
            self.assertEqual(p.eligibility("Tarin","shield_parry","world")["reason"],
                             "required_stock_unavailable")
            res.ledger.deposit("body:tarin","equipment:shield",1)
            self.assertEqual(p.eligibility("Tarin","shield_parry","world")["status"],"eligible")
            report=own_physical_report(w,"Tarin")
            self.assertIn('"equipment:shield": 1',report)
            kw=dict(id="integration-test-parry",actor="Tarin",ability="shield_parry",
                    target=w.player_name,controller="world",action="Attempt parry.",
                    evidence="fixture:parry")
            p.attempt(**kw)
            self.assertEqual(res.ledger.stock("body:tarin","equipment:shield"),1)
            self.assertEqual(res.ledger.stock("body:tarin","stamina"),2)
            # Trusted reviewed loss transfers the actual item, not an
            # independent invented 'disarmed' flag in character state.
            res.apply_resolved({"kind":"transfer","source":"body:tarin","target":"ground:river_station",
                "resource":"equipment:shield","amount":1,"evidence":"fixture:reviewed-disarm"})
            self.assertEqual(p.eligibility("Tarin","shield_parry","world")["reason"],
                             "required_stock_unavailable")
            self.assertIn("required_stock_unavailable",own_physical_report(w,"Tarin"))
            with self.assertRaisesRegex(ValueError,"required_stock_unavailable"):
                p.attempt(**(kw|{"id":"integration-test-disarmed-parry"}))
            self.assertEqual(res.ledger.stock("body:tarin","stamina"),2)
            self.assertEqual(res.ledger.stock("ground:river_station","equipment:shield"),1)
            res.apply_resolved({"kind":"transfer","source":"ground:river_station","target":"body:tarin",
                "resource":"equipment:shield","amount":1,"evidence":"fixture:reviewed-retrieval"})
            self.assertEqual(p.eligibility("Tarin","shield_parry","world")["status"],"eligible")
            p.attempt(**(kw|{"id":"integration-test-recovered-parry"}))
            self.assertEqual(res.ledger.stock("body:tarin","stamina"),1)
            self.assertEqual(res.ledger.stock("body:tarin","equipment:shield"),1)
            self.assertTrue(res.ledger.is_conserved())
        finally:
            self.close(session)


    def test_native_trained_reflex_needs_perception_and_eligible_equipment(self):
        session=self.session()
        sim,res,routes,notices,macro=session
        p=routes.physical
        w=sim.ledger
        other=None
        try:
            res.ledger.deposit("body:tarin","stamina",2)
            p.authorize_player(id="integration-test-reflex-incoming",ability="fire",
                               target="Tarin",action="Attempt fire.")
            a=p.attempt(id="integration-test-reflex-incoming",actor=w.player_name,
                ability="fire",target="Tarin",controller="player",action="Attempt fire.",
                evidence="fixture:incoming")
            kw=dict(incoming=a.id,id="integration-test-reflex-response",actor="Tarin",
                    cue_kind="visible_close_swing",cue="An immediate visible motion.",
                    perceived=True,evidence="fixture:perceived-motion")
            # No equipment: no automatic reaction, no fabricated refusal.
            self.assertIsNone(p.react_to_perceived_cue(**kw))
            self.assertIsNone(p.response(a.id))
            self.assertEqual(res.ledger.stock("body:tarin","stamina"),2)
            res.ledger.deposit("body:tarin","equipment:shield",1)
            self.assertIsNone(p.react_to_perceived_cue(**(kw|{"perceived":False})))
            self.assertIsNone(p.react_to_perceived_cue(**(kw|{"cue_kind":"untrained_signal"})))
            self.assertIsNone(p.response(a.id))
            self.assertEqual(res.ledger.stock("body:tarin","stamina"),2)
            with self.assertRaises(ValueError):
                p.react_to_perceived_cue(**(kw|{"actor":w.player_name}))
            with self.assertRaisesRegex(ValueError,"No native reflex dispatch"):
                p.respond(incoming=a.id,id=kw["id"],actor="Tarin",ability="shield_parry",
                    controller="world",action="Trained reflex: shield_parry",cue=kw["cue"],
                    evidence=kw["evidence"],reflex_id="integration-test-trained-parry")
            r=p.react_to_perceived_cue(**kw)
            self.assertEqual(r.reflex_id,"integration-test-trained-parry")
            self.assertEqual(r.ability,"shield_parry")
            self.assertEqual(res.ledger.stock("body:tarin","stamina"),1)
            self.assertEqual(p.react_to_perceived_cue(**kw),r)
            self.assertEqual(res.ledger.stock("body:tarin","stamina"),1)
            self.assertIsNone(p.outcome(a.id))
            self.assertEqual(p.injuries("Tarin"),())
            with self.assertRaisesRegex(ValueError,"Conflicting"):
                p.react_to_perceived_cue(**(kw|{"perceived":False}))
            with self.assertRaisesRegex(ValueError,"Conflicting"):
                p.react_to_perceived_cue(**(kw|{"id":"integration-test-reflex-duplicate"}))
            p.review_interaction(a.id,result="blocked",evidence="fixture:reviewed-contact")
            saved=capture(sim,resources=res,routes=routes,notices=notices,macro=macro,
                          scope="synthetic")
            other=restore(json.loads(json.dumps(saved)),factory=self.factory,scope="synthetic")
            fresh,rs,rr,rn,rm=other
            self.assertEqual(rr.physical.response(a.id),r)
            self.assertEqual(rr.physical.react_to_perceived_cue(**kw),r)
            self.assertEqual(rs.ledger.stock("body:tarin","stamina"),1)
            self.assertEqual(rs.ledger.stock("body:tarin","equipment:shield"),1)
            self.assertTrue(rs.ledger.is_conserved())
        finally:
            if other: self.close(other)
            self.close(session)


    def test_native_physical_witness_observation_is_directed_and_restored_once(self):
        from concordia.components.game_master import make_observation
        from concordia.typing import entity
        from examples.adventure import roster_manager
        session=self.session()
        sim,res,routes,notices,macro=session
        p=routes.physical
        w=sim.ledger
        other=None
        try:
            a=p.attempt(id="integration-test-observed-attempt",actor="Tarin",
                ability="strike",target=w.player_name,controller="world",
                action="Attempt strike.",evidence="fixture:private-attempt")
            kw=dict(incoming=a.id,viewer="Mera",evidence="fixture:recognized-outcome",
                    scope="synthetic")
            with self.assertRaisesRegex(ValueError,"Confirmed physical outcome"):
                p.publish_recognized_outcome(sim,**kw)
            p.authorize_player_response(incoming=a.id,id="integration-test-witness-response",
                ability=None,action="Hold position.")
            p.respond(incoming=a.id,id="integration-test-witness-response",actor=w.player_name,
                ability=None,controller="player",action="Hold position.",cue="Visible movement.",
                evidence="fixture:private-response")
            p.review_interaction(a.id,result="avoided",evidence="fixture:private-outcome")
            with self.assertRaisesRegex(ValueError,"actual outcome boundary"):
                p.publish_recognized_outcome(sim,**(kw|{"viewer":"Oren"}))
            with self.assertRaisesRegex(ValueError,"Unknown observation audience"):
                p.publish_recognized_outcome(sim,**(kw|{"viewer":"all"}))
            receipt=p.publish_recognized_outcome(sim,**kw)
            self.assertEqual(p.publish_recognized_outcome(sim,**kw),receipt)
            with self.assertRaisesRegex(ValueError,"Conflicting witness"):
                p.publish_recognized_outcome(sim,**(kw|{"evidence":"fixture:changed"}))
            queued=sim.observation_queue.get_all()
            self.assertEqual(queued["Mera"].count(receipt.text),1)
            self.assertIn("was avoided",receipt.text)
            self.assertNotIn("strike",receipt.text)
            self.assertNotIn("fixture:",receipt.text)
            for name in ("Tarin","Oren",w.player_name):
                self.assertNotIn(receipt.text,str(queued.get(name,[])))
            saved=capture(sim,resources=res,routes=routes,notices=notices,macro=macro,
                          scope="synthetic")
            other=restore(json.loads(json.dumps(saved)),factory=self.factory,scope="synthetic")
            fresh,rs,rr,rn,rm=other
            q=rr.physical
            self.assertEqual(q.publish_recognized_outcome(fresh,**kw),receipt)
            self.assertEqual(fresh.observation_queue.get_all()["Mera"].count(receipt.text),1)
            observer=fresh.roster.get_live_entity("Mera")
            comp=fresh.game_master.get_component(make_observation.DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY)
            spec=entity.ActionSpec(
                call_to_action=make_observation.DEFAULT_CALL_TO_MAKE_OBSERVATION.format(name="Mera"),
                output_type=entity.OutputType.MAKE_OBSERVATION,tag="diagnostic")
            observation=comp.pre_act(spec)
            self.assertIn(receipt.text,observation)
            observer.observe(observation)
            self.assertIn(receipt.text,str(roster_manager.extract_entity_memories(observer)))
            self.assertNotIn(receipt.text,str(roster_manager.extract_entity_memories(fresh.roster.get_live_entity("Tarin"))))
            self.assertNotIn(receipt.text,str(roster_manager.extract_entity_memories(fresh.player_entity)))
            self.assertEqual(q.publish_recognized_outcome(fresh,**kw),receipt)
            self.assertNotIn(receipt.text,str(fresh.observation_queue.get_all()))
        finally:
            if other: self.close(other)
            self.close(session)


    @unittest.skipUnless(os.getenv("EDWARD_REQUIRE_TERMINAL_NPC")=="1","Dedicated terminal native profile")
    def test_terminal_npc_retains_memory_but_never_reenters_native_roster(self):
        from examples.adventure.world_ledger import NpcTier
        from examples.adventure import roster_manager
        from concordia.components.game_master import interrupt_scheduling
        session=self.session()
        sim,res,routes,notices,macro=session
        p=routes.physical
        w=sim.ledger
        other=None
        notices.close()
        notices=NoticeBinding(w,[Channel("integration-test-s","integration-test-r",60)],
            scope="synthetic",simulation=sim,recipient_entities={"integration-test-r":"Tarin"})
        session=(sim,res,routes,notices,macro)
        try:
            notices.send(sender="integration-test-s",recipient="integration-test-r",
                claim="POSTHUMOUS_PENDING_MESSAGE_981",evidence="fixture:sent-before-death")
            npc=sim.roster.get_live_entity("Tarin")
            npc.observe("FINAL_PRIVATE_MEMORY_179")
            self.assertIn("FINAL_PRIVATE_MEMORY_179",str(roster_manager.extract_entity_memories(npc)))
            sim.observation_queue.add("Tarin","UNSEEN_PENDING_514",())
            p.authorize_player(id="integration-test-terminal-attack",ability="fire",
                               target="Tarin",action="Attempt fire.")
            a=p.attempt(id="integration-test-terminal-attack",actor=w.player_name,
                ability="fire",target="Tarin",controller="player",action="Attempt fire.",
                evidence="fixture:attempt")
            p.respond(incoming=a.id,id="integration-test-terminal-response",actor="Tarin",
                ability=None,controller="world",action="Unable to respond.",
                cue="Visible contact.",evidence="fixture:reviewed-response")
            kw=dict(id="integration-test-terminal-death",incoming=a.id,
                    injury="integration-test-terminal-injury",evidence="fixture:terminal-review",
                    scope="synthetic")
            with self.assertRaisesRegex(ValueError,"confirmed contact and injury"):
                p.record_death(sim,**kw)
            p.review_interaction(a.id,result="contact",evidence="fixture:contact")
            wound=p.record_injury(id=kw["injury"],attempt=a.id,description="Reviewed fatal injury",
                blocks=["strike"],prevents_movement=True,evidence="fixture:injury",min_recovery_minutes=60)
            d=p.record_death(sim,**kw)
            self.assertEqual(p.record_death(sim,**kw),d)
            self.assertEqual(w.get_npc("Tarin").tier,NpcTier.DEAD)
            self.assertIsNotNone(w.get_npc("Tarin").cold_state)
            self.assertIn("FINAL_PRIVATE_MEMORY_179",str(sim.roster.get_state()["archived_memories"]["Tarin"]))
            self.assertNotIn("Tarin",w.all_npcs())
            self.assertIn("Tarin",w.all_npcs(include_deceased=True))
            self.assertNotIn("Tarin",[n.name for n in w.npcs_at_location(d.place)])
            self.assertNotIn("Tarin",[n.name for n in w.npcs_in_tier(NpcTier.COLD)])
            self.assertEqual(sim.topic_obs.access("Tarin"),())
            self.assertFalse(sim.observation_queue.get_all().get("Tarin"))
            self.assertIsNone(sim.roster.rehydrate_from_cold("Tarin"))
            self.assertIsNone(sim.roster.promote_to_hot("Tarin"))
            self.assertIsNone(sim.roster.demote_to_warm("Tarin"))
            with self.assertRaisesRegex(ValueError,"Deceased"):
                w.set_npc_tier("Tarin",NpcTier.HOT)
            with self.assertRaisesRegex(ValueError,"Deceased"):
                sim.roster.spawn_npc(w.get_npc("Tarin"))
            sim.roster.rebalance_tiers()
            self.assertIsNone(sim.roster.get_live_entity("Tarin"))
            self.assertEqual(p.eligibility("Tarin","strike","world")["reason"],"actor_deceased")
            self.assertTrue(p.movement_blocked("Tarin"))
            with self.assertRaisesRegex(ValueError,"actor_deceased"):
                p.attempt(id="integration-test-posthumous-action",actor="Tarin",
                    ability="strike",target=w.player_name,controller="world",action="Strike.",
                    evidence="fixture:invalid")
            with self.assertRaises(ValueError):
                routes._original_move("Tarin","watch_house")
            with self.assertRaises(ValueError):
                w.apply_delta({"advance_minutes":1},acting_entity="Tarin",narrative_event="Invalid.")
            with self.assertRaisesRegex(ValueError,"Deceased NPC cannot recover"):
                p.recover(wound.id,evidence="fixture:invalid")
            self.assertFalse(sim.next_acting_component._can_npc_act("Tarin"))
            self.assertFalse(sim.next_acting_component._can_warm_npc_act("Tarin"))
            # A nearby living witness may receive the visible contact after
            # retirement; the dead actor must not acquire a new observation.
            p.publish_recognized_outcome(sim,incoming=a.id,viewer="Mera",
                evidence="fixture:recognition",scope="synthetic")
            with self.assertRaisesRegex(ValueError,"actual outcome boundary"):
                p.publish_recognized_outcome(sim,incoming=a.id,viewer="Tarin",
                    evidence="fixture:invalid",scope="synthetic")
            saved=capture(sim,resources=res,routes=routes,notices=notices,macro=macro,
                          scope="synthetic")
            other=restore(json.loads(json.dumps(saved)),factory=self.factory,scope="synthetic")
            fresh,rs,rr,rn,rm=other
            q=rr.physical
            self.assertEqual(q.death("Tarin"),d)
            self.assertEqual(fresh.ledger.get_npc("Tarin").tier,NpcTier.DEAD)
            self.assertEqual(fresh.topic_obs.access("Tarin"),())
            fresh.roster.rebalance_tiers()
            self.assertIsNone(fresh.roster.get_live_entity("Tarin"))
            self.assertIn("FINAL_PRIVATE_MEMORY_179",str(fresh.roster.get_state()["archived_memories"]["Tarin"]))
            self.assertEqual(q.record_death(fresh,**kw),d)
            self.assertEqual(rs.ledger.stock("body:player","mana"),2)
            fresh.ledger.advance_clock(60)
            rm.sync()
            self.assertEqual(fresh.ledger.get_npc("Tarin").tier,NpcTier.DEAD)
            self.assertIsNone(fresh.roster.get_live_entity("Tarin"))
            self.assertNotIn("POSTHUMOUS_PENDING_MESSAGE_981",rn.received("integration-test-r"))
            self.assertNotIn("POSTHUMOUS_PENDING_MESSAGE_981",str(fresh.observation_queue.get_all()))
            capture(fresh,resources=rs,routes=rr,notices=rn,macro=rm,scope="synthetic")
        finally:
            if other: self.close(other)
            self.close(session)


    def test_native_training_transformation_and_permanent_anatomical_loss(self):
        session=self.session()
        other=None
        sim,res,routes,notices,macro=session
        p=routes.physical
        w=sim.ledger
        player=w.player_name
        try:
            self.assertEqual(p.eligibility(player,"flight","player")["status"],"needs_resolution")
            flight=ability()|{"source":"fixture:reviewed-transformation",
                              "limits":"Flight without wing or hand movement; no immunity"}
            result=p.review_advancement(id="integration-test-flight-awakening",actor=player,
                ability="flight",profile=flight,basis="transformation",evidence="fixture:transformation")
            self.assertEqual(result["before"]["status"],"conditional")
            self.assertEqual(p.eligibility(player,"flight","player")["status"],"eligible")
            with self.assertRaises(ValueError):
                p.review_advancement(id="integration-test-forbidden-overwrite",actor=player,
                    ability="sword",profile=ability(),basis="transformation",evidence="fixture:not-law")
            attack=p.attempt(id="integration-test-limb-loss-attack",actor="Tarin",ability="strike",
                target=player,controller="world",action="Attempt contact.",evidence="fixture:attack")
            loss=dict(id="integration-test-permanent-limb-loss",attempt=attack.id,
                description="Reviewed permanent loss of left hand",blocks=[],prevents_movement=False,
                evidence="fixture:permanent-consequence",min_recovery_minutes=None,lost_parts=["left_hand"])
            with self.assertRaisesRegex(ValueError,"confirmed harmful contact"):
                p.record_injury(**loss)
            response=p.record_involuntary_no_response(incoming=attack.id,id="integration-test-no-reaction",
                reason="unperceived",evidence="fixture:reviewed-no-opportunity")
            self.assertEqual(response.involuntary_reason,"unperceived")
            p.review_interaction(attack.id,result="contact",evidence="fixture:actual-contact")
            wound=p.record_injury(**loss)
            self.assertEqual(wound.lost_parts,("left_hand",))
            self.assertEqual(p.record_injury(**loss),wound)
            practice=p.attempt(id="integration-test-npc-practice",actor="Tarin",ability="strike",
                target=None,controller="world",action="Practice the existing technique.",evidence="fixture:practice")
            p.authorize_player(id="integration-test-player-practice",ability="flight",target=None,action="Practice flight.")
            player_practice=p.attempt(id="integration-test-player-practice",actor=player,ability="flight",
                target=None,controller="player",action="Practice flight.",evidence="fixture:practice")
            w.advance_clock(60)
            with self.assertRaisesRegex(ValueError,"Permanent loss"):
                p.recover(wound.id,evidence="fixture:ordinary-recovery")
            with self.assertRaisesRegex(ValueError,"Distinct earlier practice"):
                p.review_advancement(id="integration-test-foreign-practice",actor="Tarin",ability="new_skill",
                    profile=ability(),basis="practice",practice=player_practice.id,evidence="fixture:invalid")
            npc_skill=p.review_advancement(id="integration-test-npc-new-skill",actor="Tarin",ability="new_skill",
                profile=ability()|{"source":"fixture:reviewed-npc-learning"},basis="practice",
                practice=practice.id,evidence="fixture:reviewed-training")
            self.assertEqual(p.eligibility("Tarin","new_skill","world")["status"],"eligible")
            p.review_advancement(id="integration-test-left-hand-technique",actor=player,
                ability="left_hand_technique",profile=ability()|{"requires_body":["left_hand"]},
                basis="practice",practice=player_practice.id,evidence="fixture:reviewed-training")
            self.assertEqual(p.eligibility(player,"left_hand_technique","player")["reason"],"missing_required_body_part")
            p.review_advancement(id="integration-test-alternative-technique",actor=player,
                ability="right_hand_technique",profile=ability()|{"requires_body":["right_hand"]},
                basis="breakthrough",evidence="fixture:reviewed-adaptation")
            self.assertEqual(p.eligibility(player,"right_hand_technique","player")["status"],"eligible")
            macro.sync()
            saved=capture(sim,resources=res,routes=routes,notices=notices,macro=macro,scope="synthetic")
            other=restore(json.loads(json.dumps(saved)),factory=self.factory,scope="synthetic")
            fresh,rs,rr,rn,rm=other
            q=rr.physical
            self.assertEqual(q.injuries(player),(wound,))
            self.assertEqual(q.eligibility(player,"left_hand_technique","player")["reason"],"missing_required_body_part")
            self.assertEqual(q.eligibility(player,"right_hand_technique","player")["status"],"eligible")
            self.assertEqual(q.eligibility("Tarin","new_skill","world")["status"],"eligible")
            self.assertEqual(q.review_advancement(id=npc_skill["id"],actor="Tarin",ability="new_skill",
                profile=npc_skill["after"],basis="practice",practice=practice.id,
                evidence=npc_skill["evidence"]),npc_skill)
            self.assertEqual(q.response(attack.id),response)
        finally:
            if other: self.close(other)
            self.close(session)

    @unittest.skipUnless(os.getenv("EDWARD_REQUIRE_TERMINAL_NPC")=="1","Dedicated terminal native profile")
    def test_native_player_can_die_without_voluntary_choice_and_world_survives(self):
        session=self.session()
        other=None
        sim,res,routes,notices,macro=session
        p=routes.physical
        w=sim.ledger
        actor=w.player_name
        notices.close()
        notices=NoticeBinding(w,[Channel("integration-test-s","integration-test-r",60)],
            scope="synthetic",simulation=sim,recipient_entities={"integration-test-r":actor})
        session=(sim,res,routes,notices,macro)
        try:
            notices.send(sender="integration-test-s",recipient="integration-test-r",
                claim="UNDELIVERED_AFTER_PLAYER_DEATH",evidence="fixture:sent-before-death")
            sim.observation_queue.add(actor,"UNSEEN_PENDING_PLAYER_NOTICE",())
            p.review_advancement(id="integration-test-divine-like-transformation",actor=actor,
                ability="flight",profile=ability()|{"limits":"Power does not guarantee survival"},
                basis="transformation",evidence="fixture:reviewed")
            a=p.attempt(id="integration-test-fatal-player-contact",actor="Tarin",ability="strike",
                target=actor,controller="world",action="Attempt contact.",evidence="fixture:attempt")
            p.record_involuntary_no_response(incoming=a.id,id="integration-test-fatal-no-response",
                reason="physically_unable",evidence="fixture:reviewed-incapacity")
            p.review_interaction(a.id,result="contact",evidence="fixture:contact")
            i=p.record_injury(id="integration-test-fatal-player-wound",attempt=a.id,description="Reviewed fatal injury",
                blocks=["walk"],prevents_movement=True,evidence="fixture:injury",min_recovery_minutes=None)
            kw=dict(id="integration-test-player-death",incoming=a.id,injury=i.id,
                evidence="fixture:terminal-review",scope="synthetic")
            d=p.record_death(sim,**kw)
            self.assertEqual(p.record_death(sim,**kw),d)
            self.assertFalse(w.story.ended)
            self.assertEqual(p.eligibility(actor,"flight","player")["reason"],"actor_deceased")
            self.assertTrue(p.movement_blocked(actor))
            self.assertEqual(sim.topic_obs.access(actor),())
            self.assertFalse(sim.observation_queue.get_all().get(actor))
            with self.assertRaisesRegex(ValueError,"Deceased player"):
                w.record_player_action("Invent a posthumous action.")
            with self.assertRaisesRegex(ValueError,"Deceased player"):
                w.apply_delta({"advance_minutes":1},acting_entity=actor,narrative_event="Invalid.")
            with self.assertRaisesRegex(ValueError,"successor control"):
                sim.play(max_steps=1,verbose=False)
            with self.assertRaises(ValueError):
                p.recover(i.id,evidence="fixture:invalid")
            before=w.clock_minutes
            w.set_world_fact("fixture:survives","yes")
            w.advance_clock(60)
            macro.sync()
            self.assertGreater(w.clock_minutes,before)
            self.assertFalse(w.story.ended)
            self.assertNotIn("UNDELIVERED_AFTER_PLAYER_DEATH",notices.received("integration-test-r"))
            self.assertEqual(p.eligibility("Tarin","strike","world")["status"],"eligible")
            saved=capture(sim,resources=res,routes=routes,notices=notices,macro=macro,scope="synthetic")
            other=restore(json.loads(json.dumps(saved)),factory=self.factory,scope="synthetic")
            fresh,rs,rr,rn,rm=other
            self.assertEqual(rr.physical.death(actor),d)
            self.assertFalse(fresh.ledger.story.ended)
            self.assertEqual(fresh.ledger.to_dict()["world_facts"]["fixture:survives"],"yes")
            self.assertEqual(fresh.topic_obs.access(actor),())
            fresh.roster.rebalance_tiers()
            self.assertEqual(fresh.topic_obs.access(actor),())
            with self.assertRaisesRegex(ValueError,"successor control"):
                fresh.play(max_steps=1,verbose=False)
            self.assertEqual(rr.physical.eligibility("Tarin","strike","world")["status"],"eligible")
            self.assertIsNone(rr.physical.death("Tarin"))
            self.assertTrue(rs.ledger.is_conserved())
        finally:
            if other: self.close(other)
            self.close(session)

    @unittest.skipUnless(os.getenv("EDWARD_REQUIRE_TERMINAL_NPC")=="1","Dedicated terminal native profile")
    def test_native_noncombat_condition_and_fatal_illness_for_either_controller(self):
        session=self.session()
        other=None
        sim,res,routes,notices,macro=session
        p=routes.physical
        w=sim.ledger
        actor=w.player_name
        try:
            conditions=[]
            for name in (actor,"Tarin"):
                c=p.record_condition(id="integration-test-illness-"+("player" if name==actor else "npc"),
                    actor=name,kind="illness",origin="fixture:established-infection",
                    description="Reviewed serious illness",blocks=["walk"] if name==actor else ["strike"],
                    prevents_movement=True,evidence="fixture:diagnosed",min_recovery_minutes=60)
                self.assertIsNone(c.attempt)
                self.assertTrue(p.movement_blocked(name))
                conditions.append(c)
            w.advance_clock(20)
            macro.sync()
            saved=capture(sim,resources=res,routes=routes,notices=notices,macro=macro,scope="synthetic")
            other=restore(json.loads(json.dumps(saved)),factory=self.factory,scope="synthetic")
            fresh,rs,rr,rn,rm=other
            q=rr.physical
            for condition in conditions:
                self.assertEqual(q.injuries(condition.actor),(condition,))
                with self.assertRaises(ValueError):
                    q.recover(condition.id,evidence="fixture:premature")
                d=q.record_condition_death(fresh,id=condition.id+"-terminal",condition=condition.id,
                    evidence="fixture:reviewed-fatal-progression",scope="synthetic")
                self.assertIsNone(d.incoming)
                self.assertEqual(d.actor,condition.actor)
                self.assertEqual(q.record_condition_death(fresh,id=d.id,condition=condition.id,
                    evidence=d.evidence,scope="synthetic"),d)
            self.assertFalse(fresh.ledger.story.ended)
            self.assertIsNotNone(fresh.ledger.get_npc("Mera"))
            self.assertNotIn("Tarin",fresh.ledger.all_npcs())
            self.assertIn("Tarin",fresh.ledger.all_npcs(include_deceased=True))
            capture(fresh,resources=rs,routes=rr,notices=rn,macro=rm,scope="synthetic")
        finally:
            if other: self.close(other)
            self.close(session)
