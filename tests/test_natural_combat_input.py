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
