"""Independent reviewer transport and exact draft gates (no real model in CI)."""
import json
import unittest
from unittest.mock import patch

from scripts import native_local_review as review


class FakeClient:
    def __init__(self, response):
        self.response = response
        self.calls = []
    def list(self):
        return {"models": [{"model": "qwen:latest", "digest": "a" * 64}]}
    def chat(self, **kw):
        self.calls.append(kw)
        return {"message": {"content": json.dumps(self.response)}}


class LocalReviewTests(unittest.TestCase):
    def setUp(self):
        self.packet = {"draft_hash": "b" * 64, "scope": "synthetic",
                       "view": {"visible": "A verified event"}, "blocks": []}
        self.verdict = {"draft_hash": "b" * 64,
                        "checks": dict.fromkeys(review.CRITERIA, True),
                        "reason": "Independent comparison confirms the exact observed event."}

    def test_exact_hash_and_all_checks(self):
        self.assertTrue(review.validate_decision(self.packet, self.verdict)["accepted"])
        self.verdict["checks"]["player_agency"] = False
        self.assertFalse(review.validate_decision(self.packet, self.verdict)["accepted"])
        self.verdict["draft_hash"] = "c" * 64
        with self.assertRaises(ValueError):
            review.validate_decision(self.packet, self.verdict)

    def test_strings_missing_and_extra_checks_rejected(self):
        self.verdict["checks"]["continuity"] = "true"
        with self.assertRaises(ValueError):
            review.validate_decision(self.packet, self.verdict)
        self.verdict["checks"].pop("continuity")
        with self.assertRaises(ValueError):
            review.validate_decision(self.packet, self.verdict)

    def test_fresh_local_messages_and_model_fingerprint(self):
        client = FakeClient(self.verdict)
        result = review.ollama_review(self.packet, "qwen", client=client)
        self.assertEqual("a" * 64, result["model_digest"])
        self.assertTrue(result["decision"]["accepted"])
        self.assertEqual(1, len(client.calls))
        call = client.calls[0]
        self.assertEqual(["system", "user"], [m["role"] for m in call["messages"]])
        self.assertEqual(self.packet, json.loads(call["messages"][1]["content"]))
        self.assertNotIn("tools", call)

    def test_changed_model_artifact_rejected(self):
        client = FakeClient(self.verdict)
        with patch.object(client, "list", side_effect=[
                {"models": [{"model": "qwen:latest", "digest": "a" * 64}]},
                {"models": [{"model": "qwen:latest", "digest": "c" * 64}]}]):
            with self.assertRaises(ValueError):
                review.ollama_review(self.packet, "qwen", client=client)

    def test_receipt_rejects_mismatched_input_even_if_resealed(self):
        from core.turns import digest
        p = {"scope": "synthetic", "version": review.VERSION,
             "input_hash": digest(self.packet), "model": "qwen:latest",
             "model_digest": "a" * 64,
             "decision": review.validate_decision(self.packet, self.verdict)}
        record = {"packet": p, "sha256": digest(p)}
        self.assertEqual(p, review._checked_receipt(self.packet, record))
        p["input_hash"] = "c" * 64
        record["sha256"] = digest(p)
        with self.assertRaises(ValueError):
            review._checked_receipt(self.packet, record)


if __name__ == "__main__":
    unittest.main()
