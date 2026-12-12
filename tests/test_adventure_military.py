"""Native aggregate consequences without a second military simulator."""
import importlib.util
import os
import unittest
from core.turns import digest

@unittest.skipUnless(os.getenv("EDWARD_REQUIRE_SCHEDULED_JOURNEYS")=="1"
    and importlib.util.find_spec("concordia") is not None,"Dedicated patched native CI")
class MilitaryTests(unittest.TestCase):
    def test_reviewed_formation_losses_conserve_personnel_and_persist(self):
        from scripts.native_session_rehearsal import initial,snapshot,close,factory
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_talemate_scene import _entry
        from integrations.adventure_military import stage_aftermath,stage_aftermath_report,stage_commander_initiative
        from integrations.engine_capabilities import request,resolve,stage_selected_aftermath
        from integrations.adventure_turn_review import approve_autonomous
        from integrations.adventure_talemate_knowledge import export_received_report
        s=initial([])
        other=None
        try:
            sim,res,_,_,_=s
            w=sim.ledger
            loc=w.player_location_id
            fac="ferrymen"
            name="watch_reserve"
            asset="formation_"+name
            w.story.factions[fac].assets.append(asset)
            w.set_world_fact("edward.military.formation."+name,fac+":"+loc)
            w.set_world_fact("edward.military.commander."+name,"Tarin")
            holder="site:"+loc+":"+asset
            for key,amount in (("personnel_fit",100),("food",50),("medicine",10)):
                res.ledger.deposit(holder,key,amount,reason="fixture:authored aggregate roster")
            event=w.append_narrative_entry(kind="scene_resolution",actor=w.player_name,
                text="Reviewed fictional aftermath: the reserve has casualties and exhausted provisions.",
                location_id=loc)
            base=snapshot(s)
            kw=dict(source_id=event["id"],source_hash=digest(_entry(event)),formation=name,
                faction=fac,losses={"wounded":12,"missing":3,"dead":5},spent={"food":20,"medicine":2},
                reviewer="fixture:aggregate outcome excludes named characters",scope="synthetic")
            for bad in (kw|{"source_hash":"wrong"},kw|{"losses":{"dead":101}},
                        kw|{"spent":{"food":51}},kw|{"faction":"unknown"},
                        kw|{"losses":{"fit":1}},kw|{"scope":"canonical"}):
                with self.assertRaises(ValueError):
                    stage_aftermath(base,**bad)
            brief=request("military_aftermath",scope="synthetic")
            sel=resolve(brief,{"request_hash":brief["hash"],"choice":"military-aftermath",
                "reason":"Use the existing reviewed fictional formation accounting."})
            result=stage_selected_aftermath(brief,sel,base=base,world_hash=base["sha256"],**kw)["packet"]
            self.assertFalse(result["publication_allowed"])
            self.assertEqual(result["receipt"]["after"],{"fit":80,"wounded":12,"missing":3,"dead":5})
            self.assertEqual(res.ledger.stock(holder,"personnel_fit"),100)
            self.assertEqual(res.ledger.stock(holder,"food"),50)
            self.assertEqual(base["packet"]["physical"],result["world"]["packet"]["physical"])
            self.assertEqual(base["packet"]["minute"],result["world"]["packet"]["minute"])
            other=restore(result["world"],factory=lambda:factory([]),scope="synthetic")
            self.assertEqual(other[1].ledger.stock(holder,"personnel_fit"),80)
            self.assertEqual(other[1].ledger.stock(holder,"personnel_dead"),5)
            self.assertEqual(other[1].ledger.stock(holder,"food"),30)
            self.assertEqual(other[1].ledger.stock(holder,"medicine"),8)
            self.assertTrue(other[1].ledger.is_conserved())
            with self.assertRaisesRegex(ValueError,"already accounted"):
                stage_aftermath(result["world"],**kw)
            self.assertFalse(any("historical_formation_report" in str(v) for v in other[0].observation_queue.get_all().values()))
            report_kw=dict(receipt_hash=digest(result["receipt"]),sender="integration-test-session-s",
                recipient="integration-test-session-r",authorized_sender="integration-test-session-s",
                minutes=30,boundary="continue_world",scope="synthetic")
            with self.assertRaises(ValueError):
                stage_aftermath_report(result["world"],**(report_kw|{"authorized_sender":"invalid"}))
            report=stage_aftermath_report(result["world"],**report_kw)["packet"]
            self.assertEqual(report["step"]["human_steps"],0)
            candidate=report["candidate"]
            p=candidate["packet"]
            approved=approve_autonomous(candidate,base=result["world"],world_hash=p["world"]["sha256"],
                reviewed_hashes={},boundary="continue_world",evidence="fixture:directed historical report",
                scope="synthetic")
            self.assertEqual(approved["packet"]["visible"],[])
            cmd=dict(formation=name,recipient=report_kw["recipient"],message_id=report["dispatch_id"],
                run_id="integration-test-formation",boundary="continue_world",scope="synthetic")
            with self.assertRaises(ValueError):
                stage_commander_initiative(result["world"],**cmd)
            with self.assertRaises(ValueError):
                stage_commander_initiative(p["world"],**(cmd|{"formation":"another_formation"}))
            from integrations.adventure_agenda import discover,stage
            before_agenda=discover(result["world"],boundary="continue_world",scope="synthetic")
            self.assertFalse(any(o["kind"]=="commander_initiative" for o in before_agenda["packet"]["options"]))
            agenda=discover(p["world"],boundary="continue_world",scope="synthetic")
            choices=[o for o in agenda["packet"]["options"] if o["kind"]=="commander_initiative"]
            self.assertEqual(len(choices),1)
            picked=stage(p["world"],agenda,choice=choices[0]["id"],
                reviewer="fixture: world-only initiative",scope="synthetic")["packet"]
            command=picked["result"]["packet"]
            self.assertEqual(command["actor"],"Tarin")
            self.assertEqual(command["step"]["human_steps"],0)
            self.assertFalse(command["publication_allowed"])
            self.assertEqual(command["report_hash"],digest(result["receipt"]))
            command_world=command["candidate"]["packet"]["world"]
            from examples.adventure import roster_manager
            from integrations.adventure_emotions import SALIENT_TAG
            command_session=restore(command_world,factory=lambda:factory([]),scope="synthetic")
            try:
                own=str(roster_manager.extract_entity_memories(command_session[0].roster.get_live_entity("Tarin")))
                other_mem=str(roster_manager.extract_entity_memories(command_session[0].roster.get_live_entity("Mera")))
                self.assertIn(SALIENT_TAG+" received report",own)
                self.assertIn("not personally witnessed",own)
                self.assertNotIn(SALIENT_TAG+" received report",other_mem)
            finally:
                close(command_session)
            with self.assertRaisesRegex(ValueError,"already considered"):
                stage_commander_initiative(command_world,**cmd)
            received=restore(p["world"],factory=lambda:factory([]),scope="synthetic")
            try:
                packet=export_received_report(received[3],run_id="integration-test-formation",recipient=report_kw["recipient"],
                    message_id=report["dispatch_id"],scope="synthetic")["packet"]
                self.assertEqual(packet["actor"],"Tarin")
                self.assertIn("historical_formation_report",packet["report"]["claim"])
                self.assertNotIn("fixture:aggregate outcome",packet["report"]["claim"])
                self.assertIn("historical_formation_report",str(received[0].observation_queue.get_all().get("Tarin",[])))
                self.assertNotIn("historical_formation_report",str(received[0].observation_queue.get_all().get("Mera",[])))
                from integrations.adventure_military import commander_opportunities,prepare_selected_commander
                clock=received[0].ledger.clock_minutes
                self.assertEqual([],commander_opportunities(received,selected_actor="Mera"))
                self.assertEqual([{"formation":name,"recipient":report_kw["recipient"],
                    "message_id":report["dispatch_id"]}],commander_opportunities(received,selected_actor="Tarin"))
                self.assertFalse(prepare_selected_commander(received,"Mera"))
                self.assertTrue(prepare_selected_commander(received,"Tarin"))
                self.assertFalse(prepare_selected_commander(received,"Tarin"))
                self.assertEqual(clock,received[0].ledger.clock_minutes)
                self.assertEqual(0,received[0].player_steps_completed)
                self.assertIn(SALIENT_TAG+" received report",str(received[0].observation_queue.get_all().get("Tarin",[])))
                self.assertNotIn(SALIENT_TAG+" received report",str(received[0].observation_queue.get_all().get("Mera",[])))
                with self.assertRaisesRegex(ValueError,"already dispatched"):
                    stage_aftermath_report(p["world"],**report_kw)
            finally:
                close(received)
        finally:
            if other: close(other)
            close(s)


    def test_readiness_uses_elapsed_time_local_stock_and_private_morale(self):
        import json
        from scripts.native_session_rehearsal import initial,snapshot,close,factory
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_talemate_scene import _entry
        from integrations.adventure_military import stage_aftermath,stage_readiness
        from integrations.adventure_turn_review import advance_world_step
        s=initial([])
        after=None
        restored=None
        try:
            sim,res,_,_,_=s
            w=sim.ledger
            loc=w.player_location_id
            fac="ferrymen"
            name="test_company"
            asset="formation_"+name
            depot_asset="test_depot"
            w.story.factions[fac].assets.extend([asset,depot_asset])
            w.set_world_fact("edward.military.formation."+name,fac+":"+loc)
            holder="site:"+loc+":"+asset
            depot="site:"+loc+":"+depot_asset
            for k,v in (("personnel_fit",30),("food",5),("medicine",1)):
                res.ledger.deposit(holder,k,v,reason="fixture roster")
            for k,v in (("food",20),("medicine",10)):
                res.ledger.deposit(depot,k,v,reason="fixture local depot")
            event=w.append_narrative_entry(kind="scene_resolution",actor=w.player_name,
                text="Fixture: reviewed losses.",location_id=loc)
            base=snapshot(s)
            loss_kw=dict(source_id=event["id"],source_hash=digest(_entry(event)),formation=name,
                faction=fac,losses={"wounded":8,"dead":2,"missing":1},spent={},
                reviewer="fixture: aggregate losses",scope="synthetic")
            loss=stage_aftermath(base,**loss_kw)["packet"]
            after=restore(loss["world"],factory=lambda:factory([]),scope="synthetic")
            a,ar,_,_,_=after
            aw=a.ledger
            def readiness_source():
                e=aw.append_narrative_entry(kind="scene_resolution",actor=aw.player_name,
                    text="Fixture: reviewed delivery, care and collective morale.",location_id=loc)
                return dict(source_id=e["id"],source_hash=digest(_entry(e)))
            kw=dict(formation=name,faction=fac,recovered=3,care_spent={"food":4,"medicine":2},
                supply_asset=depot_asset,replenished={"food":10,"medicine":3},
                morale="shaken",reviewer="fixture: independently reviewed local result",scope="synthetic")
            now=readiness_source()
            with self.assertRaisesRegex(ValueError,"elapsed time"):
                stage_readiness(snapshot(after),**kw,**now)
            step=advance_world_step(a,minutes=120,scope="synthetic")
            self.assertEqual(step["human_steps"],0)
            later=readiness_source()
            ready_base=snapshot(after)
            for bad in (kw|{"recovered":9},kw|{"replenished":{"food":21}},
                        kw|{"supply_asset":"unknown"},kw|{"morale":"obedient"},
                        kw|{"care_spent":{"food":4}},kw|{"scope":"canonical"}):
                with self.assertRaises(ValueError):
                    stage_readiness(ready_base,**bad,**later)
            ready=stage_readiness(ready_base,**kw,**later)["packet"]
            self.assertFalse(ready["publication_allowed"])
            self.assertEqual(ready["receipt"]["after"],{"fit":22,"wounded":5,"dead":2,"missing":1})
            self.assertEqual(ar.ledger.stock(holder,"personnel_wounded"),8)
            self.assertEqual(ar.ledger.stock(depot,"food"),20)
            self.assertEqual(ready_base["packet"]["physical"],ready["world"]["packet"]["physical"])
            self.assertEqual(ready_base["packet"]["minute"],ready["world"]["packet"]["minute"])
            restored=restore(ready["world"],factory=lambda:factory([]),scope="synthetic")
            rw=restored[0].ledger
            rr=restored[1].ledger
            self.assertEqual(rr.stock(holder,"personnel_dead"),2)
            self.assertEqual(rr.stock(holder,"personnel_missing"),1)
            self.assertEqual(rr.stock(holder,"food"),11)
            self.assertEqual(rr.stock(holder,"medicine"),2)
            self.assertEqual(rr.stock(depot,"food"),10)
            self.assertEqual(rr.stock(depot,"medicine"),7)
            self.assertTrue(rr.is_conserved())
            state=json.loads(rw.to_dict()["world_facts"]["edward.military.condition."+name])
            self.assertEqual(state["morale"],"shaken")
            self.assertEqual(state["receipt_hash"],digest(ready["receipt"]))
            self.assertFalse(any("military_readiness_review" in str(v) or "shaken" in str(v)
                                 for v in restored[0].observation_queue.get_all().values()))
            with self.assertRaisesRegex(ValueError,"already accounted"):
                stage_readiness(ready["world"],**kw,**later)
            with self.assertRaisesRegex(ValueError,"already accounted"):
                stage_aftermath(ready["world"],**(loss_kw|later))
        finally:
            if restored: close(restored)
            if after: close(after)
            close(s)


    def test_formation_travel_preserves_stock_and_pauses_at_closed_route(self):
        from scripts.native_session_rehearsal import initial,snapshot,close,factory
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_talemate_scene import _entry
        from integrations.adventure_formation_travel import stage_departure,stage_arrival
        from integrations.adventure_turn_review import advance_world_step
        from integrations.adventure_military import stage_aftermath
        s=initial([])
        traveling=None
        arrived=None
        try:
            sim,res,_,_,_=s
            w=sim.ledger
            loc=w.player_location_id
            fac="ferrymen"
            name="journey_reserve"
            asset="formation_"+name
            w.story.factions[fac].assets.append(asset)
            w.set_world_fact("edward.military.formation."+name,fac+":"+loc)
            w.set_world_fact("edward.military.commander."+name,"Tarin")
            holder="site:"+loc+":"+asset
            target="site:watch_house:"+asset
            transit="formation-transit:"+name
            for k,v in (("personnel_fit",30),("personnel_wounded",4),("food",12),("equipment",9)):
                res.ledger.deposit(holder,k,v,reason="fixture aggregate")
            e=w.append_narrative_entry(kind="npc_resolution",actor="Tarin",
                text="Fixture: reviewed fictional departure order.",location_id=loc)
            base=snapshot(s)
            kw=dict(formation=name,faction=fac,commander="Tarin",source_id=e["id"],
                source_hash=digest(_entry(e)),destination="watch_house",provisions={"food":3},
                reviewer="fixture: reviewed travel requirements and completed departure",scope="synthetic")
            for bad in (kw|{"destination":"storehouse"},kw|{"commander":"Mera"},
                        kw|{"provisions":{"food":13}},kw|{"scope":"canonical"}):
                with self.assertRaises(ValueError):
                    stage_departure(base,**bad)
            departed=stage_departure(base,**kw)["packet"]
            self.assertFalse(departed["publication_allowed"])
            self.assertEqual(departed["trip"]["due"]-departed["trip"]["started"],15)
            self.assertEqual(res.ledger.stock(holder,"food"),12)
            self.assertEqual(base["packet"]["physical"],departed["world"]["packet"]["physical"])
            self.assertEqual(base["packet"]["minute"],departed["world"]["packet"]["minute"])
            traveling=restore(departed["world"],factory=lambda:factory([]),scope="synthetic")
            a,ar,route,_,_=traveling
            self.assertFalse(ar.ledger.holdings(holder))
            self.assertFalse(ar.ledger.holdings(target))
            self.assertEqual(ar.ledger.stock(transit,"food"),9)
            arrival_kw=dict(formation=name,reviewer="fixture: arrival confirmed",scope="synthetic")
            with self.assertRaises(ValueError):
                stage_arrival(departed["world"],**arrival_kw)
            advance_world_step(a,minutes=5,scope="synthetic")
            route.set_open(loc,"watch_house",False)
            advance_world_step(a,minutes=20,scope="synthetic")
            with self.assertRaises(ValueError):
                stage_arrival(snapshot(traveling),**arrival_kw)
            route.set_open(loc,"watch_house",True)
            advance_world_step(a,minutes=9,scope="synthetic")
            with self.assertRaises(ValueError):
                stage_arrival(snapshot(traveling),**arrival_kw)
            advance_world_step(a,minutes=1,scope="synthetic")
            from integrations.adventure_agenda import discover,stage
            ready=snapshot(traveling)
            agenda=discover(ready,boundary="continue_world",scope="synthetic")
            choice=next(o for o in agenda["packet"]["options"] if o["kind"]=="formation_arrival")
            stopped=discover(ready,boundary="player_decision",scope="synthetic")
            self.assertEqual(stopped["packet"]["options"],[])
            with self.assertRaises(ValueError):
                stage(ready,stopped,choice=choice["id"],reviewer="fixture review",scope="synthetic")
            with self.assertRaises(ValueError):
                stage(departed["world"],agenda,choice=choice["id"],reviewer="fixture review",scope="synthetic")
            done=stage(ready,agenda,choice=choice["id"],reviewer=arrival_kw["reviewer"],
                scope="synthetic")["packet"]["result"]["packet"]
            self.assertEqual(done["trip"]["status"],"arrived")
            self.assertEqual(done["trip"]["arrived"]-done["trip"]["started"],35)
            from integrations.adventure_formation_travel import arrival_opportunities,complete_due_offscreen_arrival
            minute=a.ledger.clock_minutes
            self.assertEqual([name],arrival_opportunities(traveling,offscreen_only=True))
            self.assertTrue(complete_due_offscreen_arrival(traveling))
            self.assertFalse(complete_due_offscreen_arrival(traveling))
            self.assertEqual(minute,a.ledger.clock_minutes)
            self.assertEqual(0,a.player_steps_completed)
            self.assertEqual({"personnel_fit":30,"personnel_wounded":4,"food":9,"equipment":9},
                ar.ledger.holdings(target))
            self.assertTrue(ar.ledger.is_conserved())
            arrived=restore(done["world"],factory=lambda:factory([]),scope="synthetic")
            final=arrived[1].ledger
            self.assertEqual(final.holdings(target),{"personnel_fit":30,"personnel_wounded":4,
                "food":9,"equipment":9})
            self.assertFalse(final.holdings(transit))
            self.assertTrue(final.is_conserved())
            self.assertEqual(arrived[0].ledger.player_location_id,loc)
            self.assertEqual(arrived[0].ledger.get_npc("Tarin").location_id,loc)
            self.assertEqual(arrived[0].ledger.to_dict()["world_facts"]["edward.military.formation."+name],
                fac+":watch_house")
            with self.assertRaises(ValueError):
                stage_arrival(done["world"],**arrival_kw)
            event=arrived[0].ledger.append_narrative_entry(kind="offscreen_resolution",actor="Tarin",
                text="Fixture: reviewed aggregate event at destination.",location_id="watch_house")
            loss=stage_aftermath(snapshot(arrived),source_id=event["id"],source_hash=digest(_entry(event)),
                formation=name,faction=fac,losses={"wounded":2},spent={},
                reviewer="fixture: separate local aggregate review",scope="synthetic")["packet"]
            self.assertEqual(loss["receipt"]["after"]["fit"],28)
        finally:
            if arrived: close(arrived)
            if traveling: close(traveling)
            close(s)


    def test_native_civilian_consequences_require_mapping_and_persist_without_military_stock_change(self):
        from scripts.native_session_rehearsal import initial,snapshot,close,factory
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_talemate_scene import _entry
        from integrations.adventure_civilian_consequences import stage_civilian_effect
        from integrations.adventure_turn_review import advance_world_step
        s=initial([])
        other=None
        try:
            sim,res,_,_,macro=s
            w=sim.ledger
            loc=w.player_location_id
            civ=macro._context.planet.civ
            polity=next(iter(civ.polities))
            population=civ.polities[polity].population
            # The pinned fire_and_iron fixture starts with an empty granary.
            # Establish the reviewed initial test stock through native ledger.
            civ.ledger.deposit(polity,"grain",40,reason="fixture: initial civilian granary")
            grain=civ.stock(polity,"grain")
            self.assertGreater(grain,0)
            event=w.append_narrative_entry(kind="scene_resolution",actor=w.player_name,
                text="Fixture: reviewed civilian agricultural disruption and grain loss.",
                location_id=loc)
            kw=dict(source_id=event["id"],source_hash=digest(_entry(event)),polity=polity,
                harvest_loss=0.25,cycles=2,civilian_death_fraction=0,
                grain_loss=grain/4,reviewer="fixture: independent civilian-only outcome",scope="synthetic")
            with self.assertRaises(ValueError):
                stage_civilian_effect(snapshot(s),**kw)
            w.set_world_fact("edward.civilian.polity."+loc,polity)
            base=snapshot(s)
            for bad in (kw|{"source_hash":"wrong"},kw|{"grain_loss":grain+1},
                        kw|{"cycles":0},kw|{"scope":"canonical"}):
                with self.assertRaises(ValueError):
                    stage_civilian_effect(base,**bad)
            result=stage_civilian_effect(base,**kw)["packet"]
            self.assertFalse(result["publication_allowed"])
            self.assertEqual(result["receipt"]["after"]["population"],population)
            self.assertEqual(result["receipt"]["after"]["blight"],[0.25,2])
            self.assertEqual(civ.stock(polity,"grain"),grain)
            self.assertEqual(base["packet"]["physical"],result["world"]["packet"]["physical"])
            self.assertEqual(base["packet"]["resources"],result["world"]["packet"]["resources"])
            self.assertEqual(base["packet"]["minute"],result["world"]["packet"]["minute"])
            other=restore(result["world"],factory=lambda:factory([]),scope="synthetic")
            m=other[4]
            native=m._context.planet.civ
            self.assertEqual(list(native.polities[polity].blight),[0.25,2])
            self.assertAlmostEqual(native.stock(polity,"grain"),grain*0.75)
            self.assertTrue(native.ledger.is_conserved())
            for key,person in civ.polities.items():
                if key!=polity:
                    self.assertEqual(person.population,native.polities[key].population)
                    self.assertEqual(civ.stock(key,"grain"),native.stock(key,"grain"))
            self.assertFalse(any("civilian_review" in str(v) for v in other[0].observation_queue.get_all().values()))
            with self.assertRaises(ValueError):
                stage_civilian_effect(result["world"],**kw)
            advance_world_step(other[0],minutes=60,scope="synthetic")
            snapshot(other)
            self.assertEqual(m.cycle,1)
            self.assertEqual(native.polities[polity].blight[1],1)
        finally:
            if other: close(other)
            close(s)


    def test_agenda_witness_opportunity_and_reviewed_no_change(self):
        from scripts.native_session_rehearsal import initial,snapshot,close
        from integrations.adventure_emotions import queue_reviewed_turning_point
        from integrations.adventure_talemate_scene import _entry
        from integrations.adventure_agenda import discover,stage,stage_next,stage_no_development
        s=initial([])
        try:
            w=s[0].ledger
            e=w.append_narrative_entry(kind="scene_resolution",actor=w.player_name,
                text="Fixture: an unexpected light over the ferry.",location_id=w.player_location_id)
            queue_reviewed_turning_point(s[0],event_id=e["id"],source_hash=digest(_entry(e)),
                viewer="Mera",kind="extraordinary",evidence="fixture: direct witness",scope="synthetic")
            base=snapshot(s)
            agenda=discover(base,boundary="continue_world",scope="synthetic")
            choices=[o for o in agenda["packet"]["options"] if o["kind"]=="psychology_proposal"]
            self.assertEqual(len(choices),1)
            self.assertEqual(choices[0]["args"]["actor"],"Mera")
            selected=stage(base,agenda,choice=choices[0]["id"],reviewer="fixture review",scope="synthetic")["packet"]
            self.assertEqual(selected["kind"],"psychology_proposal")
            self.assertEqual(selected["result"]["packet"]["actor"],"Mera")
            from integrations.engine_capabilities import request,resolve,stage_selected_agenda
            brief=request("world_agenda",scope="synthetic")
            selection=resolve(brief,{"request_hash":brief["hash"],"choice":"world-agenda",
                "reason":"Use the existing private bounded agenda adapter."})
            routed=stage_selected_agenda(brief,selection,base=base,world_hash=base["sha256"],
                boundary="continue_world",reviewer="fixture review",scope="synthetic")["packet"]
            # Separate native forks have different runtime timestamps.
            # Compare the exact offered selection and provenance rather
            # than requiring byte-identical fresh simulation checkpoints.
            default=routed["result"]["packet"]
            self.assertEqual(default["choice"],agenda["packet"]["options"][0]["id"])
            self.assertEqual(default["kind"],agenda["packet"]["options"][0]["kind"])
            self.assertEqual(default["base"],base["sha256"])
            self.assertEqual(default["agenda_hash"],agenda["hash"])
            self.assertEqual(routed["result"]["hash"],digest(default))
            self.assertFalse(routed["live_enabled"])
            with self.assertRaises(ValueError):
                stage_selected_agenda(brief,selection,base=base,world_hash="wrong",
                    boundary="continue_world",reviewer="fixture review",scope="synthetic")
            self.assertFalse(selected["publication_allowed"])
            result=stage_no_development(base,agenda,choice=choices[0]["id"],
                reviewer="fixture independent review",reason="No lasting change from this event.",
                scope="synthetic")["packet"]
            self.assertEqual(base["packet"]["physical"],result["world"]["packet"]["physical"])
            self.assertEqual(base["packet"]["minute"],result["world"]["packet"]["minute"])
            next_agenda=discover(result["world"],boundary="continue_world",scope="synthetic")
            self.assertFalse(any(o["kind"]=="psychology_proposal" for o in next_agenda["packet"]["options"]))
            self.assertTrue(any(o["kind"]=="local_initiative" for o in next_agenda["packet"]["options"]))
            stopped=stage_next(result["world"],boundary="player_decision",reviewer="fixture review",scope="synthetic")
            self.assertEqual(stopped["packet"]["status"],"player_decision")
        finally:
            close(s)


    def test_reviewed_world_sequence_stops_on_player_boundary_and_rejects_stale_review(self):
        from scripts.native_session_rehearsal import initial,snapshot,close
        from integrations.adventure_emotions import queue_reviewed_turning_point
        from integrations.adventure_talemate_scene import _entry
        from integrations.adventure_agenda import run_reviewed_sequence
        s=initial([])
        try:
            w=s[0].ledger
            e=w.append_narrative_entry(kind="scene_resolution",actor=w.player_name,
                text="Fixture: unexpected light over the ferry.",location_id=w.player_location_id)
            for actor in ("Tarin","Mera"):
                queue_reviewed_turning_point(s[0],event_id=e["id"],source_hash=digest(_entry(e)),
                    viewer=actor,kind="extraordinary",evidence="fixture: direct witness",scope="synthetic")
            base=snapshot(s)
            calls=[]
            def select(options):
                for kind in ("psychology_proposal","local_initiative"):
                    match=next((x for x in options if x["kind"]==kind),None)
                    if match:return match["id"]
                self.fail("Expected witness or local initiative")
            def review(current,candidate):
                kind=candidate["packet"]["kind"]
                calls.append((kind,current["sha256"]))
                return {"candidate_hash":candidate["hash"],
                    "decision":"no_development" if kind=="psychology_proposal" else "accept",
                    "boundary":"continue_world" if len(calls)<3 else "player_decision",
                    "evidence":"fixture: independent outcome review","visible":{}}
            result=run_reviewed_sequence(base,boundary="continue_world",reviewer="fixture reviewer",
                review=review,limit=5,scope="synthetic",select=select)["packet"]
            self.assertEqual([x[0] for x in calls],
                ["psychology_proposal","psychology_proposal","local_initiative"])
            self.assertEqual(result["status"],"player_decision")
            self.assertEqual(len(result["steps"]),3)
            self.assertEqual(result["steps"][0]["base"],base["sha256"])
            for a,b in zip(result["steps"],result["steps"][1:]):
                self.assertEqual(a["world"],b["base"])
            self.assertEqual(result["world"]["sha256"],result["steps"][-1]["world"])
            self.assertFalse(result["publication_allowed"])
            self.assertEqual(snapshot(s)["packet"]["minute"],base["packet"]["minute"])
            self.assertEqual(result["visible"],[])
            self.assertTrue(all(x["approval"] in (x["approval_record"].get("hash"),x["approval_record"].get("sha256"))
                for x in result["steps"]))
            stopped=run_reviewed_sequence(base,boundary="player_decision",reviewer="fixture reviewer",
                review=lambda *_:self.fail("Called reviewer at player boundary"),limit=5,scope="synthetic",select=select)["packet"]
            self.assertEqual(stopped["world"],base)
            self.assertEqual(stopped["steps"],[])
            def rejected(current,candidate):
                return {"candidate_hash":candidate["hash"],"decision":"reject",
                    "boundary":"continue_world","evidence":"fixture rejection","visible":{}}
            rejected_result=run_reviewed_sequence(base,boundary="continue_world",reviewer="fixture reviewer",
                review=rejected,limit=5,scope="synthetic",select=select)["packet"]
            self.assertEqual(rejected_result["status"],"review_rejected")
            self.assertEqual(rejected_result["world"],base)
            self.assertEqual(rejected_result["steps"],[])
            def stale(current,candidate):
                return rejected(current,candidate)|{"candidate_hash":"stale"}
            with self.assertRaises(ValueError):
                run_reviewed_sequence(base,boundary="continue_world",reviewer="fixture reviewer",
                    review=stale,limit=5,scope="synthetic",select=select)
            with self.assertRaises(ValueError):
                run_reviewed_sequence(base,boundary="continue_world",reviewer="fixture reviewer",
                    review=review,limit=1,scope="synthetic",select=lambda _: "not offered")
            def deferred_psychology(current,candidate):
                return rejected(current,candidate)|{"decision":"accept"}
            pending=run_reviewed_sequence(base,boundary="continue_world",reviewer="fixture reviewer",
                review=deferred_psychology,limit=5,scope="synthetic",select=select)["packet"]
            self.assertEqual(pending["status"],"psychology_proposal_pending")
            self.assertEqual(pending["world"],base)
            self.assertIsNotNone(pending["pending"])
        finally:
            close(s)


    def test_world_sequence_stops_at_terminal_protagonist_without_review(self):
        from scripts.native_session_rehearsal import initial,snapshot,close
        from integrations.adventure_agenda import run_reviewed_sequence
        from integrations.adventure_turn_review import prepare_successor
        s=initial([])
        try:
            sim=s[0]
            w=sim.ledger
            physical=s[2].physical
            physical.record_condition(id="integration-test-terminal-fever",actor=w.player_name,
                kind="illness",origin="fixture: terminal illness",description="Fixture terminal condition.",
                blocks=["walk"],prevents_movement=True,evidence="fixture reviewed condition",
                min_recovery_minutes=120)
            physical.record_condition_death(sim,id="integration-test-terminal-player",
                condition="integration-test-terminal-fever",evidence="fixture reviewed terminal outcome",
                scope="synthetic")
            base=snapshot(s)
            result=run_reviewed_sequence(base,boundary="continue_world",reviewer="fixture reviewer",
                review=lambda *_:self.fail("No world continuation before successor choice"),
                limit=8,scope="synthetic")["packet"]
            self.assertEqual(result["status"],"successor_choice")
            self.assertEqual(result["boundary"],"successor_choice")
            self.assertEqual(result["world"],base)
            self.assertEqual(result["steps"],[])
            chosen=prepare_successor(base,successor="Mera",scope="synthetic")["packet"]
            self.assertEqual(chosen["world"],base["sha256"])
            self.assertFalse(chosen["controller_migrated"])
        finally:
            close(s)


    def test_native_successor_handoff_preserves_own_memory_without_old_player_knowledge(self):
        from scripts.native_session_rehearsal import initial,snapshot,close
        from integrations.adventure_successor import prepare_handoff,build_detached_human,review_perspective
        from integrations.adventure_turn_review import prepare_successor
        from examples.adventure import roster_manager
        from concordia.typing.entity import free_action_spec
        import copy
        s=initial([])
        buses=[]
        try:
            sim=s[0]
            w=sim.ledger
            roster_manager.add_memory_direct(sim.player_entity,"FORMER_PLAYER_SECRET_442")
            roster_manager.add_memory_direct(sim.roster.get_live_entity("Tarin"),"TARIN_OWN_PROMISE_783")
            roster_manager.add_memory_direct(sim.roster.get_live_entity("Mera"),"MERA_PRIVATE_516")
            sim.observation_queue.add("Tarin","TARIN_UNDELIVERED_771",())
            sim.observation_queue.add("Mera","MERA_UNDELIVERED_772",())
            from examples.adventure.world_ledger import NpcTier
            oren=sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            roster_manager.add_memory_direct(oren,"OREN_OWN_DEBT_924")
            sim.roster.hibernate_to_cold("Oren")
            with self.assertRaises(ValueError):
                prepare_successor(snapshot(s),successor="Tarin",scope="synthetic")
            physical=s[2].physical
            physical.record_condition(id="integration-test-handoff-fever",actor=w.player_name,
                kind="illness",origin="fixture: terminal illness",description="Fixture terminal condition.",
                blocks=["walk"],prevents_movement=True,evidence="fixture reviewed condition",
                min_recovery_minutes=120)
            physical.record_condition_death(sim,id="integration-test-handoff-terminal",
                condition="integration-test-handoff-fever",evidence="fixture reviewed terminal outcome",
                scope="synthetic")
            base=snapshot(s)
            for name,marker in (("Tarin","TARIN_OWN_PROMISE_783"),("Oren","OREN_OWN_DEBT_924")):
                selection=prepare_successor(base,successor=name,scope="synthetic")
                handoff=prepare_handoff(base,selection=selection,scope="synthetic")
                p=handoff["packet"]
                self.assertEqual(p["world"],base["sha256"])
                self.assertEqual(p["identity"]["name"],name)
                self.assertFalse(p["controller_migrated"])
                self.assertFalse(p["publication_allowed"])
                self.assertNotIn("FORMER_PLAYER_SECRET_442",str(p))
                self.assertNotIn("MERA_PRIVATE_516",str(p))
                self.assertNotIn("body:player",str(p))
                self.assertEqual(p["own_physical_profile"] is not None,name=="Tarin")
                self.assertEqual("TARIN_UNDELIVERED_771" in p["pending_observations"],name=="Tarin")
                self.assertNotIn("MERA_UNDELIVERED_772",str(p))
                actions=["Look at my surroundings."]
                human,bus=build_detached_human(base,handoff,selection=selection,
                    input_reader=lambda _:actions.pop(0),scope="synthetic")
                buses.append(bus)
                self.assertEqual(human.name,name)
                self.assertIn(marker,roster_manager.extract_entity_memories(human))
                self.assertNotIn("FORMER_PLAYER_SECRET_442",str(roster_manager.extract_entity_memories(human)))
                self.assertNotIn("MERA_PRIVATE_516",str(roster_manager.extract_entity_memories(human)))
                self.assertNotIn("TARIN_UNDELIVERED_771",str(roster_manager.extract_entity_memories(human)))
                human.act(free_action_spec(call_to_action="What does {name} do?",tag="diagnostic"))
                self.assertEqual(actions,[])
                perspective=review_perspective(base,handoff,selection=selection,
                    reviewed_hashes=[digest(marker)],reviewer="fixture exact own recollection",scope="synthetic")["packet"]
                self.assertEqual(perspective["memories"],[{"hash":digest(marker),"text":marker}])
                self.assertNotIn("FORMER_PLAYER_SECRET_442",str(perspective))
                self.assertNotIn("MERA_PRIVATE_516",str(perspective))
                self.assertNotIn("emotional_state",perspective)
                with self.assertRaises(ValueError):
                    review_perspective(base,handoff,selection=selection,
                        reviewed_hashes=[digest("FORMER_PLAYER_SECRET_442")],reviewer="fixture",scope="synthetic")
                changed=copy.deepcopy(handoff)
                changed["packet"]["actor"]="Mera"
                changed["hash"]=digest(changed["packet"])
                with self.assertRaises(ValueError):
                    build_detached_human(base,changed,selection=selection,
                        input_reader=lambda _:"Unexpected",scope="synthetic")
            self.assertEqual(w.player_name,base["packet"]["player"])
            self.assertTrue(physical.death(w.player_name))
            self.assertEqual(s[1].ledger.stock("body:player","food"),4)
            self.assertEqual(w.clock_minutes,base["packet"]["minute"])
        finally:
            for bus in buses:
                bus.close()
            close(s)


    def test_native_physical_restore_keeps_historical_roles_after_ledger_projection(self):
        import copy
        from scripts.native_session_rehearsal import initial,snapshot,close
        from integrations.adventure_turn_review import prepare_successor,_native_ledger
        from integrations.adventure_successor import prepare_handoff,stage_ledger_projection
        from integrations.adventure_control_history import KEY,validate_history
        from integrations.adventure_physical import PhysicalBinding,deceased
        from integrations.adventure_resources import ResourceBinding
        from integrations.adventure_routes import Route,RouteBinding
        from examples.adventure.world_ledger import WorldLedger
        s=initial([])
        stock=routes=clone=None
        try:
            w=s[0].ledger
            former=w.player_name
            phys=s[2].physical
            phys.authorize_player(id="integration-test-old-human-attempt",ability="walk",
                target=None,action="Review my footing.")
            phys.attempt(id="integration-test-old-human-attempt",actor=former,
                ability="walk",target=None,controller="player",action="Review my footing.",evidence="fixture")
            phys.attempt(id="integration-test-old-npc-attempt",actor="Tarin",
                ability="watch",target=None,controller="world",action="Observe the landing.",evidence="fixture")
            phys.record_condition(id="integration-test-epoch-illness",actor=former,
                kind="illness",origin="fixture terminal illness",description="Fixture condition.",
                blocks=["walk"],prevents_movement=True,evidence="fixture",min_recovery_minutes=120)
            phys.record_condition_death(s[0],id="integration-test-epoch-death",
                condition="integration-test-epoch-illness",evidence="fixture",scope="synthetic")
            base=snapshot(s)
            selection=prepare_successor(base,successor="Tarin",scope="synthetic")
            handoff=prepare_handoff(base,selection=selection,scope="synthetic")
            projection=stage_ledger_projection(base,selection=selection,handoff=handoff,
                inventory=["Tarin's own ledger"],status="Reviewed personal condition.",
                reviewer="fixture independent migration review",scope="synthetic")["packet"]
            self.assertFalse(projection["controller_migrated"])
            self.assertEqual(projection["receipt"]["former_inventory"],_native_ledger(base["packet"])["player_inventory"])
            self.assertEqual(projection["ledger"]["player_inventory"],["Tarin's own ledger"])
            self.assertEqual(projection["ledger"]["story"],_native_ledger(base["packet"])["story"])
            self.assertEqual(projection["ledger"]["narrative_log"],_native_ledger(base["packet"])["narrative_log"])
            self.assertEqual(projection["physical"]["attempts"],base["packet"]["physical"]["attempts"])
            self.assertEqual(projection["physical"]["deaths"],base["packet"]["physical"]["deaths"])
            anchor=projection["ledger"]["world_facts"][KEY]
            self.assertEqual(validate_history(projection["physical"],"Tarin",anchor)[0],
                {("attempts","integration-test-old-human-attempt"):"player",
                 ("attempts","integration-test-old-npc-attempt"):"world"})
            changed=copy.deepcopy(projection["physical"])
            changed["attempts"][0]["controller"]="world" if changed["attempts"][0]["controller"]=="player" else "player"
            with self.assertRaises(ValueError):
                validate_history(changed,"Tarin",anchor)
            with self.assertRaises(ValueError):
                validate_history(projection["physical"],"Tarin",None)
            # Structural native ledger/physical migration only: no old GM,
            # scheduler or bus subscriber is attached to the new player.
            clone=WorldLedger(premise="Fixture",player_name="Tarin",starting_location_name="River Station")
            clone.load_dict(copy.deepcopy(projection["ledger"]))
            stock=ResourceBinding.restore(clone,base["packet"]["resources"]|{"world":projection["ledger"]},
                scope="synthetic",restore_world=False)
            routes=RouteBinding(clone,[Route(**r) for r in base["packet"]["routes"]],scope="synthetic")
            restored=PhysicalBinding.restore(routes,stock,projection["physical"],scope="synthetic")
            self.assertTrue(deceased(clone,former))
            self.assertFalse(deceased(clone,"Tarin"))
            self.assertEqual(restored.eligibility("Tarin","watch","world")["reason"],"controller_mismatch")
            self.assertEqual(restored.eligibility("Tarin","walk","player")["reason"],"ability_not_established")
            self.assertEqual(restored.eligibility(former,"walk","world")["reason"],"actor_deceased")
            restored.authorize_player(id="integration-test-new-human-attempt",ability="watch",
                target=None,action="Look around.")
            restored.attempt(id="integration-test-new-human-attempt",actor="Tarin",ability="watch",
                target=None,controller="player",action="Look around.",evidence="fixture")
            new=restored.snapshot()
            self.assertEqual(new["minute"],base["packet"]["minute"])
            self.assertEqual(len(new["attempts"]),3)
            restored.close()
            again=PhysicalBinding.restore(routes,stock,new,scope="synthetic")
            self.assertEqual(again.snapshot(),new)
            self.assertEqual(stock.ledger.stock("body:player","food"),4)
            self.assertTrue(stock.ledger.is_conserved())
            self.assertEqual(w.player_name,former)
            self.assertTrue(phys.death(former))
            self.assertEqual(snapshot(s)["packet"]["physical"],base["packet"]["physical"])
        finally:
            if routes: routes.close()
            if stock: stock.close()
            if clone: clone.bus.close()
            close(s)


    def test_native_same_world_successor_human_turn_and_restore(self):
        import copy
        from scripts.native_session_rehearsal import initial,snapshot,close,factory,FIRST
        from integrations.adventure_turn_review import prepare_successor,_native_ledger
        from integrations.adventure_successor import prepare_handoff,stage_ledger_projection
        from integrations.adventure_successor_session import migrate,seal_transition,validate_segment_turn
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_physical import deceased
        from integrations.adventure_talemate_scene import export_reviewed_turn,_entry
        from examples.adventure.roster_manager import add_memory_direct,extract_entity_memories
        source=initial([])
        successor=resumed=None
        try:
            sim,res,_,_,_=source
            w=sim.ledger
            former=w.player_name
            actor="Tarin"
            add_memory_direct(sim.player_entity,"FORMER_CONTROL_SECRET_916")
            add_memory_direct(sim.roster.get_live_entity(actor),"SUCCESSOR_PERSONAL_MEMORY_916")
            add_memory_direct(sim.roster.get_live_entity("Mera"),"UNRELATED_MEMORY_916")
            w.set_world_fact("fixture.retained.world","same world")
            res.ledger.deposit("body:tarin","food",3)
            w.advance_clock(5)
            phys=source[2].physical
            phys.record_condition(id="integration-test-control-illness",actor=former,
                kind="illness",origin="fixture terminal illness",description="Fixture condition.",
                blocks=["walk"],prevents_movement=True,evidence="fixture",min_recovery_minutes=120)
            phys.record_condition_death(sim,id="integration-test-control-death",
                condition="integration-test-control-illness",evidence="fixture",scope="synthetic")
            base=snapshot(source)
            selection=prepare_successor(base,successor=actor,scope="synthetic")
            handoff=prepare_handoff(base,selection=selection,scope="synthetic")
            kw=dict(selection=selection,handoff=handoff,inventory=["Tarin's rope"],
                status="Reviewed condition.",reviewer="fixture independent migration review",scope="synthetic")
            projection=stage_ledger_projection(base,**kw)
            with self.assertRaises(ValueError):
                migrate(base,projection,**(kw|{"inventory":["former player's cloak"]}))
            actions=[FIRST]
            successor=migrate(base,projection,**kw,factory=lambda:factory(actions,player_name=actor))
            new=successor[0]
            self.assertEqual(new.ledger.player_name,actor)
            self.assertTrue(deceased(new.ledger,former))
            self.assertEqual(new.ledger.clock_minutes,base["packet"]["minute"])
            self.assertEqual(new.ledger.to_dict()["world_facts"]["fixture.retained.world"],"same world")
            memory=str(extract_entity_memories(new.player_entity))
            self.assertIn("SUCCESSOR_PERSONAL_MEMORY_916",memory)
            self.assertNotIn("FORMER_CONTROL_SECRET_916",memory)
            self.assertNotIn("UNRELATED_MEMORY_916",memory)
            self.assertIn("UNRELATED_MEMORY_916",str(extract_entity_memories(new.roster.get_live_entity("Mera"))))
            self.assertIsNone(new.roster.get_live_entity(actor))
            self.assertEqual(successor[1].ledger.stock("body:tarin","food"),3)
            self.assertEqual(successor[1].ledger.stock("body:player","food"),4)
            boundary_world=snapshot(successor)
            boundary=seal_transition(base,boundary_world,projection,**kw)
            self.assertEqual(boundary["packet"]["previous"],former)
            self.assertEqual(boundary["packet"]["actor"],actor)
            self.assertFalse(boundary["packet"]["publication_allowed"])
            before=new.player_steps_completed
            new.play(max_steps=before+1,verbose=False)
            self.assertEqual(actions,[])
            self.assertEqual(new.player_steps_completed,before+1)
            final=snapshot(successor)
            self.assertGreater(final["packet"]["minute"],base["packet"]["minute"])
            log=new.ledger.get_narrative_log()
            action=[e for e in log if e["kind"]=="player_action"][-1]
            self.assertEqual((action["actor"],action["text"]),(actor,FIRST))
            consequences={e["id"]:digest(_entry(e)) for e in log if e["id"]>action["id"]
                and e["kind"]=="scene_resolution"}
            self.assertTrue(consequences)
            view=export_reviewed_turn(new,run_id="integration-test-successor-turn",
                action_id=action["id"],reviewed_hashes=consequences,scope="synthetic")
            self.assertEqual(view["packet"]["viewer"],actor)
            segment=validate_segment_turn(boundary,boundary_world,final,view,scope="synthetic")
            self.assertEqual(segment["viewer"],actor)
            with self.assertRaises(ValueError):
                validate_segment_turn(boundary,base,final,view,scope="synthetic")
            self.assertNotIn("FORMER_CONTROL_SECRET_916",str(view))
            self.assertNotIn("UNRELATED_MEMORY_916",str(view))
            self.assertEqual(w.player_name,former)
            self.assertEqual(w.clock_minutes,base["packet"]["minute"])
            resumed=restore(final,factory=lambda:factory([],player_name=actor),scope="synthetic")
            self.assertEqual(resumed[0].ledger.player_name,actor)
            self.assertTrue(deceased(resumed[0].ledger,former))
            self.assertIn("SUCCESSOR_PERSONAL_MEMORY_916",str(extract_entity_memories(resumed[0].player_entity)))
            self.assertEqual(resumed[0].ledger.clock_minutes,final["packet"]["minute"])
            self.assertEqual(_native_ledger(final["packet"])["player_inventory"],["Tarin's rope"])
        finally:
            if resumed: close(resumed)
            if successor: close(successor)
            close(source)


    def test_native_migration_imports_only_reviewed_actor_recollections(self):
        from test_canon_migration_mapping import fixture,pack
        from integrations.canon_migration_mapping import (prepare_mapping,review_actor_claims,
            material_candidates,review_actor_material)
        from integrations.adventure_migration_memory import stage_recollections
        from integrations.adventure_checkpoint import restore
        from scripts.native_session_rehearsal import initial,snapshot,close,factory
        from examples.adventure.roster_manager import extract_entity_memories
        source=initial([])
        resumed=None
        try:
            base=snapshot(source)
            capture=pack(fixture())
            names={"human":source[0].ledger.player_name,"n1":"Tarin","n2":"Mera"}
            mapping=prepare_mapping(capture,identities=names,reviewer="fixture mapping")
            entry=next(a for a in mapping["packet"]["actors"] if a["actor"]=="n1")
            claims=review_actor_claims(capture,mapping,actor="n1",
                reviewed_hashes=[digest(c) for c in entry["known_claim_candidates"]],reviewer="fixture claim review")
            offered=material_candidates(capture,mapping,actor="n1")
            material=review_actor_material(capture,mapping,offered,
                reviewed_hashes=[digest(r) for r in offered["packet"]["candidates"]],
                reviewer="fixture personal review")
            binding={"base":base["sha256"],"capture":capture["hash"],"mapping":mapping["hash"],
                "actor":"n1","native_name":"Tarin","source_location":"harbor",
                "native_location":source[0].ledger.get_npc("Tarin").location_id,
                "reviewer":"fixture reviewed exact identity and place"}
            with self.assertRaises(ValueError):
                stage_recollections(base,capture,mapping,claims,material,
                    binding=binding|{"native_name":"Mera"},scope="synthetic")
            result=stage_recollections(base,capture,mapping,claims,material,
                binding=binding,scope="synthetic")["packet"]
            self.assertFalse(result["publication_allowed"])
            self.assertEqual(len(result["memory_hashes"]),4)
            self.assertNotIn("ONLY_A_FLASH",str(extract_entity_memories(source[0].roster.get_live_entity("Tarin"))))
            resumed=restore(result["world"],factory=lambda:factory([]),scope="synthetic")
            sim=resumed[0]
            target=str(extract_entity_memories(sim.roster.get_live_entity("Tarin")))
            for marker in ("ONLY_A_FLASH","TRUE_SEEN","n1_PERSONAL_PROMISE","N1_RELATIONSHIP_MEMORY"):
                self.assertIn(marker,target)
            for marker in ("FULL_HIDDEN_CAUSE","UNDL_SECRET","UNKNOWN_SECRET","OTHER_ACTOR_SECRET",
                           "n2_PERSONAL_PROMISE","n1_OWN_GOAL","own source"):
                self.assertNotIn(marker,target)
            for entity in (sim.player_entity,sim.roster.get_live_entity("Mera")):
                memories=str(extract_entity_memories(entity))
                self.assertNotIn("ONLY_A_FLASH",memories)
                self.assertNotIn("n1_PERSONAL_PROMISE",memories)
            self.assertEqual(sim.ledger.clock_minutes,base["packet"]["minute"])
            with self.assertRaises(ValueError):
                stage_recollections(result["world"],capture,mapping,claims,material,
                    binding=binding|{"base":result["world"]["sha256"]},scope="synthetic")
        finally:
            if resumed: close(resumed)
            close(source)


    def test_native_migration_preserves_physical_status_and_resource_gate(self):
        from test_canon_migration_physical import physical_fixture,prepare,selections
        from integrations.canon_migration_physical import review_profile,review_condition
        from integrations.adventure_migration_physical import stage_profile,stage_condition
        from integrations.adventure_checkpoint import restore
        from scripts.native_session_rehearsal import initial,snapshot,close,factory
        source=initial([])
        resumed=None
        try:
            base=snapshot(source)
            c,i,m=prepare(physical_fixture(),names={"human":source[0].ledger.player_name,"n1":"Tarin","n2":"Mera"})
            review=review_profile(c,i,m,actor="n1",holder="body:tarin",
                reviews=selections(m),reviewer="fixture review")
            binding={"base":base["sha256"],"capture":c["hash"],"mapping":m["hash"],
                "actor":"n1","native_name":"Tarin","source_location":"harbor",
                "native_location":source[0].ledger.get_npc("Tarin").location_id,
                "reviewer":"fixture actor and location review"}
            result=stage_profile(base,c,i,m,review,binding=binding,scope="synthetic")["packet"]
            self.assertFalse(result["publication_allowed"])
            self.assertEqual(source[2].physical.eligibility("Tarin","spark","world")["reason"],"ability_not_established")
            resumed=restore(result["world"],factory=lambda:factory([]),scope="synthetic")
            phys=resumed[2].physical
            self.assertEqual(phys.eligibility("Tarin","spark","world")["reason"],"insufficient_resources")
            self.assertEqual(phys.eligibility("Tarin","flight","world")["status"],"needs_resolution")
            self.assertEqual(phys.eligibility("Tarin","revive","world")["reason"],"forbidden")
            self.assertEqual(phys.eligibility("Tarin","divinity","world")["reason"],"unestablished")
            self.assertEqual(phys.eligibility("Mera","spark","world")["reason"],"ability_not_established")
            self.assertEqual(phys.eligibility("Tarin","watch","world")["status"],"eligible")
            self.assertEqual(resumed[0].ledger.clock_minutes,base["packet"]["minute"])
            self.assertEqual(result["world"]["packet"]["resources"],base["packet"]["resources"])
            with self.assertRaises(ValueError):
                stage_profile(result["world"],c,i,m,review,
                    binding=binding|{"base":result["world"]["sha256"]},scope="synthetic")
            with self.assertRaises(ValueError):
                stage_profile(base,c,i,m,review,binding=binding|{"native_name":"Mera"},scope="synthetic")
            resumed[1].ledger.deposit("body:tarin","mana",2)
            eligible=phys.eligibility("Tarin","spark","world")
            self.assertEqual(eligible["status"],"eligible")
            self.assertFalse(eligible["outcome_guaranteed"])
            # Existing source condition is not a new blow. Import its exact
            # reviewed remaining restriction; no invented onset or recovery.
            a=next(x for x in m["packet"]["conditions"] if x["actor"]=="n1")
            source_hash=digest({"actor":"n1","field":"physical_condition",
                "value":a["physical_fields"]["physical_condition"],"actor_hash":a["actor_hash"]})
            condition=review_condition(c,i,m,actor="n1",field="physical_condition",
                source_hash=source_hash,blocks=["spark"],prevents_movement=False,
                min_recovery_minutes=None,evidence="fixture current arm limitation",reviewer="fixture review")
            stocked=snapshot(resumed)
            imported=stage_condition(stocked,c,i,m,condition,
                binding=binding|{"base":stocked["sha256"]},scope="synthetic")["packet"]
            self.assertEqual(imported["world"]["packet"]["physical"]["attempts"],stocked["packet"]["physical"]["attempts"])
            self.assertEqual(imported["world"]["packet"]["minute"],stocked["packet"]["minute"])
            close(resumed)
            resumed=None
            resumed=restore(imported["world"],factory=lambda:factory([]),scope="synthetic")
            phys=resumed[2].physical
            self.assertEqual(phys.eligibility("Tarin","spark","world")["reason"],"injury_blocks_ability")
            injury=phys.injuries("Tarin")[0]
            self.assertEqual(injury.kind,"prior_condition")
            self.assertIsNone(injury.attempt)
            self.assertIsNone(injury.earliest_recovery)
            with self.assertRaises(ValueError):
                phys.recover(injury.id,evidence="fixture unsupported recovery")
            with self.assertRaises(ValueError):
                stage_condition(imported["world"],c,i,m,condition,
                    binding=binding|{"base":imported["world"]["sha256"]},scope="synthetic")
        finally:
            if resumed: close(resumed)
            close(source)


    def test_native_migration_resume_uses_real_local_agents_without_default_story(self):
        self._native_migration_resume(macro_enabled=False)

    def test_native_migration_resume_with_reviewed_macro(self):
        self._native_migration_resume(macro_enabled=True)

    def test_native_migration_perception_projects_only_reviewed_visible_text(self):
        self._native_migration_resume(macro_enabled=False,perception_enabled=True)

    def _native_migration_resume(self,*,macro_enabled,perception_enabled=False):
        import json
        from examples.adventure import runner
        from examples.adventure.roster_manager import extract_entity_memories
        from integrations.canon_migration_plan import prepare_plan
        from integrations.adventure_migration_session import (review_resume,open_rehearsal,close_rehearsal,
            snapshot_local,restore_local,sync_local_macro)
        from integrations.adventure_turn_review import advance_world_step
        from test_canon_migration_plan import fixture_inputs
        args,placements=fixture_inputs(include_economy=macro_enabled,include_perception=perception_enabled)
        plan=prepare_plan(*args,placements=placements,reviewer="fixture")
        encounter=None
        if perception_enabled:
            from integrations.canon_migration_perception import candidates,review_encounter,bind_encounter
            c,i,_,_,_=args
            src=candidates(c,i)
            row=next(a for a in src["packet"]["candidates"] if a["actor"]=="n1")
            reviewed=review_encounter(c,i,src,decisions=[{"actor":"n1","candidate_hash":digest(row),
                "public_label":"Older stranger","name_known":False,"access":"same_room",
                "comprehension":"translation_required","translation_sources":[],
                "evidence":"Fixture: unresolved language"}],reviewer="fixture")
            encounter=(c,i,plan,src,bind_encounter(c,i,plan,src,reviewed,scope="synthetic"))
        macro_attachment=None
        if macro_enabled:
            from integrations.canon_migration_economy import (prepare_economy,review_macro_profile,prepare_macro_attachment)
            c,_,g,_,_=args
            economy=prepare_economy(c,g,reviewer="fixture")
            decisions=[{"id":r["id"],"source_hash":digest(r),
                "spec":{"key":r["id"],"name":r["name"],"home":"auto","population":5.0,
                        "allocation":{"farm":0.8,"woodcut":0.2},"endowment":{"farming":1.0},
                        "stocks":{"grain":20.0,"wood":2.0}},
                "evidence":"Fictional diagnostic units only"} for r in economy["packet"]["records"]]
            profile=review_macro_profile(c,g,economy,decisions=decisions,reviewer="fixture")
            macro_attachment=prepare_macro_attachment(c,g,plan,economy,profile,minutes_per_cycle=5,
                seed=0,max_cycles=12,treaties_enabled=True,reviewer="fixture")
        observation="REVIEWED_RESUME_MARKER_842: The sailor is waiting nearby."
        resume=review_resume(plan,observation=observation,inventory=[],
            status="Fixture: prior fatigue, not assessed as healthy.",evidence="fixture stopped boundary",
            reviewer="fixture",scope="synthetic")
        class Model(runner.RichLocalMockModel):
            def sample_text(self,prompt,**kwargs):
                if "Frontier Architect" in prompt:
                    raise AssertionError("Unexpected frontier generation")
                if "Putative Action by" in prompt:
                    line=next((x for x in prompt.splitlines() if x.startswith("Putative Action by")),"")
                    text=("The sailor asks about the local duty." if "Моряк" in line
                          else "The traveler hears the local reply.")
                    return json.dumps({"narrative_event":text,"delta":{"advance_minutes":5}})
                if "Sub-Mind Council Update" in prompt:
                    return json.dumps({"inner_voices":[],"voice_options":[]})
                return "I ask about the local duty."
        actions=["I listen to the sailor."]
        def reader(_):
            if not actions:
                raise AssertionError("Unexpected human input")
            return actions.pop(0)
        session=open_rehearsal(*args,plan,resume,input_reader=reader,model=Model(),scope="synthetic",macro_attachment=macro_attachment)
        try:
            sim,resources,guard=session
            w=sim.ledger
            self.assertEqual(w.player_inventory,[])
            self.assertEqual(w.player_status,"Fixture: prior fatigue, not assessed as healthy.")
            self.assertEqual(w.clock_minutes,0)
            self.assertEqual(w.get_narrative_log(),[])
            self.assertEqual(sim.observation_queue.get_all()[w.player_name],[observation])
            self.assertEqual(set(w.all_npcs()),{"Моряк"})
            live=sim.roster.get_live_entity("Моряк")
            self.assertIsNotNone(live)
            self.assertIn("ONLY_A_FLASH",str(extract_entity_memories(live)))
            self.assertNotIn("OTHER_ACTOR_SECRET",str(extract_entity_memories(live)))
            self.assertNotIn("ONLY_A_FLASH",str(extract_entity_memories(sim.player_entity)))
            self.assertEqual(guard.physical.eligibility("Моряк","spark","world")["reason"],"injury_blocks_ability")
            self.assertEqual(guard.snapshot_routes(),[])
            initial=snapshot_local(session,scope="synthetic") if perception_enabled else None
            advance_world_step(sim,actor="Моряк",scope="synthetic")
            if perception_enabled:
                from integrations.adventure_migration_perception import review_visible_local,narrator_input
                from integrations.adventure_talemate_scene import _entry
                candidate=snapshot_local(session,scope="synthetic")
                entries=[e for e in w.get_narrative_log() if e["kind"] in ("npc_resolution","scene_resolution")]
                self.assertTrue(any(e["kind"]=="npc_resolution" and e["actor"]=="Моряк" for e in entries))
                ds=[{"id":e["id"],"hash":digest(_entry(e)),
                    "channel":"untranslated" if e["kind"]=="npc_resolution" else "omit",
                    "text":"The older stranger speaks unfamiliar words." if e["kind"]=="npc_resolution" else None,
                    "translated_from":None,"evidence":"Fixture independently reviewed perception"} for e in entries]
                r=review_visible_local(initial,candidate,*encounter,decisions=ds,reviewer="fixture",scope="synthetic")
                visible=narrator_input(initial,candidate,*encounter,r,scope="synthetic")
                self.assertEqual(visible["passages"],["The older stranger speaks unfamiliar words."])
                self.assertNotIn("Моряк",str(visible))
                self.assertNotIn("Sailor",str(visible))
                bad=[d|{"channel":"direct"} if d["channel"]=="untranslated" else d for d in ds]
                with self.assertRaises(ValueError):
                    review_visible_local(initial,candidate,*encounter,decisions=bad,reviewer="fixture",scope="synthetic")
            self.assertEqual(actions,["I listen to the sailor."])
            self.assertEqual(sim.player_steps_completed,0)
            self.assertFalse(any(e["kind"]=="player_action" for e in w.get_narrative_log()))
            self.assertTrue(any(e["actor"]=="Моряк" for e in w.get_narrative_log()))
            sim.play(max_steps=1,verbose=False)
            self.assertEqual(actions,[])
            self.assertEqual(sim.player_steps_completed,1)
            log=w.get_narrative_log()
            self.assertEqual([e["text"] for e in log if e["kind"]=="player_action"],["I listen to the sailor."])
            self.assertGreater(w.clock_minutes,0)
            self.assertEqual(w.player_location_id,"harbor")
            self.assertEqual(w.player_inventory,[])
            self.assertNotIn("storm-battered coastal skiff",str(log))
            self.assertNotIn("harbor writ",str(log))
            self.assertEqual(resources.ledger.stock("body:sailor","mana"),0)
            if macro_enabled:
                with self.assertRaises(ValueError):
                    snapshot_local(session,scope="synthetic")
                self.assertGreaterEqual(sync_local_macro(session,scope="synthetic"),1)
                self.assertEqual(sync_local_macro(session,scope="synthetic"),0)
            saved=snapshot_local(session,scope="synthetic")
            self.assertEqual("macro" in saved["packet"],macro_enabled)
            self.assertFalse(saved["packet"]["canonical_activation_allowed"])
            resumed=None
            next_actions=["I wait for the local reply."]
            try:
                if macro_enabled:
                    with self.assertRaises(ValueError):
                        restore_local(saved,*args,plan,resume,input_reader=lambda _:next_actions.pop(0),
                            model=Model(),scope="synthetic")
                resumed=restore_local(saved,*args,plan,resume,input_reader=lambda _:next_actions.pop(0),
                    model=Model(),scope="synthetic",macro_attachment=macro_attachment)
                restored=resumed[0]
                self.assertEqual(restored.ledger.get_narrative_log(),log)
                self.assertEqual(restored.player_steps_completed,1)
                self.assertEqual(restored.ledger.clock_minutes,w.clock_minutes)
                self.assertIn("ONLY_A_FLASH",str(extract_entity_memories(restored.roster.get_live_entity("Моряк"))))
                self.assertEqual(resumed[2].physical.eligibility("Моряк","spark","world")["reason"],"injury_blocks_ability")
                restored.play(max_steps=2,verbose=False)
                self.assertEqual(next_actions,[])
                self.assertEqual(restored.player_steps_completed,2)
                self.assertEqual([e["text"] for e in restored.ledger.get_narrative_log() if e["kind"]=="player_action"],
                    ["I listen to the sailor.","I wait for the local reply."])
                self.assertEqual(sim.player_steps_completed,1)
                if macro_enabled:
                    self.assertGreaterEqual(sync_local_macro(resumed,scope="synthetic"),1)
                    next_save=snapshot_local(resumed,scope="synthetic")
                    self.assertEqual(next_save["packet"]["macro"]["minute"],restored.ledger.clock_minutes)
                    self.assertGreater(next_save["packet"]["macro"]["cycle"],saved["packet"]["macro"]["cycle"])
                    self.assertEqual(sim._edward_migration_macro.cycle,saved["packet"]["macro"]["cycle"])
                    self.assertNotIn("League",str(extract_entity_memories(restored.roster.get_live_entity("Моряк"))))
            finally:
                if resumed: close_rehearsal(resumed)
        finally:
            close_rehearsal(session)


    def test_native_reviewed_queue_holds_raw_observations_until_recipient_review(self):
        import json
        from examples.adventure import runner
        from examples.adventure.roster_manager import extract_entity_memories
        from integrations.canon_migration_plan import prepare_plan
        from integrations.canon_migration_perception import candidates,review_encounter,bind_encounter
        from integrations.adventure_migration_session import (review_resume,open_rehearsal,close_rehearsal,
            snapshot_local,restore_local)
        from integrations.adventure_turn_review import advance_world_step
        from test_canon_migration_plan import fixture_inputs
        args,placements=fixture_inputs(include_perception=True)
        c,i,_,_,_=args
        plan=prepare_plan(*args,placements=placements,reviewer="fixture")
        src=candidates(c,i)
        row=next(a for a in src["packet"]["candidates"] if a["actor"]=="n1")
        reviewed=review_encounter(c,i,src,decisions=[{"actor":"n1","candidate_hash":digest(row),
            "public_label":"Older stranger","name_known":False,"access":"same_room",
            "comprehension":"translation_required","translation_sources":[],
            "evidence":"Fixture: unresolved language"}],reviewer="fixture")
        encounter={"source":src,"binding":bind_encounter(c,i,plan,src,reviewed,scope="synthetic")}
        resume=review_resume(plan,observation="The stranger is nearby.",inventory=[],
            status="Fixture: tired.",evidence="Fixture stopped boundary",reviewer="fixture",scope="synthetic")
        class Model(runner.RichLocalMockModel):
            def sample_text(self,prompt,**kwargs):
                if "Putative Action by" in prompt:
                    return json.dumps({"narrative_event":"The stranger raises a hand.",
                        "delta":{"advance_minutes":5}})
                if "Sub-Mind Council Update" in prompt:
                    return json.dumps({"inner_voices":[],"voice_options":[]})
                return "I raise my hand."
        def reader(_):
            raise AssertionError("Unexpected human input")
        session=open_rehearsal(*args,plan,resume,input_reader=reader,model=Model(),
            scope="synthetic",encounter=encounter)
        resumed=None
        try:
            sim,_,_=session
            q=sim.observation_queue
            inbox=sim._edward_reviewed_observations
            name=sim.ledger.player_name
            q.add(name,"Моряк says RAW_PRIVATE_478.",())
            q.add("Моряк","UNHEARD_SECRET_478",())
            self.assertEqual(q.get_all().get(name),["The stranger is nearby."])
            self.assertFalse(q.get_all().get("Моряк"))
            with self.assertRaises(ValueError):
                advance_world_step(sim,actor="Моряк",scope="synthetic")
            with self.assertRaises(ValueError):
                sim.play(max_steps=1,verbose=False)
            self.assertEqual(sim.player_steps_completed,0)
            self.assertEqual(sim.ledger.clock_minutes,0)
            def decisions(box):
                return [{"id":r["id"],"source_hash":digest(r),"recipient":r["recipient"],
                    "decision":"deliver" if r["recipient"]==name else "omit",
                    "text":"The older stranger speaks unfamiliar words." if r["recipient"]==name else None,
                    "evidence":"Fixture independent per-recipient review"} for r in box.snapshot()["pending"]]
            rows=decisions(inbox)
            with self.assertRaises(ValueError):
                inbox.review(decisions=[rows[0]|{"text":"Моряк speaks."},rows[1]],reviewer="fixture")
            receipt=inbox.review(decisions=rows,reviewer="fixture")
            self.assertEqual(inbox.deliver(receipt),2)
            self.assertEqual(q.get_all()[name],["The stranger is nearby.","The older stranger speaks unfamiliar words."])
            with self.assertRaises(ValueError):
                inbox.deliver(receipt)
            # Original topic subscription and resolver use the same held
            # queue. Nothing from the new raw messages is approved yet.
            q.add("Моряк","APPROVED_CUE_478",())
            row=inbox.snapshot()["pending"][0]
            accepted=inbox.review(decisions=[{"id":row["id"],"source_hash":digest(row),
                "recipient":"Моряк","decision":"deliver","text":"APPROVED_CUE_478",
                "evidence":"Fixture witnessed cue"}],reviewer="fixture")
            inbox.deliver(accepted)
            advance_world_step(sim,actor="Моряк",scope="synthetic")
            memory=str(extract_entity_memories(sim.roster.get_live_entity("Моряк")))
            self.assertIn("APPROVED_CUE_478",memory)
            self.assertNotIn("UNHEARD_SECRET_478",memory)
            self.assertNotIn("RAW_PRIVATE_478",str(q.get_all()))
            q.add(name,"SECOND_PRIVATE_478",())
            saved=snapshot_local(session,scope="synthetic")
            self.assertEqual(saved["packet"]["observation_quarantine"],inbox.snapshot())
            with self.assertRaises(ValueError):
                restore_local(saved,*args,plan,resume,input_reader=reader,model=Model(),scope="synthetic")
            resumed=restore_local(saved,*args,plan,resume,input_reader=reader,model=Model(),
                scope="synthetic",encounter=encounter)
            restored=resumed[0]._edward_reviewed_observations
            self.assertEqual(restored.snapshot(),inbox.snapshot())
            self.assertEqual(resumed[0].observation_queue.get_all(),q.get_all())
            with self.assertRaises(ValueError):
                advance_world_step(resumed[0],actor="Моряк",scope="synthetic")
            self.assertNotIn("SECOND_PRIVATE_478",str(resumed[0].observation_queue.get_all()))
            self.assertIn("SECOND_PRIVATE_478",str(restored.snapshot()))
            self.assertEqual(resumed[0].player_steps_completed,0)
        finally:
            if resumed: close_rehearsal(resumed)
            close_rehearsal(session)
