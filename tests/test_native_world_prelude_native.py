"""Pinned original Concordia: remote actor acts before (not instead of) Ed."""
import copy
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_NATIVE_REMOTE")=="1",
                     "Requires pinned real Concordia Adventure fixture")
class NativeReviewedWorldPreludeTests(unittest.TestCase):
    def test_story_prelude_executes_real_eligible_warm_actor_on_native_checkpoint(self):
        from unittest.mock import patch
        from examples.adventure.world_ledger import NpcTier
        from scripts.native_session_rehearsal import initial,snapshot,close
        from scripts.native_turn import complete_remote_story_step
        from integrations.adventure_world_initiative import opportunities
        from integrations.adventure_turn_review import stage_autonomous
        session=initial([])
        try:
            sim=session[0];w=sim.ledger
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            # The opening can contain a more urgent local cue. Select an
            # actually eligible remote opportunity for this branch test;
            # the untouched ranking is independently tested in its suite.
            offered=opportunities(sim,scope="synthetic",limit=3)
            remote=[o for o in offered if o["kind"]=="remote_initiative" and o["actor"]=="Oren"]
            self.assertEqual(len(remote),1)
            base=snapshot(session);retained=copy.deepcopy(base)
            rumors=copy.deepcopy(w.get_rumors())
            local=copy.deepcopy(w.get_location(w.player_location_id).to_dict())
            with patch("integrations.adventure_world_initiative.opportunities",return_value=remote):
                self.assertTrue(complete_remote_story_step(session,base_world=base,profile={"mode":"fixture"}))
            after=snapshot(session)
            candidate=stage_autonomous(after,base=base,scope="synthetic")["packet"]
            self.assertGreater(candidate["minute"],base["packet"]["minute"])
            self.assertEqual([],candidate["entries"])
            self.assertEqual(base,retained)
            self.assertEqual(0,sim.player_steps_completed)
            self.assertEqual(rumors,w.get_rumors())
            self.assertEqual(local,w.get_location(w.player_location_id).to_dict())
        finally:
            close(session)

    def test_story_background_causal_chain_survives_reload_and_can_be_refused(self):
        import json
        from unittest.mock import patch
        from examples.adventure.story_state import Storylet
        from examples.adventure.world_ledger import NpcTier
        from examples.adventure.runner import RichLocalMockModel
        from scripts.native_session_rehearsal import initial,factory,snapshot,close
        from scripts.native_turn import complete_remote_story_step
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_world_initiative import opportunities
        from integrations.adventure_turn_review import stage_autonomous
        class ChoiceModel(RichLocalMockModel):
            choice="DEFER NOW"
            def sample_text(self,prompt,**kwargs):
                if "Available local opportunities:" in prompt and "diagnostic_chain_" in prompt:
                    return self.choice
                return super().sample_text(prompt,**kwargs)
        model=ChoiceModel()
        session=initial([],model=model);reopened=None
        key="edward.offscreen.diagnostic_chain"
        def remote_step(active):
            sim=active[0]
            options=opportunities(sim,scope="synthetic",limit=3)
            remote=[o for o in options if o["kind"]=="remote_initiative" and o["actor"]=="Oren"]
            self.assertEqual(len(remote),1)
            base=snapshot(active)
            with patch("integrations.adventure_world_initiative.opportunities",return_value=remote):
                self.assertTrue(complete_remote_story_step(active,base_world=base,profile={"mode":"fixture"}))
            result=snapshot(active)
            self.assertEqual([],stage_autonomous(result,base=base,scope="synthetic")["packet"]["entries"])
            return result
        try:
            sim,_,routes,_,_=session;w=sim.ledger
            routes.set_open("watch_house","storehouse",False)
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            loc=w.get_npc("Oren").location_id
            w.set_world_fact(key,"open")
            for name,before,after in (("prepare","open","prepared"),("commit","prepared","PRIVATE_CHAIN_COMPLETED")):
                beat=Storylet(id="diagnostic_chain_"+name,trigger="warm",once=True,
                    tags=["edward-offscreen"],beat="Choose whether to advance the local supply obligation.",
                    preconditions=[{"npc_present":"Oren"},{"location_is":loc},{"fact_is":[key,before]}],
                    effects=[{"set_fact":[key,after]}])
                w.story.storylets[beat.id]=beat
            remote_step(session)
            self.assertEqual("open",w.to_dict()["world_facts"][key])
            self.assertFalse(w.story.fired.get("diagnostic_chain_prepare",0))
            self.assertFalse(w.story.fired.get("diagnostic_chain_commit",0))
            model.choice="EXECUTE diagnostic_chain_prepare"
            saved=remote_step(session)
            self.assertEqual("prepared",w.to_dict()["world_facts"][key])
            self.assertEqual(1,w.story.fired["diagnostic_chain_prepare"])
            self.assertFalse(w.story.fired.get("diagnostic_chain_commit",0))
            reopened=restore(copy.deepcopy(saved),factory=lambda:factory([],model=model),scope="synthetic")
            game=reopened[0];fresh=game.ledger
            self.assertEqual("prepared",fresh.to_dict()["world_facts"][key])
            model.choice="EXECUTE diagnostic_chain_commit"
            remote_step(reopened)
            self.assertEqual("PRIVATE_CHAIN_COMPLETED",fresh.to_dict()["world_facts"][key])
            self.assertEqual(1,fresh.story.fired["diagnostic_chain_commit"])
            completed=[json.loads(e["text"])["beat"] for e in fresh.get_narrative_log()
                       if e["kind"]=="offscreen_resolution" and e["actor"]=="Oren"]
            self.assertEqual(["diagnostic_chain_prepare","diagnostic_chain_commit"],completed)
            self.assertNotIn("PRIVATE_CHAIN_COMPLETED",str(fresh.get_rumors()))
            self.assertEqual(0,game.player_steps_completed)
        finally:
            if reopened is not None:close(reopened)
            close(session)

    def test_offscreen_battle_accounts_for_both_sides_after_native_choice(self):
        import json
        from examples.adventure.story_state import Storylet
        from examples.adventure.world_ledger import NpcTier
        from examples.adventure.runner import RichLocalMockModel
        from scripts.native_session_rehearsal import initial,factory,snapshot,close
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_turn_review import advance_world_step,stage_autonomous
        class ChoiceModel(RichLocalMockModel):
            choice="DEFER NOW"
            def sample_text(self,prompt,**kwargs):
                if "Available local opportunities:" in prompt and "diagnostic_clash" in prompt:
                    return self.choice
                return super().sample_text(prompt,**kwargs)
        model=ChoiceModel();session=initial([],model=model,diplomacy_fixture=True);fresh=None;arrived=None
        try:
            sim,res,routes,_,_=session;w=sim.ledger
            routes.set_open("watch_house","storehouse",False)
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            loc=w.get_npc("Oren").location_id
            key="edward.offscreen.diagnostic_clash"
            w.set_world_fact(key,"unresolved")
            sides=[{"formation":"river_guard","faction":"ferrymen","losses":{"wounded":3},"spent":{"equipment":2},"morale":"strained"},
                   {"formation":"watch_patrol","faction":"watch","losses":{"wounded":5},"spent":{"equipment":4},"morale":"shaken"}]
            for side in sides:
                name,fac=side["formation"],side["faction"]
                asset="formation_"+name
                w.story.factions[fac].assets.append(asset)
                w.set_world_fact("edward.military.formation."+name,fac+":"+loc)
                holder="site:"+loc+":"+asset
                res.ledger.deposit(holder,"personnel_fit",20)
                res.ledger.deposit(holder,"equipment",10)
                res.ledger.deposit(holder,"food",3)
            w.set_world_fact("edward.military.commander.river_guard","Oren")
            beat=Storylet(id="diagnostic_clash",trigger="warm",once=True,
                tags=["edward-offscreen","edward-battle"],beat="Choose whether to commit the established local clash.",
                preconditions=[{"npc_present":"Oren"},{"location_is":loc},{"fact_is":[key,"unresolved"]}],
                effects=[{"set_fact":[key,"resolved"]},{"edward_battle":sides}])
            w.story.storylets[beat.id]=beat
            advance_world_step(sim,actor="Oren",scope="synthetic")
            self.assertEqual("unresolved",w.to_dict()["world_facts"][key])
            base=snapshot(session);model.choice="EXECUTE diagnostic_clash"
            advance_world_step(sim,actor="Oren",scope="synthetic")
            from integrations.adventure_emotions import SALIENT_TAG
            observed=str(sim.observation_queue.get_all().get("Oren",[]))
            self.assertIn(SALIENT_TAG+" own completed fictional military operation",observed)
            self.assertIn("river_guard",observed)
            self.assertNotIn("watch_patrol",observed)
            self.assertNotIn(SALIENT_TAG+" own completed fictional military operation",
                str(sim.observation_queue.get_all().get("Tarin",[])))
            saved=snapshot(session)
            self.assertEqual([],stage_autonomous(saved,base=base,scope="synthetic")["packet"]["entries"])
            self.assertEqual("resolved",w.to_dict()["world_facts"][key])
            self.assertEqual(0,sim.player_steps_completed)
            self.assertEqual(2,len([e for e in w.get_narrative_log() if e["kind"]=="military_review"]))
            fresh=restore(copy.deepcopy(saved),factory=lambda:factory([],model=model,diplomacy_fixture=True),scope="synthetic")
            for side in sides:
                holder="site:"+loc+":formation_"+side["formation"]
                stock=fresh[1].ledger
                self.assertEqual(20-side["losses"]["wounded"],stock.stock(holder,"personnel_fit"))
                self.assertEqual(side["losses"]["wounded"],stock.stock(holder,"personnel_wounded"))
                self.assertEqual(10-side["spent"]["equipment"],stock.stock(holder,"equipment"))
            self.assertTrue(fresh[1].ledger.is_conserved())
            from integrations.adventure_military import battle_available,formation_report
            fw=fresh[0].ledger
            facts=fw.to_dict()["world_facts"]
            for side in sides:
                morale=json.loads(facts["edward.military.condition."+side["formation"]])
                self.assertEqual(side["morale"],morale["morale"])
                receipt=next(json.loads(e["text"]) for e in fw.get_narrative_log()
                    if e["kind"]=="military_review" and e["actor"]==side["formation"])
                from core.turns import digest
                self.assertEqual(digest(receipt),morale["receipt_hash"])
                self.assertEqual(side["morale"],formation_report(receipt)["morale"])
            follow=copy.deepcopy(sides)
            follow[0]["requires_morale"]=["steady"]
            self.assertFalse(battle_available(fw,follow,actor="Oren",location=loc))
            follow[0]["requires_morale"]=["strained"]
            follow[1]["requires_morale"]=["shaken"]
            self.assertTrue(battle_available(fw,follow,actor="Oren",location=loc))
            self.assertNotIn("diagnostic_clash",str(fw.get_rumors()))
            # The next decision is an actual recovery event, not an
            # automatic reset or a new independently simulated army.
            from integrations.adventure_military import readiness_available
            depot="field_depot"
            fw.story.factions["ferrymen"].assets.append(depot)
            stock=fresh[1].ledger
            for resource,amount in (("food",5),("medicine",4),("equipment",3)):
                stock.deposit("site:"+loc+":"+depot,resource,amount)
            recovery={"formation":"river_guard","faction":"ferrymen","recovered":2,
                "care_spent":{"food":2,"medicine":2},"supply_asset":depot,
                "replenished":{"food":2,"medicine":2,"equipment":1},"morale":"rallying"}
            self.assertFalse(readiness_available(fw,recovery,actor="Oren",location=loc))
            from integrations.adventure_military import authored_report_receipt
            report_key="edward.offscreen.diagnostic_clash_report"
            fw.set_world_fact(report_key,"pending")
            report={"formation":"river_guard","battle":"diagnostic_clash",
                "sender":"integration-test-session-s","recipient":"integration-test-session-r"}
            self.assertIsNotNone(authored_report_receipt(fw,report,actor="Oren",location=loc))
            self.assertIsNone(authored_report_receipt(fw,report|{"formation":"watch_patrol"},actor="Oren",location=loc))
            send=Storylet(id="diagnostic_clash_report",trigger="warm",once=True,
                tags=["edward-offscreen","edward-report"],beat="Send your own historical battle account.",
                preconditions=[{"npc_present":"Oren"},{"location_is":loc},{"fact_is":[key,"resolved"]},{"fact_is":[report_key,"pending"]}],
                effects=[{"set_fact":[report_key,"sent"]},{"edward_report":report}])
            fw.story.storylets[send.id]=send
            model.choice="EXECUTE diagnostic_clash_report"
            advance_world_step(fresh[0],actor="Oren",scope="synthetic")
            self.assertEqual("sent",fw.to_dict()["world_facts"][report_key])
            self.assertIsNone(authored_report_receipt(fw,report,actor="Oren",location=loc))
            self.assertNotIn("historical_formation_report",fresh[3].received(report["recipient"]))
            advance_world_step(fresh[0],minutes=60,scope="synthetic")
            delivered=fresh[3].received(report["recipient"])
            self.assertIn("historical_formation_report",delivered)
            self.assertIn("river_guard",delivered)
            self.assertIn("strained",delivered)
            self.assertNotIn("watch_patrol",delivered)
            self.assertTrue(readiness_available(fw,recovery,actor="Oren",location=loc))
            recover=Storylet(id="diagnostic_clash_recover",trigger="warm",once=True,
                tags=["edward-offscreen","edward-readiness"],beat="Use the local supplies and completed treatment to recover the formation.",
                preconditions=[{"npc_present":"Oren"},{"location_is":loc},{"fact_is":[key,"resolved"]}],
                effects=[{"set_fact":[key,"recovered"]},{"edward_readiness":recovery}])
            fw.story.storylets[recover.id]=recover
            model.choice="EXECUTE diagnostic_clash_recover"
            advance_world_step(fresh[0],actor="Oren",scope="synthetic")
            self.assertEqual("recovered",fw.to_dict()["world_facts"][key])
            holder="site:"+loc+":formation_river_guard"
            self.assertEqual(19,stock.stock(holder,"personnel_fit"))
            self.assertEqual(1,stock.stock(holder,"personnel_wounded"))
            self.assertEqual(9,stock.stock(holder,"equipment"))
            self.assertEqual(3,stock.stock("site:"+loc+":"+depot,"food"))
            self.assertEqual(2,stock.stock("site:"+loc+":"+depot,"medicine"))
            self.assertEqual("rallying",json.loads(fw.to_dict()["world_facts"]["edward.military.condition.river_guard"])["morale"])
            self.assertTrue(stock.is_conserved())
            self.assertEqual(0,fresh[0].player_steps_completed)
            # Actual withdrawal/redeployment uses the existing native route
            # and transport holder rather than teleporting the formation.
            from integrations.adventure_formation_travel import (departure_available,complete_due_offscreen_arrival)
            destination="storehouse"
            order={"formation":"river_guard","faction":"ferrymen","destination":destination,"provisions":{"food":2}}
            self.assertFalse(departure_available(fw,order,actor="Oren",location=loc))
            fresh[2].set_open(loc,destination,True)
            self.assertTrue(departure_available(fw,order,actor="Oren",location=loc))
            move=Storylet(id="diagnostic_clash_depart",trigger="warm",once=True,
                tags=["edward-offscreen","edward-departure"],beat="Redeploy the formation to the storehouse.",
                preconditions=[{"npc_present":"Oren"},{"location_is":loc},{"fact_is":[key,"recovered"]}],
                effects=[{"set_fact":[key,"departed"]},{"edward_departure":order}])
            fw.story.storylets[move.id]=move
            model.choice="EXECUTE diagnostic_clash_depart"
            advance_world_step(fresh[0],actor="Oren",scope="synthetic")
            self.assertEqual("departed",fw.to_dict()["world_facts"][key])
            trip=json.loads(fw.to_dict()["world_facts"]["edward.military.travel.river_guard"])
            self.assertEqual("traveling",trip["status"])
            self.assertFalse(stock.holdings(holder))
            self.assertEqual(19,stock.stock("formation-transit:river_guard","personnel_fit"))
            self.assertEqual(1,stock.stock("formation-transit:river_guard","food"))
            self.assertFalse(complete_due_offscreen_arrival(fresh))
            arrived=restore(snapshot(fresh),factory=lambda:factory([],model=model,diplomacy_fixture=True),scope="synthetic")
            advance_world_step(arrived[0],minutes=trip["due"]-fw.clock_minutes,scope="synthetic")
            self.assertTrue(complete_due_offscreen_arrival(arrived))
            self.assertEqual(19,arrived[1].ledger.stock("site:storehouse:formation_river_guard","personnel_fit"))
            self.assertFalse(arrived[1].ledger.holdings("formation-transit:river_guard"))
            self.assertTrue(arrived[1].ledger.is_conserved())
            self.assertEqual(0,arrived[0].player_steps_completed)

        finally:
            if arrived:close(arrived)
            if fresh:close(fresh)
            close(session)

    def test_real_warm_npc_world_step_precedes_next_explicit_human_turn(self):
        from examples.adventure.world_ledger import NpcTier
        from scripts.native_session_rehearsal import initial,factory,snapshot,close
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_agenda import discover,stage
        from integrations.adventure_turn_review import approve_autonomous
        from integrations.adventure_talemate_checkpoint import (
            native_journal,match_journal_extension)
        parent=initial([])
        subsequent=None
        try:
            sim=parent[0]
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            base=snapshot(parent)
            original_ledger=copy.deepcopy(sim.ledger.to_dict())
            agenda=discover(base,boundary="continue_world",scope="synthetic")
            matched=[x for x in agenda["packet"]["options"]
                     if x["kind"]=="remote_initiative" and x["args"]["actor"]=="Oren"]
            self.assertEqual(1,len(matched))
            proposal=stage(base,agenda,choice=matched[0]["id"],
                reviewer="Independent native remote world controller",
                scope="synthetic")
            result=proposal["packet"]["result"]
            self.assertEqual(0,result["step"]["human_steps"])
            self.assertEqual("Oren",result["step"]["actor"])
            auto=result["candidate"]
            self.assertEqual([],auto["packet"]["entries"])
            remote_world=auto["packet"]["world"]
            receipt=approve_autonomous(auto,base=base,
                world_hash=remote_world["sha256"],
                reviewed_hashes={},boundary="continue_world",
                evidence="Native remote actor operated on a private fork, no direct Ed observations.",
                scope="synthetic")
            self.assertEqual([],receipt["packet"]["visible"])
            # Native Deep Time increments its diagnostic checkpoint_counter
            # merely when snapshotting; compare original GAME state instead.
            self.assertEqual(original_ledger,sim.ledger.to_dict())
            self.assertEqual(0,sim.player_steps_completed)
            # The next REAL human action is the first player action after
            # this offscreen state, without a fabricated wait instruction.
            action="Inspect the ferry gate."
            choices=[action]
            subsequent=restore(copy.deepcopy(remote_world),
                                factory=lambda:factory(choices),scope="synthetic")
            game=subsequent[0]
            before=game.player_steps_completed
            game.play(max_steps=before+1,verbose=False)
            self.assertEqual([],choices)
            self.assertEqual(before+1,game.player_steps_completed)
            after=snapshot(subsequent)
            old,old_log=native_journal(remote_world)
            new,new_log=native_journal(after)
            ext=match_journal_extension(old_log,new_log)
            actions=[e for e in ext if e["kind"]=="player_action"]
            self.assertEqual(1,len(actions))
            self.assertEqual(action,actions[0]["text"])
            self.assertEqual(old["player"],actions[0]["actor"])
            self.assertGreaterEqual(new["minute"],old["minute"])
            self.assertFalse(any(e["kind"]=="player_action" for e in
                                 match_journal_extension(
                                   native_journal(base)[1],
                                   native_journal(remote_world)[1])))
        finally:
            if subsequent is not None:
                close(subsequent)
            close(parent)


if __name__=="__main__":
    unittest.main()
