"""Real-model probe gate contracts; simulated receipt shapes only."""
import copy
import unittest
from core.turns import digest
from integrations.native_model_readiness import review_probes

PROFILE={"mode":"local_ollama","endpoint":"http://127.0.0.1:11434",
    "model":"diagnostic:latest","model_digest":"a"*64,
    "embedding_model":"diagnostic-embed:latest","embedding_digest":"b"*64}

def seal(p):
    return {"packet":p,"hash":digest(p)}

def receipt(long):
    return seal({"scope":"synthetic","status":"passed","long_recall":long,
        "world_advanced":False,"semantic_quality":"requires_review",
        "provider_isolation_proven":False,"model_mode":"local_ollama",
        "model_profile":copy.deepcopy(PROFILE),
        "actors":[{"actor":a,"private_recall":True,"old_recall":long,
            "valid_choice":True,"sample":"Fixture example of reviewed response.",
            "metrics":{"own_marker_in_prompt":True}} for a in ("Tarin","Mera")]})

class ModelReadinessTests(unittest.TestCase):
    def setUp(self):
        self.recent,self.long=receipt(False),receipt(True)
    def review(self,recent,long):
        return {"recent_hash":recent["hash"],"long_hash":long["hash"],
            "reviewer":"fixture external reviewer","accepted":True,"evidence":"Synthetic contract only."}
    def test_exact_profiles_and_review_bound_to_both_receipts(self):
        r=review_probes(self.recent,self.long,review=self.review(self.recent,self.long),scope="synthetic")["packet"]
        self.assertEqual(r["profile"],PROFILE)
        self.assertFalse(r["canonical_activation_allowed"])
        self.assertFalse(r["semantic_story_quality_proven"])
        self.assertFalse(r["provider_isolation_proven"])
        for review in (self.review(self.recent,self.long)|{"accepted":False},
                       self.review(self.recent,self.long)|{"long_hash":"wrong"}):
            with self.assertRaises(ValueError):
                review_probes(self.recent,self.long,review=review,scope="synthetic")
    def test_mismatched_artifact_fixture_and_missing_long_recall_fail(self):
        for update in ({"model_profile":PROFILE|{"embedding_digest":"c"*64}},
                       {"model_mode":"fixture","model_profile":{"mode":"fixture"}},
                       {"long_recall":False},{"world_advanced":True},
                       {"actors":[]}):
            wrong=seal(self.long["packet"]|update)
            with self.assertRaises(ValueError):
                review_probes(self.recent,wrong,review=self.review(self.recent,wrong),scope="synthetic")
        with self.assertRaises(ValueError):
            review_probes(self.recent,self.long,review=self.review(self.recent,self.long),scope="canonical")
