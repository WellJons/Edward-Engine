"""Verify the director boundary independently of the optional model stack."""
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from core.agents import decision_context
from core.context import ContextError
from integrations.external_process import invoke_concordia, validate_round


def context():
    actor = "integration-test-worker"
    return decision_context(actor, {"actor": actor, "revision": 7,
        "allowed_intents": ["observe"], "memory": {"m1": "Private memory"},
        "known_claims": [], "speech_mode": "speech"}, [], [])


def response():
    return {"scope": "synthetic", "revision": 7, "world_changed": False,
            "action_executed": False, "decisions": [{"actor": "integration-test-worker",
                "revision": 7, "proposal": {"action": "observe", "intent": "Look around",
                "reason": "A memory", "memory_keys": ["m1"], "claim_ids": []}}]}


class WorkerTests(unittest.TestCase):
    def test_validate_round(self):
        self.assertEqual(validate_round([context()], response()), response())
        for field, value in [("revision", 6), ("world_changed", True), ("action_executed", True)]:
            invalid = response()
            invalid[field] = value
            with self.assertRaises(ContextError):
                validate_round([context()], invalid)
        invalid = response()
        invalid["decisions"][0]["proposal"]["memory_keys"] = ["unlearned"]
        with self.assertRaises(ContextError):
            validate_round([context()], invalid)

    def test_worker_credentials_and_timeout(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            python = root / ".venv-concordia" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            python.parent.mkdir(parents=True)
            python.touch()
            worker = root / "scripts" / "concordia_round.py"
            worker.parent.mkdir()
            worker.touch()
            with patch.dict(os.environ, {"NOTION_TOKEN": "secret", "DATABASE_URL": "secret"}), \
                 patch("integrations.external_process.subprocess.run") as run:
                run.return_value = subprocess.CompletedProcess([], 0, stdout=json.dumps(response()), stderr="")
                actual = invoke_concordia(root, [context()], model="local", embedding_model="embed", timeout=10)
                self.assertEqual(actual, response())
                self.assertNotIn("NOTION_TOKEN", run.call_args.kwargs["env"])
                self.assertNotIn("DATABASE_URL", run.call_args.kwargs["env"])
                self.assertEqual(run.call_args.kwargs["timeout"], 10)
                run.side_effect = subprocess.TimeoutExpired([], 10)
                with self.assertRaises(ContextError):
                    invoke_concordia(root, [context()], model="local", embedding_model="embed", timeout=10)
                self.assertEqual(run.call_count, 2)
