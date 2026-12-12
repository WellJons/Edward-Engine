"""Fair HOT/WARM ordering is deterministic and independent of LLM prompts."""
import unittest
from integrations.adventure_world_initiative import rank_candidates


def actor(name, tier, tick, salient=False):
    return {"actor":name,"tier":tier,"last_active_tick":tick,
            "local_salient":salient}


class NativeInitiativeRankTests(unittest.TestCase):
    def test_remote_character_is_not_starved_by_repeated_local_turns(self):
        rows=[actor("Tarin","hot",10),actor("Mera","hot",10),
              actor("Oren","warm",2)]
        choices=rank_candidates(rows)
        self.assertEqual(["Oren","Mera","Tarin"],[x["actor"] for x in choices])
        self.assertEqual("remote_initiative",choices[0]["kind"])
        rows[2]["last_active_tick"]=11
        self.assertEqual(["Mera","Tarin","Oren"],
                         [x["actor"] for x in rank_candidates(rows)])

    def test_without_salient_local_actor_original_last_active_order_is_preserved(self):
        rows=[actor("Mera","hot",3),actor("Tarin","hot",10),actor("Oren","warm",11)]
        self.assertEqual(["Mera","Tarin","Oren"],
                         [x["actor"] for x in rank_candidates(rows)])

    def test_actual_local_personal_salience_precedes_remote_background(self):
        rows=[actor("Tarin","hot",18,True),
              actor("Oren","warm",1),actor("Mera","hot",3)]
        self.assertEqual(["Tarin","Oren","Mera"],
                         [x["actor"] for x in rank_candidates(rows)])
        rows[0]["local_salient"]=False
        self.assertEqual("Oren",rank_candidates(rows)[0]["actor"])

    def test_remote_actor_gets_reserved_slot_under_multiple_salient_local_people(self):
        rows=[actor("Tarin","hot",20,True),actor("Mera","hot",18,True),
              actor("Veld","hot",16,True),actor("Oren","warm",2),
              actor("Ilya","warm",4)]
        choices=rank_candidates(rows,limit=3)
        self.assertEqual(["Veld","Oren","Mera"],[x["actor"] for x in choices])
        self.assertEqual("local_initiative",choices[0]["kind"])
        self.assertEqual("remote_initiative",choices[1]["kind"])

    def test_stable_ties_and_bounds(self):
        rows=[actor("Oren","warm",4), actor("Tarin","hot",4),
              actor("Mera","hot",4)]
        self.assertEqual(["Mera","Tarin","Oren"],
                         [x["actor"] for x in rank_candidates(rows)])
        self.assertEqual(1,len(rank_candidates(rows,limit=1)))
        for bad in ([actor("A","warm",0,True)],
                    [actor("A","warm",0),actor("A","warm",1)],
                    [actor("A","dead",0)], [actor("A","hot",-1)]):
            with self.subTest(rows=bad), self.assertRaises(ValueError):
                rank_candidates(bad)
        with self.assertRaises(ValueError):
            rank_candidates(rows,limit=0)


if __name__=="__main__":
    unittest.main()
