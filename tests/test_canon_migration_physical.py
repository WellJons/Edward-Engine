"""Private physical migration tests: fictional source rows only."""
import copy
import unittest
from core.turns import digest
from test_canon_migration_mapping import fixture,pack
from integrations.canon_migration_mapping import prepare_mapping
from integrations.canon_migration_physical import prepare_physical,review_profile,physical_summary

def physical_fixture():
    data=fixture()
    for a in data["actors"]:
        a["condition"]={"physical_condition":"Unknown" if a["id"]!="n1" else "Prior arm injury; exact recovery unknown"}
    def cap(code,status,conditions):
        return {"world":"runtime","actor":"n1","code":code,"batch":"b","source_id":"scene",
            "source_hash":digest("scene"),"status":status,"conditions":conditions,
            "description":"Fixture "+code,"limitations":"Reviewed limits"}
    data.update(canon_combat_capabilities=[cap("spark","established",[]),cap("flight","conditional",["Requires transformation"]),
        cap("divinity","unestablished",[]),cap("revive","forbidden",[])],
        abilities=[{"world":"runtime","actor":"n1","code":"spark","status":"established","note":"Fixture note"}],
        canon_combat_calibration=[{"world":"runtime","actor":"n1","batch":"b","source_id":"scene",
            "source_hash":digest("scene"),"domain":"fixture","estimate":50,"lower_bound":30,"upper_bound":80,"rationale":"Estimate only"}])
    for t in ("wounds","mobility","travel_resources","magic_styles","magic_focus_practice",
              "magic_refinement_attempts","magic_refinement_blueprints","magic_blueprint_receipts"):
        data[t]=[]
    data["canon_world_records"]=[{"world":"canon","batch":"b","source_id":"scene","kind":"Магия / система",
        "certainty":"Частично известно","summary":"Private uncertain magic law"},
        {"world":"canon","batch":"b","source_id":"scene","kind":"Артефакт",
        "certainty":"Подтверждено","summary":"Artifact source is not possession"}]
    return data

def prepare(data,names=None):
    c=pack(data)
    i=prepare_mapping(c,identities=names or {"human":"Traveler","n1":"Sailor","n2":"Clerk"},reviewer="fixture")
    m=prepare_physical(c,i,reviewer="fixture")
    return c,i,m

def selections(m):
    return [{"code":r["code"],"candidate_hash":digest(r),"cost":{"mana":2} if r["code"]=="spark" else {},
        "requires_stock":{},"requires_body":["hand"] if r["code"]=="spark" else [],
        "evidence":"Fixture: explicit reviewed cost and dependencies"} for r in m["packet"]["capabilities"]]

class PhysicalMigrationTests(unittest.TestCase):
    def test_statuses_conditions_and_estimates_remain_separate(self):
        c,i,m=prepare(physical_fixture())
        r=review_profile(c,i,m,actor="n1",holder="body:sailor",reviews=selections(m),reviewer="fixture")["packet"]
        a=r["profile"]["abilities"]
        self.assertEqual(a["spark"]["cost"],{"mana":2})
        self.assertEqual(a["flight"]["status"],"conditional")
        self.assertIn("Requires transformation",a["flight"]["limits"])
        self.assertEqual(a["revive"]["status"],"forbidden")
        self.assertEqual(a["divinity"]["status"],"unestablished")
        self.assertFalse(m["packet"]["calibrations"][0]["native_numeric_conversion_allowed"])
        self.assertIn("Prior arm injury",str(m["packet"]["conditions"]))
        self.assertEqual(physical_summary(m)["legacy_wounds"],0)
        self.assertEqual(physical_summary(m)["magic_catalog_records"],2)
        self.assertTrue(all(not r["native_activation_allowed"] for r in m["packet"]["magic_catalog"]))
        self.assertNotIn("Private uncertain magic law",str(r))
        self.assertFalse(r["publication_allowed"])
        self.assertFalse(m["packet"]["canonical_activation_allowed"])
    def test_conflict_and_missing_cost_rejected(self):
        data=physical_fixture()
        c,i,m=prepare(data)
        reviews=selections(m)
        bad=copy.deepcopy(reviews)
        bad[0].pop("cost")
        with self.assertRaises(ValueError):
            review_profile(c,i,m,actor="n1",holder="body:sailor",reviews=bad,reviewer="fixture")
        data["abilities"][0]["status"]="forbidden"
        c,i,m=prepare(data)
        self.assertEqual(physical_summary(m)["unresolved"],1)
        with self.assertRaises(ValueError):
            review_profile(c,i,m,actor="n1",holder="body:sailor",reviews=selections(m),reviewer="fixture")
    def test_wrong_source_and_other_actor_rejected(self):
        data=physical_fixture()
        c,i,m=prepare(data)
        with self.assertRaises(ValueError):
            review_profile(c,i,m,actor="n2",holder="body:clerk",reviews=selections(m),reviewer="fixture")
        data["canon_combat_capabilities"][0]["source_hash"]="wrong"
        with self.assertRaises(ValueError):
            prepare(data)
