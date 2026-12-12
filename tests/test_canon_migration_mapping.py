"""Private mapping contract with synthetic legacy rows."""
import copy
import unittest
from core.turns import digest
from integrations.postgres_migration_source import _section
from integrations.canon_migration_mapping import (prepare_mapping,review_actor_claims,mapping_summary,
    material_candidates,review_actor_material)

def fixture():
    w="runtime"
    def a(id,name,controller):
        return {"world":w,"id":id,"name":name,"controller":controller,"alive":True,"location":"harbor"}
    def c(id):
        return {"world":w,"actor":id,"batch":"b","source_id":id+"-card"}
    def claim(id,statement,certainty="confirmed"):
        return {"world":w,"id":id,"batch":"b","source_id":"scene","statement":statement,"certainty":certainty}
    def access(actor,claim,mode,perception=None):
        return {"world":w,"actor":actor,"claim":claim,"access":mode,"channel":"fixture channel",
                "perceived_statement":perception}
    data={"actors":[a("human","Traveler","player"),a("n1","Sailor","world"),a("n2","Clerk","world")],
          "canon_character_state":[c(i) for i in ("human","n1","n2")],
          "canon_agent_grounding":[c(i)|{"source_hash":digest(i+"-card"),"memory":{"promise":i+"_PERSONAL_PROMISE"},
              "goal":i+"_OWN_GOAL"} for i in ("n1","n2")],
          "canon_claims":[claim("a","TRUE_SEEN"),claim("b","FULL_HIDDEN_CAUSE"),claim("c","UNDL_SECRET"),
              claim("d","UNKNOWN_SECRET"),claim("e","UNCONFIRMED_SECRET","rumor"),claim("f","OTHER_ACTOR_SECRET")],
          "canon_claim_access":[access("n1","a","reported"),access("n1","b","limited_perception","ONLY_A_FLASH"),
              access("n1","c","not_delivered"),access("n1","d","unknown"),access("n1","e","reported"),
              access("n2","f","direct")],
          "canon_relationship_anchors":[{"world":w,"actor":"n1","other":"n2","batch":"b","source_id":"n1-card",
              "source_memory":"N1_RELATIONSHIP_MEMORY","relationship_note":"own source"}],
          "canon_source_snapshots":[{"batch":"b","source_id":i,"content_hash":digest(i)}
               for i in ("human-card","n1-card","n2-card","scene")]}
    return data

def pack(data):
    p={"schema":1,"status":"private_source_captured","boundary":{"world":"runtime","source_scene":1},
        "canon_world":"canon","sections":[_section(t,[],rows,scope="batch" if t=="canon_source_snapshots" else "world")
            for t,rows in sorted(data.items())],"unmapped_tables":[],"canonical_activation_allowed":False}
    return {"packet":p,"hash":digest(p)}

class MappingTests(unittest.TestCase):
    def setUp(self):
        self.data=fixture()
        self.capture=pack(self.data)
        self.names={"human":"Traveler","n1":"Sailor","n2":"Clerk"}
    def mapping(self,capture=None,names=None):
        return prepare_mapping(capture or self.capture,identities=names or self.names,reviewer="fixture review")
    def test_exact_access_and_actor_separation(self):
        m=self.mapping()
        a=next(x for x in m["packet"]["actors"] if x["actor"]=="n1")
        self.assertEqual(len(a["withheld"]),3)
        self.assertEqual(a["relationships"][0]["native_other"],"Clerk")
        approved=[digest(c) for c in a["known_claim_candidates"]]
        recall=review_actor_claims(self.capture,m,actor="n1",reviewed_hashes=approved,reviewer="fixture review")
        self.assertIn("ONLY_A_FLASH",str(recall))
        self.assertIn("Received account",str(recall))
        for marker in ("FULL_HIDDEN_CAUSE","UNDL_SECRET","UNKNOWN_SECRET","UNCONFIRMED_SECRET","OTHER_ACTOR_SECRET"):
            self.assertNotIn(marker,str(recall))
        other=next(x for x in m["packet"]["actors"] if x["actor"]=="n2")
        with self.assertRaises(ValueError):
            review_actor_claims(self.capture,m,actor="n1",reviewed_hashes=[digest(other["known_claim_candidates"][0])],
                reviewer="fixture review")
        self.assertEqual(mapping_summary(m)["known_candidates"],3)
        self.assertFalse(recall["packet"]["new_world_fact"])
        self.assertFalse(m["packet"]["canonical_activation_allowed"])
    def test_missing_source_and_colliding_names_fail_closed(self):
        with self.assertRaises(ValueError):
            self.mapping(names=self.names|{"n2":"sailor"})
        self.data["canon_agent_grounding"][0]["source_hash"]="wrong"
        c=pack(self.data)
        m=self.mapping(c)
        with self.assertRaises(ValueError):
            review_actor_claims(c,m,actor="n1",reviewed_hashes=[],reviewer="fixture review")
        with self.assertRaises(ValueError):
            review_actor_claims(c,self.mapping(),actor="n1",reviewed_hashes=[],reviewer="fixture review")
    def test_limited_perception_never_falls_back_to_full_claim(self):
        self.data["canon_claim_access"][1]["perceived_statement"]=None
        m=self.mapping(pack(self.data))
        a=next(x for x in m["packet"]["actors"] if x["actor"]=="n1")
        self.assertIn("claim_needs_source_review",a["issues"])
        self.assertNotIn("FULL_HIDDEN_CAUSE",str(a))


    def test_personal_material_review_separates_characterization_and_relationships(self):
        m=self.mapping()
        material=material_candidates(self.capture,m,actor="n1")
        records=material["packet"]["candidates"]
        self.assertIn("n1_PERSONAL_PROMISE",str(records))
        self.assertNotIn("n2_PERSONAL_PROMISE",str(records))
        review=review_actor_material(self.capture,m,material,
            reviewed_hashes=[digest(r) for r in records],reviewer="fixture review")["packet"]
        self.assertEqual([r["text"] for r in review["memory"]],["n1_PERSONAL_PROMISE"])
        self.assertEqual([r["text"] for r in review["characterization"]],["n1_OWN_GOAL"])
        self.assertEqual(len(review["relationships"]),2)
        self.assertTrue(all(r["other"]=="n2" for r in review["relationships"]))
        self.assertFalse(review["publication_allowed"])
        other=material_candidates(self.capture,m,actor="n2")
        with self.assertRaises(ValueError):
            review_actor_material(self.capture,m,material,
                reviewed_hashes=[digest(other["packet"]["candidates"][0])],reviewer="fixture review")
        changed=copy.deepcopy(material)
        changed["packet"]["candidates"][0]["text"]="invented"
        changed["hash"]=digest(changed["packet"])
        with self.assertRaises(ValueError):
            review_actor_material(self.capture,m,changed,reviewed_hashes=[],reviewer="fixture review")


    def test_batch_personal_material_preserves_other_actors_when_one_needs_review(self):
        from unittest.mock import patch
        from integrations.canon_migration_mapping import personal_material_catalog
        self.data["canon_agent_grounding"][1]["memory"]={"bad":["not a supported field"]}
        c=pack(self.data)
        m=self.mapping(c)
        with patch("integrations.canon_migration_mapping.prepare_mapping",wraps=prepare_mapping) as verify:
            catalog=personal_material_catalog(c,m)
        self.assertEqual(verify.call_count,1)
        self.assertEqual([x["packet"]["actor"] for x in catalog["actors"]],["n1"])
        self.assertEqual([x["actor"] for x in catalog["pending_actors"]],["n2"])
        self.assertEqual(catalog["actors"][0],material_candidates(c,m,actor="n1"))
        self.assertNotIn("n2_OWN_GOAL",str(catalog["actors"]))
        self.assertFalse(catalog["canonical_activation_allowed"])
        changed=copy.deepcopy(m)
        changed["packet"]["actors"][0]["native_name"]="Wrong"
        with self.assertRaises(ValueError):
            personal_material_catalog(c,changed)
