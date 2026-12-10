"""Read-only source capture envelope and boundary contracts."""
import copy
import unittest
from core.turns import digest
from integrations.postgres_migration_source import _status,_section,validate_capture

class MigrationSourceTests(unittest.TestCase):
    def fixture(self):
        expected={"world":"runtime","revision":112,"minute":0,"source_scene":294,
            "source_id":"fixture","source_hash":"fixture-hash","endpoint":"Await human answer."}
        status={"world":{"id":"runtime","revision":112,"minute":0,"mode":"sandbox"},
            "runtime":{k:expected[k] for k in ("source_scene","source_id","source_hash","endpoint")}}
        status["runtime"].update(status="await_player",active_request=None)
        return expected,status
    def test_exact_stopped_boundary(self):
        expected,status=self.fixture()
        self.assertEqual(_status(status,expected),expected)
        for key,value in (("source_scene",293),("source_hash","old"),("active_request","pending"),
                          ("status","turn_open"),("endpoint","Different ending.")):
            wrong=copy.deepcopy(status)
            wrong["runtime"][key]=value
            with self.assertRaises(ValueError):
                _status(wrong,expected)
    def test_capture_is_order_independent_and_rejects_tampered_rows(self):
        cols=[{"name":"world","type":"text"},{"name":"id","type":"text"}]
        rows=[{"world":"runtime","id":"b"},{"world":"runtime","id":"a"}]
        section=_section("actors",cols,rows,scope="world")
        self.assertEqual(section,_section("actors",cols,list(reversed(rows)),scope="world"))
        p={"schema":1,"status":"private_source_captured","boundary":self.fixture()[0],
           "canon_world":"canon","sections":[section],"unmapped_tables":[],
           "canonical_activation_allowed":False}
        r={"packet":p,"hash":digest(p)}
        self.assertEqual(validate_capture(r),p)
        bad=copy.deepcopy(r)
        bad["packet"]["sections"][0]["rows"][0]["id"]="changed"
        bad["hash"]=digest(bad["packet"])
        with self.assertRaises(ValueError):
            validate_capture(bad)
        bad=copy.deepcopy(r)
        bad["packet"]["unmapped_tables"]=[{"table":"actors"}]
        bad["hash"]=digest(bad["packet"])
        with self.assertRaises(ValueError):
            validate_capture(bad)


    def test_actor_audit_never_treats_unlinked_claim_as_personal_knowledge(self):
        from integrations.postgres_migration_source import audit_actor_links
        w="runtime"
        data={"actors":[{"world":w,"id":"ed","controller":"player","alive":True},
                        {"world":w,"id":"npc","controller":"world","alive":True}],
              "canon_character_state":[{"world":w,"actor":"ed"},{"world":w,"actor":"npc"}],
              "canon_claims":[{"world":w,"id":"claim","certainty":"rumor","statement":"Private claim"}],
              "canon_claim_access":[{"world":w,"actor":"npc","claim":"claim","access":"heard","channel":"message"}],
              "canon_relationship_anchors":[{"world":w,"actor":"ed","other":"npc"}]}
        def pack(data):
            sections=[_section(k,[],v,scope="world") for k,v in sorted(data.items())]
            p={"schema":1,"status":"private_source_captured","boundary":self.fixture()[0],
                "canon_world":"canon","sections":sections,"unmapped_tables":[],
                "canonical_activation_allowed":False}
            return {"packet":p,"hash":digest(p)}
        report=audit_actor_links(pack(data))
        self.assertEqual(report["actor_count"],2)
        self.assertEqual(report["claim_access_count"],1)
        self.assertNotIn("Private claim",str(report))
        self.assertFalse(report["canonical_activation_allowed"])
        for table,key,value in (("canon_claim_access","claim","unknown"),
                                ("canon_claim_access","actor","unknown"),
                                ("canon_relationship_anchors","other","unknown"),
                                ("canon_character_state","actor","unknown")):
            bad=copy.deepcopy(data)
            bad[table][0][key]=value
            with self.assertRaises(ValueError):
                audit_actor_links(pack(bad))
