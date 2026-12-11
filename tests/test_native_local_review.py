"""Independent reviewer transport and exact draft gates (no real model in CI)."""
import json
import tempfile
from pathlib import Path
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


    def test_durable_review_does_not_publish_without_opt_in(self):
        from core.turns import digest
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pair = {"sha256": "d" * 64}
            draft = {"blocks": []}
            captured = {"scope": "synthetic", "pair_sha256": pair["sha256"],
                        "draft": draft, "draft_hash": digest(draft), "turn_hash": "e" * 64}
            self.verdict["draft_hash"] = captured["draft_hash"]
            client = FakeClient(self.verdict)
            with patch.object(review.runner, "_astra_pair", return_value=pair), \
                 patch.object(review.runner, "_astra_draft", return_value=captured), \
                 patch.object(review, "public_view", return_value={"turn_hash": "e" * 64}), \
                 patch.object(review, "request_id", return_value="review-test"), \
                 patch.object(review.runner, "_astra_file", return_value=root / "draft.json"), \
                 patch.object(review.runner, "astra_approve", return_value={"status": "approved_readout"}) as approve:
                first = review.review_saved(root, "first", "qwen", client=client)
                self.assertEqual("local_review_passed", first["status"])
                self.assertEqual(first, review.review_saved(root, "first", "qwen", client=client))
                self.assertEqual(1, len(client.calls))
                approve.assert_not_called()
                published = review.review_saved(root, "first", "qwen", publish=True, client=client)
                self.assertEqual("synthetic_readout_approved", published["status"])
                self.assertEqual(1, len(client.calls))
                approve.assert_called_once()
                self.assertFalse((root / "HEAD.json").exists())
                with self.assertRaises(ValueError):
                    review.review_saved(root, "first", "different", client=client)

    def test_negative_review_cannot_publish(self):
        from core.turns import digest
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pair = {"sha256": "d" * 64}
            draft = {"blocks": []}
            captured = {"scope": "synthetic", "pair_sha256": pair["sha256"],
                        "draft": draft, "draft_hash": digest(draft), "turn_hash": "e" * 64}
            self.verdict["draft_hash"] = captured["draft_hash"]
            self.verdict["checks"]["knowledge_boundary"] = False
            client = FakeClient(self.verdict)
            with patch.object(review.runner, "_astra_pair", return_value=pair), \
                 patch.object(review.runner, "_astra_draft", return_value=captured), \
                 patch.object(review, "public_view", return_value={"turn_hash": "e" * 64}), \
                 patch.object(review, "request_id", return_value="review-test"), \
                 patch.object(review.runner, "_astra_file", return_value=root / "draft.json"), \
                 patch.object(review.runner, "astra_approve") as approve:
                report = review.review_saved(root, "first", "qwen", publish=True, client=client)
                self.assertEqual("local_review_rejected", report["status"])
                self.assertFalse(report["publication_allowed"])
                approve.assert_not_called()
                self.assertFalse((root / "HEAD.json").exists())


if __name__ == "__main__":
    unittest.main()
