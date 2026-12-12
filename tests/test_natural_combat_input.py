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
