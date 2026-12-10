"""Historical source version and protagonist boundary tests, fictional data only."""
import copy
import unittest
from core.turns import digest
from integrations.postgres_migration_source import _section
from integrations.canon_migration_history import inventory,review_history
from integrations.canon_migration_player import player_source,review_player_resume
from test_canon_migration_mapping import fixture

def inputs():
    data=fixture()
    current="The traveler waits. His inventory is explicitly empty."
    body="The traveler heard a promise. OFFSCREEN_SECRET_968"
    old="REVOKED_VERSION_968"
    def snap(source,hash,role,body,batch="b"):
        return {"source_id":source,"content_hash":hash,"source_role":role,"body":body,"batch":batch}
    data["canon_source_snapshots"]=[snap("current","now","current_scene",current),
        snap("history","new","historical_scene",body),snap("history","old","historical_scene",old),
        snap("human-card",digest("human-card"),"character","Fixture protagonist condition.")]
    data["canon_import_batches"]=[{"id":"b","world":"canon","status":"reviewed"}]
    data["canon_checkpoint"]=[{"world":w,"batch":"b","source_id":"current","scene_no":7,
        "world_date":"Fixture date","endpoint":"Await human answer.","player_choice_open":True,
        "choice_scope":"Answer only","forbidden_assumptions":"No invented action"} for w in ("canon","runtime")]
    for a in data["actors"]:
        a["condition"]={"injuries":"Uncertain"} if a["controller"]=="player" else {}
        a["profile"]={}
    p={"schema":1,"status":"private_source_captured","boundary":{"world":"runtime","source_id":"current",
        "source_hash":"now","source_scene":7,"endpoint":"Await human answer."},
        "canon_world":"canon","sections":[_section(k,[],rows,scope="world") for k,rows in sorted(data.items())],
        "unmapped_tables":[],"canonical_activation_allowed":False}
    capture={"packet":p,"hash":digest(p)}
    decisions=[{"source_id":"history","source_hash":"old","decision":"exclude","evidence":"rollback","passages":[]},
        {"source_id":"history","source_hash":"new","decision":"include","evidence":"fixture chronology",
         "passages":[{"start":0,"end":len("The traveler heard a promise."),"text":"The traveler heard a promise.",
                     "access_evidence":"fixture direct witness"}]},
        {"source_id":"current","source_hash":"now","decision":"defer","evidence":"current boundary, not prior history","passages":[]}]
    plan_p={"capture":capture["hash"],"boundary":p["boundary"],"player":"Traveler","status":"private_integrated_rehearsal_plan"}
    return capture,decisions,{"packet":plan_p,"hash":digest(plan_p)}

class HistoryMigrationTests(unittest.TestCase):
    def test_exact_versions_and_private_excerpts(self):
        c,d,_=inputs()
        inv=inventory(c)
        r=review_history(c,inv,viewer="Traveler",decisions=d,reviewer="fixture")
        self.assertEqual(len(inv["packet"]["versions"]),3)
        self.assertEqual(len(r["packet"]["passages"]),1)
        self.assertNotIn("OFFSCREEN_SECRET_968",str(r))
        self.assertNotIn("REVOKED_VERSION_968",str(r))
        with self.assertRaises(ValueError):
            review_history(c,inv,viewer="Sailor",decisions=d,reviewer="fixture")
        with self.assertRaises(ValueError):
            review_history(c,inv,viewer="Traveler",decisions=d[:-1],reviewer="fixture")
        altered=copy.deepcopy(d)
        altered[1]["passages"][0]["text"]="Invented promise."
        with self.assertRaises(ValueError):
            review_history(c,inv,viewer="Traveler",decisions=altered,reviewer="fixture")
    def test_player_source_and_unknown_inventory_fail_closed(self):
        c,d,plan=inputs()
        source=player_source(c)
        self.assertEqual(source["packet"]["calendar_label"],"Fixture date")
        self.assertFalse(source["packet"]["inventory_complete"])
        now={"source_id":"current","source_hash":"now","quote":"The traveler waits."}
        evidence={"inventory_complete":True,"inventory":[now|{"quote":"His inventory is explicitly empty."}],
            "status":[{"source_id":"human-card","source_hash":digest("human-card"),"quote":"Fixture protagonist condition."}],
            "observation":[now]}
        kw=dict(inventory=[],status="Fixture reviewed uncertain condition",observation="The traveler waits.",
            evidence=evidence,reviewer="fixture",scope="synthetic")
        r=review_player_resume(c,plan,source,**kw)
        self.assertEqual(r["packet"]["resume"]["packet"]["inventory"],[])
        with self.assertRaises(ValueError):
            review_player_resume(c,plan,source,**(kw|{"evidence":evidence|{"inventory_complete":False}}))
        with self.assertRaises(ValueError):
            review_player_resume(c,plan,source,**(kw|{"evidence":evidence|{"inventory":[
                {"source_id":"history","source_hash":"old","quote":"REVOKED_VERSION_968"}]}}))
        inv=inventory(c)
        hr=review_history(c,inv,viewer="Traveler",decisions=d,reviewer="fixture")
        bad=evidence|{"inventory":[{"source_id":"history","source_hash":"old","quote":"REVOKED_VERSION_968"}]}
        with self.assertRaises(ValueError):
            review_player_resume(c,plan,source,**(kw|{"evidence":bad}),history_inventory=inv,history_review=hr)
