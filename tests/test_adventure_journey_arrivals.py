"""Pure scheduled-journal selection: never advance past a witnessed event."""
import threading
import unittest
from types import SimpleNamespace
from integrations.adventure_journey_arrivals import due_arrivals
from integrations.adventure_journeys import Journey,transit_id
from integrations.adventure_routes import Route


class FakeWorld:
    def __init__(self):
        self.lock=threading.RLock()
        self.clock_minutes=100
        self.player_location_id="river_station"
        self.story=SimpleNamespace(ended=False,storylets={},fired={})
        self.director=SimpleNamespace(active=True)
        self.people={
            name:SimpleNamespace(location_id=transit_id(name))
            for name in ("Oren","Mera","Tarin")}
        self.locations={"watch_house","storehouse","river_station","tower"}

    def get_npc(self,name):
        return self.people.get(name)

    def get_location(self,name):
        return SimpleNamespace(location_id=name) if name in self.locations else None


class ScheduledReviewTests(unittest.TestCase):
    def setUp(self):
        self.world=FakeWorld()
        self.routes=SimpleNamespace(world=self.world,_closed=False,routes={
            ("watch_house","storehouse"):Route("watch_house","storehouse",60),
            ("watch_house","river_station"):Route("watch_house","river_station",60),
            ("watch_house","tower"):Route("watch_house","tower",60)})
        self.trips={
            "Oren":Journey("Oren","watch_house","storehouse",70,130,"traveling"),
            "Mera":Journey("Mera","watch_house","river_station",70,145,"traveling")}
        self.journeys=SimpleNamespace(world=self.world,_closed=False,_broken=False,
            routes=self.routes,pending=lambda:dict(self.trips))

    def test_existing_remote_journey_offered_when_only_later_witness_arrives(self):
        candidates=due_arrivals(self.world,self.journeys)
        self.assertEqual(["Oren"],[x["actor"] for x in candidates])
        self.assertEqual(30,candidates[0]["minutes"])

    def test_earlier_or_simultaneous_witness_blocks_remote_time_jump(self):
        for due in (120,130):
            self.trips["Mera"]=Journey("Mera","watch_house","river_station",
                                       70,due,"traveling")
            with self.subTest(due=due):
                self.assertEqual([],due_arrivals(self.world,self.journeys))

    def test_simultaneous_private_arrivals_are_grouped_for_one_review(self):
        del self.trips["Mera"]
        self.trips["Tarin"]=Journey("Tarin","watch_house","tower",
                                    70,130,"traveling")
        candidates=due_arrivals(self.world,self.journeys)
        self.assertEqual(["Oren","Tarin"],[x["actor"] for x in candidates])
        self.assertEqual({130},{x["due"] for x in candidates})

    def test_blocked_original_route_is_not_teleported(self):
        self.trips["Oren"]=Journey("Oren","watch_house","storehouse",
                                   70,None,"blocked",remaining=20)
        self.assertEqual([],due_arrivals(self.world,self.journeys))
        self.trips["Oren"]=Journey("Oren","watch_house","storehouse",
                                   70,130,"traveling")
        self.routes.routes[("watch_house","storehouse")]=Route(
            "watch_house","storehouse",60,False)
        with self.assertRaises(ValueError):
            due_arrivals(self.world,self.journeys)


if __name__=="__main__":
    unittest.main()
