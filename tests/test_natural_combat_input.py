import unittest

from integrations.adventure_story_combat import (
    ACTION,DODGE_ACTION,FREE_ACTION,DEFEND_ACTION,DECLINE_ACTION,
    training_intent,training_target,response_choice,
)


class NaturalCombatInputTests(unittest.TestCase):
    def test_explicit_training_intent_and_existing_commands(self):
        for action,target,free in (
            (ACTION,"Mera",False),(DODGE_ACTION,"Tarin",False),
            (FREE_ACTION,"Mera",True),
            ("Я выпускаю учебный импульс в Меру.","Mera",False),
            ("Эдвард атакует Тарина учебным импульсом.","Tarin",False),
            ("Эд посылает учебный импульс в Меру в свободном спарринге.","Mera",True),
            ("Применяю учебный импульс против Меры.","Mera",False),
        ):
            with self.subTest(action=action):
                self.assertEqual(training_intent(action),(target,free))
                self.assertEqual(training_target(action),target)

    def test_no_invented_or_implicit_combat_consent(self):
        for action in (
            "Эд не направляет учебный импульс в Меру",
            "Если Эд направляет учебный импульс в Меру",
            "Эд направляет учебный импульс в Меру?",
            "Эд направляет учебный импульс в Меру и затем убивает её",
            "Мера направляет учебный импульс в Тарина",
            "Эд направляет неизвестное заклинание в Меру",
            "Эд направляет учебный импульс в Тарина в свободном спарринге",
            "Эд\nнаправляет учебный импульс в Меру",
            "Эд атакует незнакомца учебным импульсом",
        ):
            with self.subTest(action=action):
                self.assertIsNone(training_intent(action))

    def test_explicit_player_response_variants(self):
        for action in (DEFEND_ACTION,"Поднимаю учебный барьер.","Эд выставляет учебный барьер"):
            self.assertEqual(response_choice(action),"ward")
        for action in (DECLINE_ACTION,"Принимаю учебный импульс без защиты."):
            self.assertEqual(response_choice(action),"decline")
        for action in ("Эд уклоняется","Эд поднимает учебный барьер?","Эд не поднимает учебный барьер",
                       "Поднимаю учебный барьер и атакую Меру"):
            self.assertIsNone(response_choice(action))


    def test_combat_frame_contains_only_new_recognized_contacts_for_acting_viewer(self):
        from types import SimpleNamespace as N
        from integrations.adventure_story_combat import combat_baseline,recognized_combat_frame
        def a(actor,target):
            return N(actor=actor,target=target,ability="PRIVATE_ABILITY")
        def o(place,minute,result):
            return N(place=place,minute=minute,result=result,rule="PRIVATE_RULE")
        def r(place,text):
            return N(place=place,text=text,evidence="PRIVATE_SOURCE")
        physical=N(_attempts={"old":a("Ed","Mera"),"new":a("Ed","Mera"),"distant":a("Other","Unknown")},
            _outcomes={"old":o("gate",1,"blocked")},_witnesses={("old","Mera"):r("gate","Old contact")})
        w=N(_edward_route_binding=N(physical=physical))
        before=combat_baseline(w)
        physical._outcomes.update(new=o("gate",2,"avoided"),distant=o("hill",2,"contact"))
        physical._witnesses.update({("new","Mera"):r("gate","The attempt was avoided."),
            ("distant","Other"):r("hill","Remote private result")})
        frame=recognized_combat_frame(w,viewer="Mera",location="gate",before=before)
        self.assertEqual(frame,[{"attacker":"Ed","target":"Mera","result":"avoided",
            "minute":2,"recognized_observation":"The attempt was avoided."}])
        self.assertEqual(recognized_combat_frame(w,viewer="Tarin",location="gate",before=before),[])
        self.assertEqual(recognized_combat_frame(w,viewer="Other",location="gate",before=before),[])
        self.assertNotIn("PRIVATE",str(frame))
        self.assertEqual(before,frozenset({"old"}))

    def test_native_resolver_uses_combat_frame_without_repeating_attack(self):
        from providers.astra.native_model import guarded_resolver_prompt
        p="You are the Game Master of a living, consequence-driven interactive world.\nPutative Action by Mera: lower her hand"
        frame=[{"attacker":"Ed","target":"Mera","result":"blocked","minute":2,
                "recognized_observation":"The attempt was blocked."}]
        actual=guarded_resolver_prompt(p,foreground={"actor_is_player":False,"recognized_combat_frame":frame})
        self.assertIn("не новые атаки",actual)
        self.assertIn("Не повторяй прошедший удар",actual)
        self.assertIn("The attempt was blocked.",actual)
        self.assertNotIn("Уже разрешённые столкновения в этом ходе",guarded_resolver_prompt(p))


    def test_authored_alternatives_require_distinct_sources_and_explicit_decline(self):
        from dataclasses import replace
        from integrations.adventure_story_combat import (DefenseOption,Contact,TRAINING,
            FREE_TRAINING,defense_options,DEFENSE)
        alt=DefenseOption("other defense","fixture:other",Contact("avoided","The attack misses."))
        self.assertEqual([o.ability for o in defense_options(replace(FREE_TRAINING,alternatives=(alt,)))],
                         [DEFENSE,"other defense"])
        for exchange in (replace(TRAINING["Mera"],alternatives=(alt,)),
            replace(FREE_TRAINING,alternatives=(replace(alt,ability=DEFENSE),)),
            replace(FREE_TRAINING,alternatives=(replace(alt,source=""),)),
            replace(FREE_TRAINING,alternatives=(replace(alt,contact=Contact("invented","Bad")),))):
            with self.assertRaises(ValueError):
                defense_options(exchange)


    def test_local_catalog_matches_exact_actor_location_and_command(self):
        import copy
        from dataclasses import asdict,replace
        from integrations.adventure_story_combat import FREE_TRAINING
        from integrations.adventure_combat_catalog import decode_catalog,select_encounter
        x=asdict(replace(FREE_TRAINING,attack="Огненная дуга",defense="щит"))
        x["alternatives"]=[]
        data={"scope":"synthetic","encounters":[{"actor":"Ed","target":"Guard","location":"fort",
            "actions":["Применяю Огненную дугу против Guard"],"exchange":x}]}
        rows=decode_catalog(data)
        action="Применяю Огненную дугу против Guard."
        self.assertEqual(select_encounter(rows,actor="Ed",location="fort",action=action).exchange.attack,"Огненная дуга")
        for a,l,command in (("Ed","elsewhere",action),("Other","fort",action),
            ("Ed","fort",action+" Затем ухожу"),("Ed","fort","Могу ли я "+action),("Ed","fort",action+"?")):
            self.assertIsNone(select_encounter(rows,actor=a,location=l,action=command))
        duplicate=copy.deepcopy(data);duplicate["encounters"]*=2
        with self.assertRaises(ValueError):decode_catalog(duplicate)
        with self.assertRaises(ValueError):decode_catalog(data|{"scope":"live"})

    def test_catalog_dispatch_reuses_native_authored_resolution(self):
        from unittest.mock import patch
        from types import SimpleNamespace as N
        from integrations.adventure_combat_catalog import Encounter,resolve_player_exchange
        from integrations.adventure_story_combat import FREE_TRAINING
        row=Encounter("Ed","Guard","fort",("атакую стража",),FREE_TRAINING,("Witness",))
        session=(N(ledger=N(player_name="Ed",player_location_id="fort")),None,None,None,None)
        with patch("integrations.adventure_combat_catalog.resolve_authored_exchange",return_value={"result":"blocked"}) as resolve:
            self.assertEqual(resolve_player_exchange(session,"Атакую стража.",catalog=(row,)),{"result":"blocked"})
            resolve.assert_called_once_with(session,actor="Ed",target="Guard",action="Атакую стража.",
                exchange=FREE_TRAINING,witnesses=("Witness",))
        self.assertIsNone(resolve_player_exchange(session,"Смотрю на стража",catalog=(row,)))

    def test_worker_freezes_catalog_data_in_existing_job_policy(self):
        from dataclasses import asdict
        import tempfile,json
        from pathlib import Path
        from integrations.adventure_story_combat import FREE_TRAINING
        from local_web.native_worker import policy
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"combat.json"
            data={"scope":"synthetic","encounters":[{"actor":"Ed","target":"Guard","location":"fort",
                "actions":["Атакую стража"],"exchange":asdict(FREE_TRAINING)}]}
            p.write_text(json.dumps(data),encoding="utf-8")
            config=policy(python="python",bridge="bridge",astra_world=True,astra_story_play=True,combat_catalog=p)
            frozen=config["combat_catalog"]
            self.assertEqual(frozen,json.loads(p.read_text(encoding="utf-8")))
            p.write_text('{"scope":"synthetic","encounters":[]}',encoding="utf-8")
            self.assertEqual(len(frozen["encounters"]),1)
            with self.assertRaises(ValueError):
                policy(python="python",bridge="bridge",astra_world=True,combat_catalog=p)


    def test_natural_catalog_uses_authored_forms_and_rejects_compound_or_uncertain_intent(self):
        from dataclasses import asdict,replace
        from integrations.adventure_story_combat import FREE_TRAINING
        from integrations.adventure_combat_catalog import decode_catalog,select_encounter
        data={"scope":"synthetic","encounters":[{"actor":"Ed","target":"Guard","location":"fort",
            "actions":[],"intent":{"technique":["огненную дугу","огненная дуга"],
                "instrument":["огненной дугой"],"target":["стража","Ролана"],
                "against":["стража","Ролана"]},
            "exchange":asdict(replace(FREE_TRAINING,attack="fire_arc"))|{"alternatives":[]}}]}
        rows=decode_catalog(data)
        def select(text,**kw):
            return select_encounter(rows,**({"actor":"Ed","location":"fort","action":text}|kw))
        for text in ("Я выпускаю огненную дугу в стража.","Эд применяет огненную дугу против Ролана",
                     "Атакую Ролана огненной дугой","Эд бьёт огненной дугой стража",
                     "Использую огненную дугу против стража"):
            with self.subTest(text=text):
                self.assertEqual(select(text).exchange.attack,"fire_arc")
        for text in ("Если я выпускаю огненную дугу в стража","Эд не применяет огненную дугу против Ролана",
                     "Атакую Ролана огненной дугой и отступаю","Ролан атакует стража огненной дугой",
                     "Я выпускаю огненную дугу в стража?","Атакую другого стража огненной дугой",
                     "Атакую огненной дугой","«Атакую Ролана огненной дугой»",
                     "Я вспоминаю, как атакую Ролана огненной дугой"):
            self.assertIsNone(select(text),text)
        self.assertIsNone(select("Атакую Ролана огненной дугой",location="elsewhere"))
        other=replace(rows[0],target="Other")
        self.assertIsNone(select_encounter((rows[0],other),actor="Ed",location="fort",
            action="Атакую Ролана огненной дугой"))
        data["encounters"][0]["intent"]["target"]=[".*"]
        with self.assertRaises(ValueError):decode_catalog(data)
