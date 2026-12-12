import unittest

from integrations.adventure_agenda import prioritize_options,default_option


def option(n,kind):
    return {"id":f"{n:064x}","kind":kind,"args":{"n":n}}


class AgendaRotationTests(unittest.TestCase):
    def test_due_native_consequences_remain_before_rotating_work(self):
        rows=[option(1,"native_economic_initiative"),option(2,"formation_arrival"),
              option(3,"native_timed_boundary"),option(4,"local_initiative"),
              option(5,"native_journey_arrival")]
        rows[4]["args"]["minutes"]=30
        ranked=prioritize_options(rows,cursor=0)
        self.assertEqual([x["kind"] for x in ranked[:3]],
            ["formation_arrival","native_timed_boundary","native_journey_arrival"])

    def test_near_journey_arrival_is_urgent_but_distant_trip_uses_travel_lane(self):
        rows=[option(1,"native_journey_arrival"),option(2,"native_economic_initiative"),
              option(3,"native_political_initiative")]
        rows[0]["args"]["minutes"]=180
        distant=prioritize_options(rows,cursor=0)
        self.assertNotEqual(distant[0]["kind"],"native_journey_arrival")
        rows[0]["args"]["minutes"]=30
        near=prioritize_options(rows,cursor=0)
        self.assertEqual(near[0]["kind"],"native_journey_arrival")

    def test_world_domains_rotate_with_accepted_native_history(self):
        rows=[option(1,"psychology_proposal"),option(2,"native_political_initiative"),
              option(3,"native_economic_initiative"),option(4,"native_journey_arrival"),
              option(5,"local_initiative"),option(6,"regional_crisis_review"),
              option(7,"frontier_expansion")]
        a=prioritize_options(rows,cursor=0)
        b=prioritize_options(rows,cursor=1)
        self.assertNotEqual([x["kind"] for x in a],[x["kind"] for x in b])
        self.assertEqual({x["id"] for x in a},{x["id"] for x in rows})
        self.assertEqual({x["id"] for x in b},{x["id"] for x in rows})

    def test_protected_world_agency_survives_large_backlog(self):
        rows=[option(i,"psychology_proposal") for i in range(40)]
        rows += [option(50,"local_initiative"),option(51,"remote_initiative"),
                 option(52,"native_political_initiative"),option(53,"native_economic_initiative"),
                 option(54,"native_journey_arrival")]
        ranked=prioritize_options(rows,cursor=14,limit=20)
        kinds={x["kind"] for x in ranked}
        self.assertTrue({"local_initiative","remote_initiative",
            "native_political_initiative","native_economic_initiative",
            "native_journey_arrival"}<=kinds)
        self.assertLessEqual(len(ranked),20)

    def test_local_provider_does_not_get_blocked_by_nonurgent_specialist_work(self):
        rows=[option(1,"frontier_expansion"),option(2,"local_initiative"),
              option(3,"native_political_initiative")]
        profile={"mode":"local_ollama"}
        self.assertEqual(default_option(rows),rows[0])
        self.assertEqual(default_option(rows,local_profile=profile),rows[1])
        self.assertEqual(default_option(rows[:1],local_profile=profile),rows[0])
        due=option(4,"native_journey_arrival")
        due["args"]["minutes"]=20
        self.assertEqual(default_option([due,*rows],local_profile=profile),due)
        due["args"]["minutes"]=180
        self.assertEqual(default_option([due,*rows],local_profile=profile),rows[1])
        timer=option(5,"native_timed_boundary")
        self.assertEqual(default_option([timer,*rows],local_profile=profile),timer)

    def test_fixture_visible_continuation_retains_private_agenda_and_urgent_boundary(self):
        rows=[option(1,"offscreen_development"),option(2,"remote_initiative"),
              option(3,"commander_initiative"),option(4,"local_initiative")]
        self.assertEqual(default_option(rows),rows[0])
        self.assertEqual(default_option(rows,visible_continuation=True),rows[2])
        self.assertEqual(default_option(rows,visible_continuation=True,
            local_profile={"mode":"local_ollama"}),rows[3])
        self.assertEqual(default_option(rows[:2],visible_continuation=True),rows[0])
        due=option(5,"formation_arrival")
        self.assertEqual(default_option([due,*rows],visible_continuation=True),due)

    def test_rejects_duplicate_or_malformed_agenda_options(self):
        row=option(1,"local_initiative")
        for rows,cursor,limit in (([row,row],0,31),([{"id":"bad","kind":"x","args":{}}],0,31),
                                  ([row],-1,31),([row],0,0),("bad",0,31)):
            with self.subTest(rows=rows,cursor=cursor,limit=limit):
                with self.assertRaises(ValueError):
                    prioritize_options(rows,cursor=cursor,limit=limit)


if __name__=="__main__":
    unittest.main()
