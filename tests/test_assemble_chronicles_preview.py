import json
import tempfile
import unittest
from pathlib import Path
from test_canon_migration_plan import fixture_inputs
from integrations.canon_migration_perception import candidates,bind_source_draft
from scripts.assemble_chronicles_preview import build_preview

class ChroniclesPreviewTests(unittest.TestCase):
    def test_exact_local_encounter_only(self):
        args,_=fixture_inputs(include_perception=True,player_injury="Present arm injury")
        capture,identities,geography,_,physical=args
        source=candidates(capture,identities)
        n=next(x for x in source["packet"]["candidates"] if x["actor"]=="n1")
        keys=("actor","grounding_source_id","grounding_source_hash","source_location","location_detail",
            "speech_mode","name_disclosed")
        draft={"boundary":capture["packet"]["boundary"],"actors":[{k:n[k] for k in keys}|
            {"public_label":"Older stranger","name_known":False,"access":"same_room",
            "comprehension":"translation_required","translation_sources":[],"evidence":"fixture source"}]}
        s,r=bind_source_draft(capture,identities,draft,reviewer="fixture")
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name,value in (("capture",capture),("identities",identities),("geography",geography),
                ("physical",physical),("encounter_review",{"source":s,"review":r})):
                (root/(name+".json")).write_text(json.dumps(value),encoding="utf-8")
            built,binding=build_preview(root)
            p=built[-1]["packet"]
            self.assertEqual(len(p["actor_disposition"]),3)
            self.assertEqual([x["actor"] for x in p["seeds"]],["n1"])
            self.assertEqual(p["player_physical"]["conditions"][0]["packet"]["description"],"Present arm injury")
            self.assertEqual(p["player_physical"]["profile"]["packet"]["profile"]["abilities"],{})
            self.assertFalse(binding["packet"]["canonical_activation_allowed"])
            self.assertFalse(p["canonical_activation_allowed"])


    def test_director_projection_binds_exact_native_sources(self):
        from core.turns import digest
        from integrations.adventure_migration_perception import director_projection_decisions
        pending={"id":1,"recipient":"Player","text":"Observed movement"}
        event={"id":2,"kind":"scene_resolution","actor":"Player","text":"A movement"}
        inputs={"pending":[pending],"events":[event]}
        response={"observations":[{"id":1,"decision":"deliver","text":"Observed movement","evidence":"Seen"}],
            "visible":[{"id":2,"channel":"environment","text":"A movement","evidence":"Visible","translated_from":None}]}
        od,vd=director_projection_decisions(inputs,response)
        self.assertEqual(od[0]["source_hash"],digest(pending))
        self.assertEqual(od[0]["recipient"],"Player")
        self.assertEqual(vd[0]["hash"],digest(event))
        with self.assertRaises(ValueError):
            director_projection_decisions(inputs,response|{"visible":[]})
        with self.assertRaises(ValueError):
            director_projection_decisions(inputs,response|{"observations":[response["observations"][0]|{"id":99}]})


    def test_public_projection_repairs_hidden_name_without_restarting_turn(self):
        from integrations.adventure_migration_perception import normalize_director_projection
        policy={"hidden":[{"actor":"n1","native_name":"Aldric North","source_name":"Альдрик Норт"}],
            "review":{"packet":{"actors":[{"actor":"n1","public_label":"Пожилой командир"}]}}}
        od=[{"recipient":"Player","decision":"deliver","text":"Альдрик кивнул."},
            {"recipient":"Aldric North","decision":"deliver","text":"Альдрик кивнул."}]
        vd=[{"id":1,"channel":"environment","text":"Альдрик Норт кивнул.","translated_from":None}]
        od,vd=normalize_director_projection(od,vd,policy,"Player")
        self.assertEqual(od[0]["text"],"Пожилой командир кивнул.")
        self.assertEqual(od[1]["text"],"Альдрик кивнул.")
        self.assertEqual(vd[0]["text"],"Пожилой командир кивнул.")


    def test_inline_player_projection_avoids_separate_generation_only_for_exact_sources(self):
        from integrations.adventure_migration_perception import inline_player_projection
        inputs={"player":"Ed","cast":[{"native_name":"Iris","access":"same_room"}],
            "events":[{"id":2,"kind":"scene_resolution","actor":"Ed","text":"Iris looks up."}],
            "pending":[{"id":1,"recipient":"Iris","text":"Ed: Hello."},
                {"id":2,"recipient":"Ed","text":"Iris looks up."}]}
        inline={"event":"Iris looks up.","view":{"public":"Ирса поднимает голову.",
            "recipients":{"Iris":{"action":"Эд поздоровался."},"Ed":{"event":"Ирса поднимает голову."}}}}
        response=inline_player_projection(inputs,inline,"Hello.")
        self.assertEqual(len(response["observations"]),2)
        self.assertEqual(response["visible"][0]["text"],"Ирса поднимает голову.")
        self.assertIsNone(inline_player_projection(inputs,inline,"Different words"))
        self.assertIsNone(inline_player_projection(inputs,inline|{"event":"Different event"},"Hello."))
        self.assertIsNone(inline_player_projection(inputs|{"pending":inputs["pending"]+[{"id":3,"recipient":"Iris","text":"Unknown signal"}]},inline,"Hello."))


    def test_inline_npc_projection_reuses_visible_reply_without_private_state(self):
        from integrations.adventure_migration_perception import inline_npc_projection
        actor={"native_name":"Commander","access":"same_room","comprehension":"direct","translation_sources":[]}
        inputs={"player":"Ed","cast":[actor],
            "events":[{"id":3,"kind":"npc_resolution","actor":"Commander","text":"Commander — Нет."}],
            "pending":[{"id":4,"recipient":"Ed","text":"Commander — Нет."}]}
        inline={"action":"— Нет.","cast":{"player":"Ed"},"view":{"public":"— Нет.",
            "channel":"direct","recipients":{"player":"Командир отказался."}}}
        response=inline_npc_projection(inputs,inline)
        self.assertEqual(response["visible"][0]["text"],"— Нет.")
        self.assertEqual(response["observations"][0]["text"],"Командир отказался.")
        self.assertIsNone(inline_npc_projection(inputs|{"cast":[actor|{"comprehension":"nonverbal"}]},inline))
        self.assertIsNone(inline_npc_projection(inputs|{"cast":[actor|{"translation_sources":["someone"]}]},inline))
        self.assertIsNone(inline_npc_projection(inputs,inline|{"action":"Different answer"}))


    def test_addressed_public_role_russian_inflection(self):
        from scripts.native_turn import restored_addressed_actor
        actors=[{"native_name":"elder","public_label":"Пожилой командир","name_known":False,"access":"same_room"},
            {"native_name":"younger","public_label":"Молодой командир","name_known":False,"access":"same_room"}]
        self.assertEqual(restored_addressed_actor("Эд переводит взгляд на пожилого командира.",actors,{"elder","younger"}),"elder")
        self.assertIsNone(restored_addressed_actor("Эд смотрит на командира.",actors,{"elder","younger"}))
        self.assertIsNone(restored_addressed_actor("Эд смотрит на пожилого командира.",actors,{"younger"}))


    def test_explicit_introduction_learns_name_not_narrator_prefix(self):
        from integrations.canon_migration_perception import discover_local_names,local_known_name_policy
        actor={"actor":"elder","native_name":"Aldric North","source_name":"Альдрик Норт","name_known":False,"public_label":"Пожилой командир","access":"same_room","comprehension":"direct","translation_sources":[]}
        policy={"review":{"packet":{"actors":[actor]}},"hidden":[actor]}
        e={"id":1,"kind":"npc_resolution","actor":"Aldric North","text":"Альдрик Норт кивнул."}
        d={"id":1,"channel":"direct","text":"Альдрик Норт кивнул."}
        self.assertEqual(discover_local_names(policy,[e],[d]),[])
        e["text"]="— Меня зовут Альдрик Норт."
        d["text"]=e["text"]
        self.assertEqual(discover_local_names(policy,[e],[d]),["elder"])
        effective=local_known_name_policy(policy,["elder"])
        self.assertEqual(effective["review"]["packet"]["actors"][0]["public_label"],"Альдрик Норт")
        self.assertEqual(effective["hidden"],[])
        self.assertFalse(actor["name_known"])
        self.assertEqual(discover_local_names(policy,[e],[d|{"channel":"untranslated"}]),[])


    def test_local_generated_cast_preserves_hidden_name_and_original_policy(self):
        from integrations.adventure_local_cast import cast_profile,cast_policy,validate_cast_extension
        from core.turns import digest
        profile={"name":"Кесра","public_label":"Гонец с перевязанной рукой","role_summary":"Уставший гонец",
            "goal":"Передать письмо и вернуться домой","traits":"Нетерпеливый, говорит тихо",
            "formative_memories":["Однажды потерял важное письмо."],"secret":"Боится своего начальника",
            "wound":"Не переносит крики","comprehension":"direct"}
        original={"review":{"packet":{"actors":[]}},"hidden":[]}
        row=cast_profile(profile,"station")
        self.assertIsNotNone(row)
        e={"id":1,"kind":"scene_resolution","actor":"Ed","location_id":"station","clock":"00:00","tick":1,"text":"В коридоре слышны шаги."}
        row.update(source_id=1,source_hash=digest(e))
        w={"npcs":{"Кесра":{"location_id":"station"}},"narrative_log":[e]}
        self.assertEqual(validate_cast_extension([], [row],w,original),[row])
        policy=cast_policy(original,[row])
        a=policy["review"]["packet"]["actors"][0]
        self.assertFalse(a["name_known"])
        self.assertEqual(a["public_label"],profile["public_label"])
        self.assertEqual(policy["hidden"][0]["native_name"],"Кесра")
        self.assertEqual(original["hidden"],[])
        self.assertNotIn("secret",a)
        self.assertEqual(cast_policy(original,[row],[a["actor"]])["hidden"],[])
        self.assertIsNone(cast_profile(profile|{"formative_memories":[]},"station"))
        self.assertIsNone(cast_profile(profile|{"public_label":"Кесра"},"station"))
        with self.assertRaises(ValueError):cast_policy(original,[row,row])
        with self.assertRaises(ValueError):validate_cast_extension([row],[],w,original)
        with self.assertRaises(ValueError):validate_cast_extension([], [row|{"source_hash":"wrong"}],w,original)


    def test_offscreen_thread_uses_game_clock_and_keeps_future_unresolved(self):
        from integrations.adventure_local_threads import propose,validate_state
        remote={"Mera":"river_station"}
        args={"now":10,"remote":remote,"source_id":1,"source_hash":"a"*64}
        idea={"op":"open","actor":"Mera","note":"Хочет найти пропавшего гонца.","next_in_minutes":1440}
        state,thread=propose([],idea,**args)
        self.assertEqual(thread["next_minute"],1450)
        self.assertIsNone(thread["latest"])
        self.assertEqual(validate_state(state),state)
        self.assertIsNone(propose(state,idea,**args))
        self.assertIsNone(propose([],idea|{"actor":"Ed"},**args))
        change={"op":"advance","id":thread["id"],"note":"Нашла свидетеля исчезновения.","next_in_minutes":2880}
        self.assertIsNone(propose(state,change,**(args|{"now":1449})))
        next_state,row=propose(state,change,**(args|{"now":1450,"source_id":2}))
        self.assertEqual(row["next_minute"],4330)
        self.assertEqual(row["revision"],1)
        self.assertEqual(row["premise"],thread["premise"])
        self.assertIsNone(state[0]["latest"])
        self.assertIsNone(propose(next_state,change,**(args|{"now":4330,"remote":{}})))
        closed,row=propose(next_state,change|{"next_in_minutes":None},**(args|{"now":4330,"source_id":3}))
        self.assertIsNone(row["next_minute"])
        self.assertEqual(validate_state(closed),closed)
        self.assertIsNone(propose(closed,change,**(args|{"now":5000})))


    def test_completed_offscreen_threads_do_not_exhaust_world_lifetime(self):
        from integrations.adventure_local_threads import MAX_THREADS,propose,validate_state
        remote={f"npc{i}":"town" for i in range(MAX_THREADS+1)}
        args={"now":10,"remote":remote,"source_id":1,"source_hash":"a"*64}
        state=[]
        for i in range(MAX_THREADS):
            state,row=propose(state,{"op":"open","actor":f"npc{i}","note":"A plan","next_in_minutes":1},**args)
        idea={"op":"open","actor":f"npc{MAX_THREADS}","note":"A new plan","next_in_minutes":1}
        self.assertIsNone(propose(state,idea,**args))
        first=state[0]
        state,closed=propose(state,{"op":"advance","id":first["id"],"note":"Finished","next_in_minutes":None},
                             **(args|{"now":11,"source_id":2}))
        renewed,new=propose(state,idea,**(args|{"now":12,"source_id":3}))
        self.assertEqual(len(renewed),MAX_THREADS)
        self.assertNotIn(closed["id"],{row["id"] for row in renewed})
        self.assertIn(closed,state)
        self.assertEqual({row["id"] for row in renewed},{row["id"] for row in state[1:]}|{new["id"]})
        self.assertEqual(validate_state(renewed),renewed)

    def test_offscreen_context_prioritizes_active_remote_actors(self):
        from types import SimpleNamespace
        from integrations.adventure_local_threads import director_context,propose
        def npc(location):
            return SimpleNamespace(location_id=location,tier=SimpleNamespace(value="warm"),role_summary="Citizen",goal="Live")
        actors={f"a{i:03}":npc("town") for i in range(100)}
        actors["Zara"]=npc("town")
        world=SimpleNamespace(clock_minutes=12,player_location_id="camp",all_npcs=lambda:actors,get_narrative_log=lambda:[])
        state,row=propose([],{"op":"open","actor":"Zara","note":"A plan","next_in_minutes":1},
                          now=10,remote={"Zara":"town"},source_id=1,source_hash="a"*64)
        context=director_context(world,state)
        self.assertEqual(context["remote_actors"][0]["actor"],"Zara")
        self.assertTrue(context["threads"][0]["due"])
        actors["Zara"].location_id="camp"
        self.assertEqual(director_context(world,state)["threads"],[])
        actors["Zara"].location_id="another_town"
        moved=director_context(world,state)["threads"][0]
        self.assertEqual(moved["location"],"another_town")
        self.assertEqual(moved["previous_location"],"town")
        self.assertTrue(moved["due"])
        changed,row=propose(state,{"op":"advance","id":row["id"],"note":"Found work","next_in_minutes":60},
                           now=12,remote={"Zara":"another_town"},source_id=2,source_hash="b"*64)
        self.assertEqual(row["location"],"another_town")
        self.assertEqual(changed[0]["premise"],state[0]["premise"])
        actors["Zara"].location_id="town"
        self.assertTrue(director_context(world,state)["threads"][0]["due"])


    def test_director_thread_receives_only_relevant_committed_native_outcomes(self):
        from types import SimpleNamespace
        from integrations.adventure_local_threads import director_context,propose
        npc=SimpleNamespace(location_id="town",tier=SimpleNamespace(value="warm"),role_summary="Merchant",goal="Trade")
        def event(i,kind,actor,site,outcome):
            return {"id":i,"kind":kind,"actor":actor,"location_id":site,"text":json.dumps(outcome)}
        events=[
            event(1,"offscreen_resolution","Other","far",{"political":{"change":"irrelevant"}}),
            event(2,"offscreen_resolution","Trader","town",{"transfer":{"resource":"grain","amount":7}}),
            event(3,"offscreen_intention","Trader","town",{"transfer":{"amount":100}}),
            event(4,"offscreen_blocked","Trader","town",{"transfer":{"amount":100}}),
            event(5,"timed_resolution","StoryDirector","town",{"changes":[{"fact":"market","before":"open","after":"closed"}]}),
            event(6,"director_thread","Zara","town",{"political":{"change":"fiction"}})]
        world=SimpleNamespace(clock_minutes=12,player_location_id="camp",all_npcs=lambda:{"Zara":npc},get_narrative_log=lambda:events)
        state,_=propose([],{"op":"open","actor":"Zara","note":"Sell grain","next_in_minutes":1},
                        now=10,remote={"Zara":"town"},source_id=1,source_hash="a"*64)
        outcomes=director_context(world,state)["native_outcomes"]
        self.assertEqual([x["id"] for x in outcomes],[2,5])
        self.assertEqual(outcomes[0]["outcome"]["transfer"]["amount"],7)
        self.assertEqual(director_context(world,[])["native_outcomes"],[])
