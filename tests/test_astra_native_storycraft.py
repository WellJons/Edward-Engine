"""Validated dramatic beats, player-observed memory and plot boundaries."""
import copy
import unittest
from unittest.mock import patch

from core.turns import digest
from providers.astra.native_storycraft import direction,older_visible_echoes
from providers.astra.native_scene import public_view,prompt,request_id


def event(ident,kind,actor,text):
    return {"id":ident,"kind":kind,"actor":actor,"location_id":"gate",
            "clock":"evening","tick":ident,"text":text}


def long_session():
    turns=[]
    for revision in range(1,7):
        first=revision*10
        npc="Oren" if revision in (1,2,6) else "Mera"
        p={"scope":"synthetic","run_id":"integration-test-astra-history",
           "viewer":"Ed","minute":revision*10,"revision":revision,
           "action":event(first,"player_action","Ed","Ed chooses "+str(revision)),
           "consequences":[event(first+1,"scene_resolution","guard",
                                  "The watch gate changed during turn "+str(revision)),
                           event(first+2,"npc_resolution",npc,
                                 "Oren explicitly warned Ed about the ferry" if npc=="Oren"
                                 else "Mera spoke about the garden")]}
        turns.append({"packet":p,"hash":digest(p)})
    return {"packet":{"turns":turns,
                       "world":{"hidden":"SECRET_THOUGHTS_NOT_FOR_ASTRA"},
                       "native_scene":{"shared_context":"NPC_PRIVATE_MEMORY"}},
            "sha256":"a"*64}


class StorycraftTests(unittest.TestCase):
    def setUp(self):
        self.pair=long_session()
        self.valid=patch("integrations.adventure_talemate_checkpoint.validate_session",
                         side_effect=lambda pair:pair["packet"])
        self.valid.start()
        self.addCleanup(self.valid.stop)

    def test_story_plan_is_original_validated_direction_only(self):
        view=public_view(self.pair)
        plan=view["dramatic_direction"]
        self.assertEqual("relationship",plan["mode"])
        self.assertEqual("player_decision",plan["stop_reason"])
        self.assertEqual("delivery_only_not_authority",plan["role"])
        self.assertTrue(plan["requires_independent_review"])
        self.assertEqual([61,62],[e["source_id"] for e in plan["beats"]])
        self.assertTrue(all(len(e["source_hash"])==64 for e in plan["beats"]))
        self.assertTrue(plan["repetition_warning"])
        self.assertEqual(plan,direction(view))
        self.assertEqual("quiet",direction({
            **view,
            "consequences":[{"id":44,"kind":"scene_resolution","actor":"guard",
                             "text":"The gate is still."}]
        })["mode"])

    def test_default_narrator_style_two_receives_battle_rules_only_for_combat(self):
        from local_web.astra_narrator import _plan
        from unittest.mock import patch
        context={"packet":{}}
        turn={"packet":{"consequences":[
            event(91,"scene_resolution","guard","The raider strikes Ed's shield and drives him back.")],
            "action":{},"revision":9,"viewer":"Ed"},"hash":"d"*64}
        prepared={"turn":turn,"prior":[]}
        with patch("local_web.astra_narrator.checked_context",return_value=prepared), \
             patch("local_web.astra_narrator.action_text",return_value="Эд удерживает позицию"):
            _,_,_,prompt_text=_plan(context,style_version=2)
        self.assertIn("Подтверждённый режим battle",prompt_text)
        self.assertIn('"exchange"',prompt_text)
        quiet_turn={"packet":{"consequences":[
            event(92,"scene_resolution","guard","The gate remains quiet.")],
            "action":{},"revision":10,"viewer":"Ed"},"hash":"e"*64}
        with patch("local_web.astra_narrator.checked_context",return_value={"turn":quiet_turn,"prior":[]}), \
             patch("local_web.astra_narrator.action_text",return_value="Эд ждёт"):
            _,_,_,quiet_prompt=_plan(context,style_version=2)
        self.assertNotIn("Подтверждённый режим battle",quiet_prompt)

    def test_confirmed_combat_resolution_selects_battle_before_relationship(self):
        view={"turn_hash":"b"*64,"revision":7,"viewer":"Ed","recent_history":[],
              "consequences":[
                  event(71,"scene_resolution","guard",
                        "The raider strikes Ed's shield and drives him back."),
                  event(72,"npc_resolution","Oren","— Hold the line! —")]}
        plan=direction(view)
        self.assertEqual("battle",plan["mode"])
        self.assertIn("battle_choreography",plan)
        for key in ("exchange","space","impact","group","stakes","agency","evidence"):
            self.assertTrue(plan["battle_choreography"][key])

    def test_dialogue_about_a_past_fight_does_not_turn_the_scene_into_battle(self):
        view={"turn_hash":"c"*64,"revision":8,"viewer":"Ed","recent_history":[],
              "consequences":[
                  event(81,"npc_resolution","Oren","— I fought there years ago. —")]}
        plan=direction(view)
        self.assertEqual("relationship",plan["mode"])
        self.assertNotIn("battle_choreography",plan)

    def test_distant_approved_npc_remembered_but_secret_truth_not_transmitted(self):
        view=public_view(self.pair)
        old=view["earlier_witnessed_encounters"]
        self.assertEqual([1,2],[e["revision"] for e in old])
        self.assertTrue(all(e["actor"]=="Oren" for e in old))
        self.assertTrue(all("Oren explicitly warned" in e["text"] for e in old))
        prompt_text=prompt(self.pair)
        self.assertIn("Oren explicitly warned",prompt_text)
        self.assertIn("прежние подтверждённые",prompt_text)
        for hidden in ("SECRET_THOUGHTS_NOT_FOR_ASTRA","NPC_PRIVATE_MEMORY",
                       "hidden","shared_context"):
            self.assertNotIn(hidden,prompt_text)

    def test_only_actual_witnesses_are_remembered_and_history_immutable(self):
        before=copy.deepcopy(self.pair)
        view=public_view(self.pair)
        self.assertEqual(before,self.pair)
        other=copy.deepcopy(self.pair)
        other["packet"]["turns"][0]["packet"]["consequences"][-1]["actor"]="Nobody"
        other["packet"]["turns"][0]["hash"]=digest(other["packet"]["turns"][0]["packet"])
        self.assertEqual([2],[e["revision"] for e in public_view(other)[
            "earlier_witnessed_encounters"]])
        tampered=copy.deepcopy(self.pair)
        tampered["packet"]["turns"][0]["packet"]["viewer"]="OtherPlayer"
        tampered["packet"]["turns"][0]["hash"]=digest(tampered["packet"]["turns"][0]["packet"])
        with self.assertRaises(ValueError):
            older_visible_echoes(tampered["packet"]["turns"],
                                  tampered["packet"]["turns"][-1]["packet"])

    def test_foreground_encounter_recall_links_early_choices_to_exact_outcomes(self):
        from providers.astra.native_storycraft import encounter_sources
        turns=self.pair["packet"]["turns"]
        saved=copy.deepcopy(turns)
        rows=encounter_sources(turns,viewer="Ed",location="elsewhere",participants=["Oren"])
        self.assertEqual([1,6],[r["revision"] for r in rows])
        self.assertEqual([12,62],[r["event"]["id"] for r in rows])
        self.assertEqual([10,60],[r["player_attempt"]["id"] for r in rows])
        self.assertEqual(digest(turns[0]["packet"]["consequences"][1]),rows[0]["event"]["source_hash"])
        self.assertEqual(digest(turns[0]["packet"]["action"]),rows[0]["player_attempt"]["source_hash"])
        self.assertEqual(turns,saved)
        self.assertNotIn("Mera",str(rows))
        self.assertNotIn("SECRET_THOUGHTS_NOT_FOR_ASTRA",str(rows))

    def test_foreground_encounter_recall_uses_actual_site_without_global_history(self):
        from providers.astra.native_storycraft import encounter_sources
        turns=self.pair["packet"]["turns"]
        rows=encounter_sources(turns,viewer="Ed",location="gate",participants=[])
        self.assertEqual([11,61],[r["event"]["id"] for r in rows])
        self.assertTrue(all(r["event"]["kind"]=="scene_resolution" for r in rows))
        self.assertEqual([],encounter_sources(turns,viewer="Ed",location="elsewhere",participants=[]))
        changed=copy.deepcopy(turns)
        changed[0]["packet"]["viewer"]="Other"
        changed[0]["packet"]["action"]["actor"]="Other"
        changed[0]["hash"]=digest(changed[0]["packet"])
        with self.assertRaisesRegex(ValueError,"cross viewers"):
            encounter_sources(changed,viewer="Ed",location="gate",participants=[])

    def test_prompt_promotes_emergent_consequence_not_forced_drama(self):
        text=prompt(self.pair)
        self.assertIn("не пытайся каждый раз",text)
        self.assertIn("не выдумывай",text)
        self.assertIn("реальном выборе Эда",text)
        self.assertIn("дословно",text)
        self.assertNotIn("SECRET_THOUGHTS_NOT_FOR_ASTRA",text)
        self.assertTrue(request_id(self.pair).startswith("as-scene-"))
        self.assertEqual(request_id(self.pair),request_id(self.pair))



    def test_explicit_distant_recall_keeps_witnessed_evidence_and_excludes_npc_only(self):
        from providers.astra.native_storycraft import encounter_sources
        turns=copy.deepcopy(self.pair["packet"]["turns"])
        old=turns[0]["packet"]
        e=old["consequences"][0]
        e["location_id"]="old_city"
        e["text"]="Серебряная печать лежала возле разбитого алтаря."
        turns[0]["hash"]=digest(old)
        kw=dict(viewer="Ed",location="gate",participants=["Mera"])
        rows=encounter_sources(turns,**kw,cue="Осматриваю серебряную печать у алтаря.")
        found=[r for r in rows if r["event"]["id"]==e["id"]]
        self.assertEqual(len(found),1)
        self.assertEqual(found[0]["event"]["text"],e["text"])
        self.assertEqual(found[0]["event"]["location_id"],"old_city")
        self.assertEqual(found[0]["event"]["source_hash"],digest(e))
        self.assertIsNone(found[0]["player_attempt"])
        for opts in ({"cue":"Печать"},{"cue":"Серебряная печать у алтаря","actor_only":True}):
            self.assertNotIn(e["id"],[r["event"]["id"] for r in encounter_sources(turns,**kw,**opts)])

    def test_old_pending_arcs_do_not_lose_all_recall_slots_to_recent_beats(self):
        from local_web.native_arc_catalog import select_pending_anchor_refs
        def a(i):return {"id":i,"hash":digest(i)}
        plan={"tasks":[{"id":"old","status":"pending"},{"id":"new","status":"pending"},
                       {"id":"done","status":"completed"},{"id":"later","status":"pending"}],
              "meta":{"conditions":{"old":{"anchors":[a(1),a(2)]},
                 "new":{"anchors":[a(i) for i in range(20,28)]},
                 "done":{"anchors":[a(100)]},"later":{"anchors":[a(i) for i in range(30,38)]}}}}
        refs=select_pending_anchor_refs(plan)
        self.assertEqual(len(refs),12)
        self.assertEqual([r["id"] for r in refs[:3]],[2,27,37])
        self.assertIn(a(1),refs)
        self.assertNotIn(a(100),refs)
        self.assertEqual(len({r["id"] for r in refs}),12)


if __name__=="__main__":
    unittest.main()
