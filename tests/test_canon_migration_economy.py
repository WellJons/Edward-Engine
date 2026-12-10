"""Private normalized political source and diagnostic profile contract."""
import copy
import unittest
from core.turns import digest
from test_canon_migration_geography import geography_fixture
from test_canon_migration_mapping import pack
from integrations.canon_migration_geography import prepare_geography
from integrations.canon_migration_economy import (prepare_economy,review_macro_profile,MODEL_SCOPE,validate_specs)

def inputs():
    data=geography_fixture()
    model={"food":300,"treasury":110,"military":50,"legitimacy":60,"production":12,"upkeep":8,"next_due":1440}
    data["factions"][0].update(model)
    data["live_polity_models"][0].update(scope=MODEL_SCOPE,model=model)
    # A second fictional polity; native roster must not retain default ones.
    row=copy.deepcopy(data["factions"][0])
    row.update(id="league",name="League",food=260)
    data["factions"].append(row)
    data["canon_polity_bindings"].append(data["canon_polity_bindings"][0]|{"faction":"league"})
    data["live_polity_models"].append(data["live_polity_models"][0]|{"faction":"league"})
    capture=pack(data)
    geo=prepare_geography(capture,reviewer="fixture")
    economy=prepare_economy(capture,geo,reviewer="fixture")
    decisions=[]
    for i,p in enumerate(economy["packet"]["records"]):
        decisions.append({"id":p["id"],"source_hash":digest(p),
            "spec":{"key":p["id"],"name":p["name"],"home":"auto","population":5.0+i,
                "allocation":{"farm":0.8,"woodcut":0.2},"endowment":{"farming":1.0},
                "stocks":{"grain":20.0+i,"wood":2.0}},
            "evidence":"Independent fictional calibration in native units; not converted from legacy indices"})
    return capture,geo,economy,decisions

class EconomyMigrationTests(unittest.TestCase):
    def test_source_counters_are_not_native_quantities(self):
        c,g,e,d=inputs()
        self.assertEqual(len(e["packet"]["records"]),2)
        league=next(r for r in e["packet"]["records"] if r["id"]=="league")
        self.assertEqual(league["initial_model"]["food"],300)
        self.assertEqual(league["current_model"]["food"],260)
        self.assertFalse(league["actual_population_known"])
        self.assertFalse(league["actual_stock_known"])
        p=review_macro_profile(c,g,e,decisions=d,reviewer="fixture")["packet"]
        self.assertEqual(len(p["polity_specs"]),2)
        self.assertEqual(p["polity_specs"][1]["stocks"]["grain"],21.0)
        self.assertNotEqual(p["polity_specs"][1]["population"],league["current_model"]["military"])
        self.assertFalse(p["canonical_activation_allowed"])
    def test_explicit_dispositions_and_identity_validation(self):
        c,g,e,d=inputs()
        for bad in (d[:-1],d+[d[0]], [d[0]|{"source_hash":"wrong"},d[1]],
                    [d[0]|{"spec":d[0]["spec"]|{"name":"Other"}},d[1]],
                    [d[0]|{"spec":d[0]["spec"]|{"population":0}},d[1]],
                    [d[0]|{"spec":d[0]["spec"]|{"allocation":{"farm":0.2}}},d[1]]):
            with self.assertRaises(ValueError):
                review_macro_profile(c,g,e,decisions=bad,reviewer="fixture")
        p=review_macro_profile(c,g,e,decisions=[d[0],d[1]|{"spec":None}],reviewer="fixture")
        self.assertEqual(len(p["packet"]["polity_specs"]),1)
        with self.assertRaises(ValueError):
            validate_specs([d[0]["spec"]|{"name":"Gaia"}])
