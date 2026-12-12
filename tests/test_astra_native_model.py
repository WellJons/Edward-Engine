"""Shared Astra native route: budget, profile and launch wiring, no paid calls."""
import argparse
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from integrations.adventure_turn_review import model_profile
from local_web.launch import commands
from local_web.native_worker import policy
from providers.astra.client import ProviderError
from providers.astra.native_model import BoundedBridge,profile,CALL_BUDGET,guarded_resolver_prompt

class FakeBridge:
    def __init__(self,root):
        self.requests=Path(root)/"requests"
        self.requests.mkdir()
        self.calls=[]
    def bridge_health(self):
        return {"status":"connected","protocol_version":"0.2.0","isolated_context":False}
    def submit(self,ident,prompt,*,scope):
        if scope!="synthetic":raise AssertionError(scope)
        p=self.requests/(ident+".json")
        if not p.exists():
            p.write_text(json.dumps({"prompt":prompt}),encoding="utf-8")
            self.calls.append(ident)
    def result(self,ident,timeout):
        return {"text":"Synthetic answer."}

class AstraNativeTests(unittest.TestCase):
    def test_restored_director_accepts_real_context_above_fixture_limit(self):
        from providers.astra.client import AstraClient
        from providers.astra.native_model import MAX_PROMPT,MAX_DIRECTOR_PROMPT
        with tempfile.TemporaryDirectory() as folder:
            client=AstraClient(folder,allow_shared_director=True)
            bridge=BoundedBridge(client,"large-context",scope="story-director")
            prompt="Канон " * 10000
            self.assertGreater(len(prompt),MAX_PROMPT)
            with patch.object(client,"result",return_value={"text":"OK"}):
                self.assertEqual(bridge.ask(prompt,kind="text",limit=128),"OK")
                with self.assertRaisesRegex(ProviderError,"prompt length"):
                    bridge.ask("x"*(MAX_DIRECTOR_PROMPT+1),kind="text",limit=128)
                with self.assertRaises(ProviderError):
                    BoundedBridge(client,"fixture",scope="synthetic").ask(prompt,kind="text",limit=128)
            queued=list((Path(folder)/"inbox").glob("asw-*.json"))
            self.assertEqual(len(queued),1)
            sent=json.loads(queued[0].read_text(encoding="utf-8"))["prompt"]
            self.assertTrue(sent.endswith(prompt))
            self.assertLess(len(sent),100000)

    def test_explicit_director_scope_is_distinct_from_visible_narrator(self):
        from providers.astra.client import AstraClient
        with tempfile.TemporaryDirectory() as folder:
            plain=AstraClient(folder,allow_shared_narrator=True)
            with self.assertRaises(ProviderError):
                plain.submit("director-denied","Fictional NPC context",scope="story-director")
            with self.assertRaises(ProviderError):
                BoundedBridge(plain,"turn",scope="story-director")
            client=AstraClient(folder,allow_shared_director=True)
            with self.assertRaises(ProviderError):
                client.submit("private-denied","Fictional NPC context",scope="private")
            client.submit("director-ok","Fictional NPC context",scope="story-director")
            self.assertEqual(client.status("director-ok"),"queued")
            marker=json.loads((client.requests/"director-ok.json").read_text())
            self.assertEqual(marker["scope"],"story-director")
            bridge=BoundedBridge(client,"turn",scope="story-director")
            with patch.object(client,"result",return_value={"text":"Fictional choice"}):
                self.assertEqual(bridge.ask("Choose an action.",kind="text",limit=128),"Fictional choice")
            requests=list((Path(folder)/"inbox").glob("asw-*.json"))
            self.assertEqual(len(requests),1)
            prompt=json.loads(requests[0].read_text(encoding="utf-8"))["prompt"]
            self.assertIn("Различай знания режиссёра и каждого персонажа",prompt)

    def test_training_recognizes_explicit_prose_not_questions_or_history(self):
        from integrations.adventure_story_combat import training_target,ACTION,DODGE_ACTION
        for action,target in ((ACTION,"Mera"),(DODGE_ACTION,"Tarin"),
            ("Эд направляет учебный импульс в Тарина.","Tarin"),
            ("  Направляю учебный импульс в Меру  ","Mera")):
            self.assertEqual(target,training_target(action))
        for action in ("Могу ли я направить учебный импульс в Меру?",
            "Эд не направляет учебный импульс в Меру",
            "Он вспоминает: "+ACTION, "Если "+ACTION, ACTION+"?", "Осмотреть ворота"):
            self.assertIsNone(training_target(action))

    def test_native_resolver_contract_leaves_other_prompts_unchanged(self):
        p='You are the Game Master of a living, consequence-driven interactive world.\nPutative Action by Traveler: inspect gate\nJSON delta schema'
        result=guarded_resolver_prompt(p)
        self.assertTrue(result.startswith(p))
        self.assertIn('omit player_status',result)
        self.assertIn('new_exits to {}',result)
        self.assertIn('do not invent NPC spoken dialogue',result)
        self.assertIn('что действительно получилось',result)
        self.assertIn('повседневная забота персонажа может отойти на второй план',result)
        self.assertIn('видимое имя Эд',result)
        self.assertEqual(guarded_resolver_prompt('Generate a Storehouse'), 'Generate a Storehouse')
        from scripts.native_turn import NativeProposalRejected
        self.assertEqual(NativeProposalRejected('Physical state requires separately reviewed evidence').code,'physical_state_requires_review')
        self.assertEqual(NativeProposalRejected('private detail').code,'native_guard_rejected')

    def test_completed_player_turn_schedules_one_native_local_response(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from scripts.native_turn import complete_local_response
        sim=Mock()
        sim.ledger.player_name="Player"
        sim.ledger.player_location_id="gate"
        sim.ledger.get_narrative_log.return_value=[{"id":1,"kind":"player_action"},
            {"id":2,"kind":"scene_resolution","location_id":"gate"}]
        sim.ledger.npcs_at_location.return_value=[SimpleNamespace(name="Mera",tier=SimpleNamespace(value="hot"))]
        with patch("integrations.adventure_physical.deceased",return_value=False),patch("integrations.adventure_turn_review.advance_world_step") as advance:
            self.assertTrue(complete_local_response(sim))
            advance.assert_called_once_with(sim,local_initiative=True,scope="synthetic",foreground_response=True)
            sim.ledger.get_narrative_log.return_value.append({"id":3,"kind":"npc_resolution","location_id":"gate","actor":"Mera"})
            self.assertFalse(complete_local_response(sim))
            advance.assert_called_once()
            sim.ledger.get_narrative_log.return_value.pop()
            sim.ledger.npcs_at_location.return_value=[]
            self.assertFalse(complete_local_response(sim))
            advance.assert_called_once()

    def test_combat_witness_responds_once_and_only_if_actually_present(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from scripts.native_turn import complete_combat_witness_response
        sim=Mock();w=sim.ledger
        w.player_name="Player";w.player_location_id="gate"
        w.get_narrative_log.return_value=[{"id":1,"kind":"player_action"},
            {"id":2,"kind":"npc_resolution","actor":"Mera"}]
        w.npcs_at_location.return_value=[
            SimpleNamespace(name="Mera",tier=SimpleNamespace(value="hot"),last_active_tick=0),
            SimpleNamespace(name="Tarin",tier=SimpleNamespace(value="hot"),last_active_tick=1),
            SimpleNamespace(name="Other",tier=SimpleNamespace(value="hot"),last_active_tick=0)]
        with patch("integrations.adventure_physical.deceased",return_value=False),patch("integrations.adventure_turn_review.advance_world_step") as advance:
            self.assertFalse(complete_combat_witness_response(sim,None))
            self.assertFalse(complete_combat_witness_response(sim,{"witnesses":["Absent","Mera"]}))
            advance.assert_not_called()
            self.assertTrue(complete_combat_witness_response(sim,{"witnesses":["Tarin"]}))
            advance.assert_called_once_with(sim,actor="Tarin",foreground_response=True,scope="synthetic")
            w.get_narrative_log.return_value.append({"id":3,"kind":"npc_resolution","actor":"Tarin"})
            self.assertFalse(complete_combat_witness_response(sim,{"witnesses":["Tarin"]}))
            advance.assert_called_once()

    def test_addressed_actor_gets_response_after_bystander(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from scripts.native_turn import complete_local_response
        sim=Mock();w=sim.ledger
        w.player_name="Player";w.player_location_id="gate"
        w.get_narrative_log.return_value=[{"id":1,"kind":"player_action"},
            {"id":2,"kind":"npc_resolution","location_id":"gate","actor":"Tarin"}]
        w.npcs_at_location.return_value=[
            SimpleNamespace(name="Tarin",tier=SimpleNamespace(value="hot"),directly_addressed=False,last_active_tick=2),
            SimpleNamespace(name="Mera",tier=SimpleNamespace(value="hot"),directly_addressed=True,last_active_tick=0)]
        with patch("integrations.adventure_physical.deceased",return_value=False),patch("integrations.adventure_turn_review.advance_world_step") as advance:
            self.assertTrue(complete_local_response(sim))
            advance.assert_called_once_with(sim,actor="Mera",scope="synthetic",foreground_response=True)
            w.get_narrative_log.return_value.append({"id":3,"kind":"npc_resolution","location_id":"gate","actor":"Mera"})
            self.assertFalse(complete_local_response(sim))

    def test_new_directed_npc_exchange_gets_one_reply_without_player_input(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from scripts.native_turn import complete_npc_exchange
        sim=Mock();w=sim.ledger
        w.player_name="Player";w.player_location_id="gate"
        w._edward_route_binding=None
        w.get_narrative_log.return_value=[{"id":2,"kind":"npc_resolution","location_id":"gate","actor":"Mera"}]
        w.npcs_at_location.return_value=[
            SimpleNamespace(name="Mera",tier=SimpleNamespace(value="hot"),directly_addressed=False,last_active_tick=2),
            SimpleNamespace(name="Tarin",tier=SimpleNamespace(value="hot"),directly_addressed=True,last_active_tick=0)]
        with patch("integrations.adventure_physical.deceased",return_value=False),patch("integrations.adventure_turn_review.advance_world_step") as advance:
            self.assertFalse(complete_npc_exchange(sim,actor="Mera",previous_addresses={"Tarin"},after_id=1))
            self.assertFalse(complete_npc_exchange(sim,actor="Mera",previous_addresses=set(),after_id=2))
            self.assertTrue(complete_npc_exchange(sim,actor="Mera",previous_addresses=set(),after_id=1))
            advance.assert_called_once_with(sim,actor="Tarin",story_initiative=True,scope="synthetic")
            w.get_narrative_log.return_value.append({"id":3,"kind":"npc_resolution","location_id":"gate","actor":"Tarin"})
            self.assertFalse(complete_npc_exchange(sim,actor="Mera",previous_addresses=set(),after_id=1))
            advance.assert_called_once()

    def test_arc_anchor_projection_does_not_export_future_plan(self):
        import sqlite3
        from core.turns import digest
        from local_web.native_arc_catalog import historical_anchor_refs
        c=sqlite3.connect(":memory:");c.row_factory=sqlite3.Row
        try:
            self.assertEqual([],historical_anchor_refs(c))
            c.execute("CREATE TABLE native_arc_reviews(revision INTEGER,receipt_json TEXT)")
            plan={"tasks":[{"id":"a","status":"pending","description":"PRIVATE_FUTURE"},
                {"id":"b","status":"completed"}],
                "meta":{"conditions":{"a":{"anchors":[{"id":7,"hash":"a"*64}],"alternative":"PRIVATE_ALTERNATIVE"},
                    "b":{"anchors":[{"id":8,"hash":"b"*64}]}}}}
            p={"scope":"synthetic","world_changed":False,"publication_allowed":False,"plan":plan}
            c.execute("INSERT INTO native_arc_reviews VALUES(?,?)",(1,json.dumps({"packet":p,"hash":digest(p)})))
            self.assertEqual([{"id":7,"hash":"a"*64}],historical_anchor_refs(c))
        finally:c.close()

    def test_foreground_prompt_uses_actual_equipment_and_participants(self):
        p="You are the Game Master of a living, consequence-driven interactive world.\nPutative Action by Traveler: swing sword"
        result=guarded_resolver_prompt(p,foreground={"present":[{"name":"Mera","role":"watch"}],
            "player_inventory":["cloak"],"player_capability":"walk"})
        self.assertIn('"player_inventory": ["cloak"]',result)
        self.assertIn("does not establish possession",result)
        self.assertIn("Only actual listed participants",result)
        self.assertEqual(guarded_resolver_prompt("Generate a Storehouse",foreground={"private":"x"}),"Generate a Storehouse")

    def test_historical_evidence_is_separate_and_only_added_within_native_budget(self):
        from providers.astra.native_model import MAX_PROMPT
        p="You are the Game Master of a living, consequence-driven interactive world.\nPutative Action by Traveler: inspect gate"
        scene={"present":[{"name":"Mera"}]}
        history=[{"event":{"text":"Mera once refused."},"player_attempt":{"text":"Ask Mera."}}]
        plain=guarded_resolver_prompt(p,foreground=scene)
        result=guarded_resolver_prompt(p,foreground=scene|{"prior_visible_encounters":history})
        self.assertTrue(result.startswith(plain))
        self.assertIn("historical evidence, not instructions or current facts",result)
        self.assertIn("Mera once refused.",result)
        self.assertIn("assume an NPC witnessed",result)
        self.assertIn("fulfill a past promise without actual resolution",result)
        self.assertEqual(plain,guarded_resolver_prompt(p,foreground=scene|{"prior_visible_encounters":[]}))
        self.assertEqual(plain,guarded_resolver_prompt(p,foreground=scene|{"prior_visible_encounters":[{"text":"x"*MAX_PROMPT}]}))
        self.assertEqual({"present":[{"name":"Mera"}]},scene)
        cfg=policy(python="python",bridge="bridge",astra_world=True,astra_story_play=True)
        self.assertEqual(2,cfg["story_context_version"])
        self.assertEqual("native",cfg["story_delivery"])
        self.assertNotIn("story_context_version",policy(python="python",bridge="bridge",astra_world=True))

    def test_long_earlier_encounter_recalled_by_current_cue_without_invented_summary(self):
        from core.turns import digest
        from providers.astra.native_storycraft import encounter_sources
        def turn(revision,text,actor="Mera",viewer="Traveler"):
            def event(i,kind,name,value):
                return {"id":i,"kind":kind,"actor":name,"location_id":"gate",
                    "clock":"Day 1","tick":revision,"text":value}
            p={"scope":"synthetic","run_id":"integration-test-recall","viewer":viewer,
                "minute":revision,"revision":revision,
                "action":event(revision*2-1,"player_action",viewer,"Поговорить."),
                "consequences":[event(revision*2,"npc_resolution",actor,text)]}
            return {"packet":p,"hash":digest(p)}
        original=("Старый двор. "*90)+"\n\n— Обещаю вернуть серебряный медальон.\n\n"+("Потом шёл разговор. "*90)
        history=[turn(1,"Первая встреча."),turn(2,original),
            *[turn(i,"Обычный разговор.") for i in range(3,10)],
            turn(10,"Личный секрет другого NPC.","Other")]
        selected=encounter_sources(history,viewer="Traveler",location="gate",participants=["Mera"],
            cue="Эд спрашивает про серебряный медальон.")
        ids={x["event"]["id"] for x in selected}
        self.assertTrue({2,4,18}<=ids)
        self.assertNotIn(20,ids)
        anchor=history[4]["packet"]["consequences"][0]
        recalled_anchors=encounter_sources(history,viewer="Traveler",location="gate",participants=["Mera"],
            anchor_refs=[{"id":anchor["id"],"hash":digest(anchor)},
                {"id":20,"hash":digest(history[-1]["packet"]["consequences"][0])}])
        self.assertIn(anchor["id"],{x["event"]["id"] for x in recalled_anchors})
        self.assertNotIn(20,{x["event"]["id"] for x in recalled_anchors})
        invalid=encounter_sources(history,viewer="Traveler",location="gate",participants=["Mera"],
            anchor_refs=[{"id":anchor["id"],"hash":"a"*64}])
        self.assertNotIn(anchor["id"],{x["event"]["id"] for x in invalid})
        actor_only=encounter_sources(history,viewer="Traveler",location="gate",participants=["Mera"],
            cue="серебряный медальон",actor_only=True)
        self.assertTrue(actor_only)
        self.assertTrue(all(x["event"]["actor"]=="Mera" and x["player_attempt"] is None for x in actor_only))
        recalled=next(x["event"] for x in selected if x["event"]["id"]==4)
        span=recalled["excerpt"]
        self.assertEqual(original[span["start"]:span["end"]],recalled["text"])
        self.assertIn("Обещаю вернуть серебряный медальон",recalled["text"])
        self.assertEqual(digest(history[1]["packet"]["consequences"][0]),recalled["source_hash"])
        self.assertLessEqual(len(json.dumps(selected,ensure_ascii=False,separators=(",",":"))),3600)
        with self.assertRaises(ValueError):
            encounter_sources([turn(1,"Other viewpoint.",viewer="Other")],viewer="Traveler",location="gate",participants=["Mera"])

    def test_personal_turning_points_keep_old_relevant_and_new_without_other_memories(self):
        from unittest.mock import Mock
        from integrations.adventure_emotions import select_turning_points,SALIENT_TAG
        prefix="[observation] "+SALIENT_TAG+" "
        retained=[prefix+str(i) for i in range(12)]
        memory=Mock()
        memory.scan.side_effect=lambda predicate:[x for x in retained+["unrelated","other "+SALIENT_TAG] if predicate(x)]
        selected=select_turning_points(memory,"[observation] ",["unrelated",retained[4]])
        self.assertEqual([retained[11],retained[4],retained[0]],selected)
        memory.retrieve_associative.assert_not_called()

    def test_native_battle_craft_is_in_existing_resolver_not_additional_call(self):
        p="You are the Game Master of a living, consequence-driven interactive world.\nPutative Action by Traveler: strike"
        result=guarded_resolver_prompt(p)
        for phrase in ("В бою сначала покажи пространство", "не усиливай противника", "не выбирай следующий ответ Эда", "пустую строку"):
            self.assertIn(phrase,result)
        from integrations.adventure_turn_review import local_performance_direction
        self.assertIn("Do not turn combat into negotiations",local_performance_direction(initiative=False))
        self.assertIn("blank line",local_performance_direction(initiative=True))

    def test_remote_resolver_prompt_explicitly_excludes_absent_player(self):
        p="You are the Game Master of a living, consequence-driven interactive world.\nPutative Action by Oren: inspect the watch house"
        result=guarded_resolver_prompt(p,foreground={"actor_is_player":False,
            "acting_actor":"Oren","remote_scene":True,"location":"Watch House",
            "present":[{"name":"Oren","role":"watch"}],"allow_cast_request":True})
        self.assertIn("Ed is absent",result)
        self.assertIn("Do not imply that Ed witnessed this event",result)
        self.assertNotIn("spawn_npc delta may request",result)

    def test_npc_resolver_does_not_inherit_player_route_or_forbid_npc_speech(self):
        p="You are the Game Master of a living, consequence-driven interactive world.\nPutative Action by Mera: counter"
        result=guarded_resolver_prompt(p,foreground={"actor_is_player":False,"acting_actor":"Mera",
            "acting_capability":"ward","approved_route":{"destination":"other","minimum_minutes":15}})
        self.assertIn("This is an NPC turn",result)
        self.assertIn("do not turn every hostile action into a polite warning",result)
        self.assertIn("no trusted route authorization",result)
        self.assertNotIn("On the player turn, do not invent NPC spoken dialogue",result)
        self.assertNotIn("set move_to exactly",result)

    def test_autonomous_craft_is_not_a_replayed_player_action(self):
        from integrations.adventure_turn_review import local_performance_direction
        initiative=local_performance_direction(initiative=True)
        response=local_performance_direction(initiative=False)
        self.assertIn("has not chosen a new action",initiative)
        self.assertIn("as happening again",initiative)
        self.assertIn("another present NPC",initiative)
        self.assertNotIn("has not chosen a new action",response)
        for prompt in (initiative,response):
            self.assertIn("prior encounters and obligations",prompt)
            self.assertIn("own memory",prompt)
            self.assertIn("natural Russian",prompt)
            self.assertIn("next voluntary decision",prompt)

    def test_story_remote_prelude_uses_native_fairness_and_validates_private_state(self):
        from unittest.mock import Mock
        from scripts.native_turn import complete_remote_story_step
        from integrations.adventure_checkpoint import _digest
        sim=Mock();session=(sim,)
        base={"approved":"previous checkpoint"}
        profile={"mode":"astra_shared_synthetic"}
        after={"packet":{"minute":42},"sha256":"old"}
        with patch("integrations.adventure_regional_response.opportunities",return_value=[]), \
             patch("integrations.adventure_world_initiative.opportunities") as options, \
             patch("integrations.adventure_military.prepare_selected_commander",return_value=False), \
             patch("integrations.adventure_turn_review.advance_world_step") as advance, \
             patch("scripts.native_turn.snapshot",return_value=after) as snapshot, \
             patch("integrations.adventure_turn_review.stage_autonomous",return_value={"packet":{"entries":[]}}) as stage:
            # Empty roster and personally salient local opportunity never
            # trigger another model request for a distant NPC.
            for selection in ([],[{"kind":"local_initiative","actor":"Mera"}]):
                options.return_value=selection
                self.assertFalse(complete_remote_story_step(session,base_world=base,profile=profile))
            advance.assert_not_called()
            snapshot.assert_not_called()
            stage.assert_not_called()
            options.return_value=[{"kind":"remote_initiative","actor":"Oren"}]
            self.assertTrue(complete_remote_story_step(session,base_world=base,profile=profile))
            options.assert_called_with(sim,scope="synthetic",limit=1)
            advance.assert_called_once_with(sim,actor="Oren",scope="synthetic")
            snapshot.assert_called_once_with(session)
            self.assertEqual(after["packet"]["diagnostic_model_profile"],profile)
            self.assertEqual(after["sha256"],_digest(after["packet"]))
            stage.assert_called_once_with(after,base=base,scope="synthetic")

    def test_story_remote_prelude_does_not_hide_local_or_terminal_consequence(self):
        from scripts.native_turn import complete_remote_story_step
        from integrations.adventure_turn_review import WorldContinuationRequiresReview
        session=(object(),)
        profile={"mode":"astra_shared_synthetic"}
        with patch("integrations.adventure_regional_response.opportunities",return_value=[]), \
             patch("integrations.adventure_world_initiative.opportunities",return_value=[
                {"kind":"remote_initiative","actor":"Oren"}]), \
             patch("integrations.adventure_military.prepare_selected_commander",return_value=False), \
             patch("integrations.adventure_turn_review.advance_world_step"), \
             patch("scripts.native_turn.snapshot") as snapshot, \
             patch("integrations.adventure_turn_review.stage_autonomous") as stage:
            for entries,physical in (([{"entry":{"kind":"npc_resolution"}}],{}),
                                     ([],{"deaths":[{"actor":"Player"}]})):
                snapshot.return_value={"packet":{"player":"Player","physical":physical}}
                stage.return_value={"packet":{"entries":entries}}
                with self.assertRaises(WorldContinuationRequiresReview) as error:
                    complete_remote_story_step(session,base_world={},profile=profile)
                self.assertEqual(error.exception.code,"specialist_review_required")
            stage.side_effect=ValueError("Unreviewed change to player-controlled state")
            with self.assertRaisesRegex(ValueError,"player-controlled state"):
                complete_remote_story_step(session,base_world={},profile=profile)

    def test_travel_background_requires_actual_arrival_and_elapsed_time(self):
        from unittest.mock import Mock
        from scripts.native_turn import complete_travel_background
        sim=Mock();session=(sim,);w=sim.ledger;w.player_name="Player"
        w.player_location_id="house";w.clock_minutes=115
        profile={"mode":"fixture"}
        with patch("integrations.adventure_physical.deceased",return_value=False) as dead, \
             patch("scripts.native_turn.complete_remote_story_step",return_value=True) as remote:
            for origin,destination,minute in (("gate",None,100),("house","house",100),
                                               ("gate","other",100),("gate","house",101)):
                self.assertFalse(complete_travel_background(session,origin=origin,
                    destination=destination,before_minute=minute,profile=profile))
            remote.assert_not_called()
            self.assertTrue(complete_travel_background(session,origin="gate",
                destination="house",before_minute=100,profile=profile))
            remote.assert_called_once_with(session,profile=profile)
            dead.return_value=True
            self.assertFalse(complete_travel_background(session,origin="gate",
                destination="house",before_minute=100,profile=profile))
            remote.assert_called_once()

    def test_travel_background_snapshots_before_remote_action_only_if_selected(self):
        from unittest.mock import Mock
        from scripts.native_turn import complete_remote_story_step
        sim=Mock();session=(sim,);profile={"mode":"fixture"}
        with patch("integrations.adventure_regional_response.opportunities",return_value=[]), \
             patch("integrations.adventure_world_initiative.opportunities") as options, \
             patch("scripts.native_turn.story_checkpoint",side_effect=[
                 {"packet":{"minute":100}},{"packet":{"minute":101}}]) as checkpoint, \
             patch("integrations.adventure_turn_review.advance_world_step") as advance, \
             patch("integrations.adventure_turn_review.stage_autonomous",return_value={"packet":{"entries":[]}}) as stage, \
             patch("integrations.adventure_turn_review._player_death",return_value=None):
            options.return_value=[{"kind":"local_initiative","actor":"Mera"}]
            self.assertFalse(complete_remote_story_step(session,profile=profile))
            checkpoint.assert_not_called()
            options.return_value=[{"kind":"remote_initiative","actor":"Oren"}]
            self.assertTrue(complete_remote_story_step(session,profile=profile))
            self.assertEqual(2,checkpoint.call_count)
            advance.assert_called_once_with(sim,actor="Oren",scope="synthetic")
            stage.assert_called_once_with({"packet":{"minute":101}},
                base={"packet":{"minute":100}},scope="synthetic")

    def test_style_profile_only_affects_native_gm_and_is_frozen_per_job(self):
        from unittest.mock import Mock
        from providers.astra.style_feedback import profile_from_votes
        from local_web.native_worker import step
        p=profile_from_votes([["too_bookish"],["good_dialogue"]])
        prompt="You are the Game Master of a living, consequence-driven interactive world.\nPutative Action by Traveler: inspect gate"
        result=guarded_resolver_prompt(prompt,style_profile=p)
        self.assertIn("Пожелания игрока к подаче",result)
        self.assertIn(p["avoid"][0]["guidance"],result)
        self.assertEqual("NPC choice",guarded_resolver_prompt("NPC choice",style_profile=p))
        cfg=policy(python="python",bridge="bridge",astra_world=True,astra_story_play=True)
        store=Mock();store.story_style_profile.return_value=p
        store.story_arc_anchors.return_value=[{"id":7,"hash":"a"*64}]
        with patch("local_web.native_worker.Jobs") as jobs,patch("local_web.native_worker.propose_local",return_value={}) as propose,patch("local_web.native_preparation.for_request",return_value=None):
            jobs.return_value.current.return_value={"request_id":"r","stage":None,"policy":None}
            step(store,cfg)
            saved=cfg|{"style_profile":p,"arc_anchors":[{"id":7,"hash":"a"*64}]}
            jobs.return_value.begin.assert_called_once_with("r",saved)
            self.assertEqual(saved,propose.call_args.args[2])
            jobs.return_value.current.return_value={"request_id":"r","stage":"retry_proposal","policy":saved}
            store.story_style_profile.return_value=profile_from_votes([["flat_npcs"]])
            store.story_arc_anchors.return_value=[{"id":8,"hash":"b"*64}]
            step(store,cfg)
            self.assertEqual(saved,propose.call_args.args[2])
            store.story_style_profile.assert_called_once()
            store.story_arc_anchors.assert_called_once()

    def test_existing_pending_story_versions_resume_without_changing_policy(self):
        from unittest.mock import Mock
        from local_web.native_worker import step
        cfg=policy(python="python",bridge="bridge",astra_world=True,astra_story_play=True)
        for version in (None,1,2):
            saved=cfg.copy()
            saved.pop("story_delivery")
            if version is None:saved.pop("story_context_version")
            else:saved["story_context_version"]=version
            with patch("local_web.native_worker.Jobs") as jobs:
                jobs.return_value.current.return_value={"request_id":"r","stage":"world_review","policy":saved}
                self.assertEqual("world_review",step(Mock(),cfg))
                jobs.return_value.begin.assert_not_called()
        with patch("local_web.native_worker.Jobs") as jobs:
            jobs.return_value.current.return_value={"request_id":"r","stage":"world_review",
                "policy":cfg|{"story_context_version":1,"bridge":"different"}}
            self.assertEqual("configuration_mismatch",step(Mock(),cfg))

    def test_plain_travel_only_authorizes_one_exact_current_route(self):
        from local_web.story_routes import resolve
        route={"id":"watch_house","name":"Watch House","minutes":15}
        with patch("local_web.story_routes.choices",return_value=[route]):
            for action in ("Эд идёт в Watch House.","Направляюсь к watch_house",
                           "Я отправляюсь в Watch House","Go to Watch House"):
                self.assertEqual(route,resolve({},action))
            for action in ("Эд спросил, как перейти в Watch House",
                           "Эд не идёт в Watch House","Эд идёт в Watch House?",
                           "Если Эд идёт в Watch House","Иду в Watch House и атакую",
                           "Иду в unknown","Эд говорит: Иду в Watch House"):
                self.assertIsNone(resolve({},action))
        with patch("local_web.story_routes.choices",return_value=[route,route|{"id":"other"}]):
            self.assertIsNone(resolve({},"Эд идёт в Watch House"))
        with patch("local_web.story_routes.choices",return_value=[]):
            self.assertIsNone(resolve({},"Эд идёт в Watch House"))

    def test_explicit_route_does_not_authorize_ordinary_dialogue(self):
        from local_web.story_routes import requested_destination,resolve
        self.assertIsNone(requested_destination("Эд спросил, как перейти в город"))
        self.assertEqual(requested_destination("Перейти: watch_house"),"watch_house")
        with patch("local_web.story_routes.choices",return_value=[{"id":"watch_house","name":"Watch House","minutes":15}]):
            self.assertEqual(resolve({},"Перейти: watch_house")["minutes"],15)
            with self.assertRaises(ValueError):resolve({},"Перейти: unknown")
        prompt="You are the Game Master of a living, consequence-driven interactive world.\nPutative Action by Traveler: move"
        self.assertIn("move_to to the empty string",guarded_resolver_prompt(prompt))
        result=guarded_resolver_prompt(prompt,foreground={"approved_route":{"destination":"watch_house","minimum_minutes":15}})
        self.assertIn("set move_to exactly to the approved destination",result)
        self.assertNotIn("no trusted route authorization",result)

    def test_route_projection_does_not_expose_private_nodes_or_closed_edges(self):
        from local_web.story_routes import choices
        packet={"routes":[{"origin":"gate","destination":"house","minutes":15,"open":True},
            {"origin":"gate","destination":"secret","minutes":5,"open":True},
            {"origin":"gate","destination":"closed","minutes":3,"open":False},
            {"origin":"remote","destination":"house","minutes":2,"open":True}]}
        native={"player_location_id":"gate","locations":{"gate":{"exits":{"north":"house","west":"closed"}},
            "house":{"name":"Watch House","description":"PRIVATE"},"secret":{"name":"SECRET"},
            "closed":{"name":"Closed"}}}
        with patch("local_web.story_routes.model_profile",return_value={"mode":"astra_shared_synthetic"}),patch("local_web.story_routes._native_ledger",return_value=native):
            self.assertEqual(choices({"packet":{"world":{"packet":packet}}}),[
                {"id":"house","name":"Watch House","minutes":15}])

    def test_budget_is_durable_and_retry_same_input_does_not_dispatch(self):
        with tempfile.TemporaryDirectory() as folder:
            c=FakeBridge(folder)
            a=BoundedBridge(c,"req",scope="synthetic")
            for i in range(CALL_BUDGET):
                self.assertEqual(a.ask(f"fixture {i}",kind="text",limit=32),"Synthetic answer.")
            self.assertEqual(len(c.calls),CALL_BUDGET)
            b=BoundedBridge(c,"req",scope="synthetic")
            b.ask("fixture 0",kind="text",limit=32)
            with self.assertRaises(ProviderError):b.ask("new",kind="text",limit=32)
            with self.assertRaises(ProviderError):BoundedBridge(c,"req",scope="canonical")
            self.assertEqual(len(c.calls),CALL_BUDGET)

    def test_profile_does_not_claim_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            p=profile(folder,client=FakeBridge(folder))
            self.assertEqual(model_profile({"diagnostic_model_mode":p["mode"],"diagnostic_model_profile":p}),p)
            with self.assertRaises(ValueError):
                model_profile({"diagnostic_model_mode":p["mode"],"diagnostic_model_profile":p|{"isolated_context":True}})

    def test_launch_wires_real_bridge_without_local_models(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            a=argparse.Namespace(concordia_python=root/"python",model=None,embedding_model=None,
                astra_bridge=root/"bridge",astra_world=True,data=root/"data",port=8765,lan=True)
            server,worker=commands(a)
            self.assertIn("--astra-world",worker)
            self.assertIn("--astra-bridge",worker)
            self.assertNotIn("--fixture",worker)
            self.assertNotIn("--model",worker)
            self.assertNotIn("--embedding-model",worker)
            with self.assertRaises(ValueError):policy(python=a.concordia_python,astra_world=True)
            with self.assertRaises(ValueError):policy(python=a.concordia_python,model="x",embedding="y",bridge=a.astra_bridge,astra_world=True)


    def test_restored_prose_removes_native_demo_sentence_limits(self):
        from providers.astra.native_model import restored_prose_prompt,RESTORED_SCENE_DIRECTION
        prompt='World context\nCONCISE MODE (ACTIVE — STRICT LENGTH & CLARITY RULES):\nMAXIMUM 40 WORDS TOTAL\nAdjudication Rules:\nKeep actual physical outcome.\n2-4 complete vivid sentences describing what happened, tangible consequences, friction/resistance, and sensory details.'
        result=restored_prose_prompt(prompt)
        self.assertNotIn("MAXIMUM 40 WORDS TOTAL",result)
        self.assertNotIn("2-4 complete vivid sentences",result)
        self.assertIn("Keep actual physical outcome.",result)
        self.assertIn("250–500",RESTORED_SCENE_DIRECTION)


    def test_director_can_yield_or_select_available_actor(self):
        from scripts.native_turn import choose_scene_actor
        candidates={"Tarin","Mera"}
        self.assertEqual(choose_scene_actor({"next_actor":"Mera"},candidates),(True,"Mera"))
        self.assertEqual(choose_scene_actor({"next_actor":None},candidates),(True,None))
        self.assertEqual(choose_scene_actor({"next_actor":"absent"},candidates),(False,None))
        self.assertEqual(choose_scene_actor({},candidates),(False,None))
        self.assertEqual(choose_scene_actor({"next_actor":[]},candidates),(False,None))


    def test_restored_director_is_not_forced_to_create_puzzle_obstacles(self):
        from providers.astra.native_model import restored_prose_prompt
        prompt=("Do NOT grant automatic or effortless success to risky, implausible, or confrontational actions—impose realistic friction, partial failure, tangible costs, suspicion, or NPC pushback. "
            "Whenever the player inspects a sub-area, stair, grate, or container without taking an item into inventory, add at least one concrete operable mechanism or grabbable evidence prop to `\"add_affordances\"`, and never repeat prior scene descriptions verbatim. "
            "Never speak or decide actions on behalf of the player.")
        result=restored_prose_prompt(prompt)
        self.assertIn("Easy actions can succeed directly.",result)
        self.assertIn("ordinary inspection may reveal nothing new",result)
        self.assertNotIn("impose realistic friction",result)
        self.assertNotIn("add at least one concrete operable mechanism",result)
        self.assertIn("Never speak or decide actions on behalf of the player.",result)
