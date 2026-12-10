"""Private geography/politics projection with synthetic source rows."""
import copy
import unittest
from core.turns import digest
from test_canon_migration_mapping import fixture,pack
from integrations.canon_migration_geography import prepare_geography,review_route_durations,geography_summary

def geography_fixture():
    data=fixture()
    w="runtime"
    for r in data["actors"]:
        if r["id"]=="n2":
            r["location"]="unconfirmed:clerk"
    def place(i,name):
        return {"world":w,"id":i,"name":name,"region":"fixture region","shelter":True}
    def rule(i,value):
        return {"rule_id":i,"batch":"b","source_id":"scene","source_hash":digest("scene"),
            "value":value,"evidence":"fixture source"}
    def route(i,origin,destination,mode):
        return {"world":w,"id":i,"origin":origin,"destination":destination,"distance_m":4000,
            "mode":mode,"terrain_factor":100,"weather_factor":100,"open":True,"rest_possible":False}
    data.update(places=[place("harbor","Harbor"),place("hill","Hill")],
        factions=[{"world":w,"id":"crown","name":"Crown","food":300,"military":50}],
        canon_place_bindings=[{"world":w,"place":"harbor","rule_id":"place-rule",
            "source_hash":digest("scene"),"model_shelter":True}],
        canon_polity_bindings=[{"world":w,"faction":"crown","rule_id":"polity-rule","source_hash":digest("scene")}],
        canon_world_calibrations=[rule("place-rule",{"name":"Harbor"}),rule("polity-rule",{"type":"kingdom"})],
        live_polity_models=[{"world":w,"faction":"crown","rule_id":"polity-rule",
            "scope":"model","model":{"food":300,"military":50}}],
        affiliations=[{"world":w,"actor":"n1","faction":"crown","role":"guard","status":"active"}],
        canon_polity_constituents=[{"world":w,"polity":"crown","member":"historical-territory","kind":"territory"}],
        travel_routes=[route("foot","harbor","hill","walk"),route("ride","harbor","hill","horse")],
        journeys=[],
        canon_travel_memories=[{"source_id":"scene","origin":"old-town","destination":"harbor","approximate_days":5}],
        canon_world_records=[{"world":"canon","batch":"b","source_id":"scene","kind":"Город / место",
            "certainty":"Частично известно","summary":"Unknown details"},{"world":"canon","batch":"b",
            "source_id":"scene","kind":"Государство","certainty":"Подтверждено","summary":"Crown"},
            {"world":"canon","batch":"b","source_id":"scene","kind":"Тайна","summary":"OTHER_SECRET"}])
    return data

class GeographyTests(unittest.TestCase):
    def setUp(self):
        self.data=geography_fixture()
    def mapping(self):
        c=pack(self.data)
        return c,prepare_geography(c,reviewer="fixture")
    def test_unknown_positions_and_legacy_resources_are_not_activated(self):
        c,m=self.mapping()
        p=m["packet"]
        self.assertEqual(len(p["places"]),2)
        self.assertEqual(geography_summary(m)["unresolved_actor_locations"],1)
        self.assertFalse(next(x for x in p["positions"] if x["actor"]=="n2")["native_placement_allowed"])
        self.assertEqual(p["polities"][0]["legacy_runtime_row"]["food"],300)
        self.assertFalse(p["polities"][0]["native_stock_activation_allowed"])
        self.assertEqual(len(p["world_catalog"]),2)
        self.assertNotIn("OTHER_SECRET",str(p))
        self.assertEqual(p["constituents"][0]["member"],"historical-territory")
        self.assertEqual(len(p["polities"]),1)
        self.assertFalse(p["canonical_activation_allowed"])
    def test_routes_need_exact_explicit_duration_and_no_mode_collision(self):
        c,m=self.mapping()
        loc={"harbor":"port","hill":"hill"}
        candidates={r["id"]:r for r in m["packet"]["routes"]}
        kw=dict(locations=loc,reviewer="fixture")
        def route(i):
            return {"route":i,"source_hash":candidates[i]["source_hash"],"minutes":60,"evidence":"fixture reviewed conversion"}
        approved=review_route_durations(c,m,reviews=[route("foot")],**kw)["packet"]
        self.assertEqual(approved["native_routes"],[{"origin":"port","destination":"hill","minutes":60,"open":True}])
        self.assertEqual(approved["unmapped_routes"],["ride"])
        for bad in ([route("foot"),route("ride")],[route("foot")|{"source_hash":"wrong"}],
                    [route("foot")|{"route":"scene"}],[route("foot")|{"minutes":0}]):
            with self.assertRaises(ValueError):
                review_route_durations(c,m,reviews=bad,**kw)
        self.data["travel_routes"]=[]
        c,m=self.mapping()
        self.assertEqual(review_route_durations(c,m,reviews=[],**kw)["packet"]["native_routes"],[])
        self.assertEqual(geography_summary(m)["historical_travel_records"],1)
    def test_binding_and_position_errors_fail_closed(self):
        for table,key,value in (("canon_place_bindings","source_hash","wrong"),
            ("live_polity_models","rule_id","wrong"),("travel_routes","destination","unknown"),
            ("actors","location","unknown"),("affiliations","faction","unknown")):
            original=self.data
            self.data=copy.deepcopy(original)
            self.data[table][0][key]=value
            with self.assertRaises(ValueError):
                self.mapping()
            self.data=original
