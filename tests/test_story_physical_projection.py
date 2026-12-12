import unittest
from local_web.story_routes import own_condition

class StoryPhysicalProjectionTests(unittest.TestCase):
    def setUp(self):
        self.packet={"player":"Ed","physical":{"profiles":{
            "Ed":{"abilities":{"fire":{"status":"established"},"shift":{"status":"conditional"},
                "secret":{"status":"unknown"},"forbidden":{"status":"forbidden"}}},
            "NPC":{"abilities":{"hidden_npc_skill":{"status":"established"}}}},
            "injuries":[],"deaths":[]}}

    def test_only_own_established_and_conditional_names(self):
        r=own_condition(self.packet)
        self.assertEqual(r["abilities"],["fire","shift (условное применение)"])
        self.assertNotIn("hidden_npc_skill",str(r))
        self.assertNotIn("secret",str(r))

    def test_active_player_restrictions_and_recovery(self):
        self.packet["physical"]["injuries"]=[
            {"actor":"Ed","blocks":["fire"],"prevents_movement":True,"recovered":None,
             "evidence":"PRIVATE_SOURCE","lost_parts":[]},
            {"actor":"NPC","blocks":["hidden_npc_skill"],"prevents_movement":True,"recovered":None}]
        r=own_condition(self.packet)
        self.assertIn("передвижение ограничено",r["condition"])
        self.assertIn("fire",r["condition"])
        self.assertNotIn("PRIVATE_SOURCE",str(r))
        self.assertNotIn("hidden_npc_skill",str(r))
        self.packet["physical"]["injuries"][0]["recovered"]=7
        self.assertIn("нет активных",own_condition(self.packet)["condition"])

    def test_unknown_profile_is_not_a_healthy_state(self):
        self.packet["physical"]["profiles"].pop("Ed")
        self.assertEqual(own_condition(self.packet),{"condition":None,"abilities":None})

    def test_confirmed_death(self):
        self.packet["physical"]["deaths"]=[{"actor":"Ed"}]
        self.assertEqual(own_condition(self.packet)["condition"],"Гибель подтверждена.")
