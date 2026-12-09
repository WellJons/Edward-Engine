"""Transaction boundary tests; no database or LLM credentials needed in CI."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from core.context import ContextError
from integrations.native_dialogue_rehearsal import rehearsal, FIRST, SECOND, ABSENT

CHECKPOINT = {"world": {"mode": "sandbox", "revision": 12}, "runtime": {"status": "await_player"}}


class RollbackTests(unittest.TestCase):
    def run_fixture(self, root, conn, **kw):
        path = Path(root) / "sql"
        path.mkdir()
        (path / "fixture_external_dialogue.sql").write_text("-- synthetic", encoding="utf-8")
        return rehearsal(conn, root, "fixture", model="local", embedding_model="embed", **kw)

    def test_native_results_rollback_and_visible_projection(self):
        conn = Mock()
        conn.autocommit = False
        with tempfile.TemporaryDirectory() as root, \
             patch("integrations.native_dialogue_rehearsal.scalar", side_effect=[CHECKPOINT, "fixture", CHECKPOINT]), \
             patch("integrations.native_dialogue_rehearsal.resolve_native_turn", side_effect=[
                 {"status": "committed", "event": 1, "dialogue_status": "open", "next_actor": SECOND},
                 {"status": "committed", "event": 2, "dialogue_status": "closed"},
             ]) as resolve, \
             patch("integrations.native_dialogue_rehearsal.prepare_visible_narration", side_effect=[
                 {"packet": {"visible_event_ids": [1,2]}}, ContextError("not visible"),
             ]) as narrate:
            result = self.run_fixture(root, conn)
        self.assertTrue(result["checkpoint_unchanged"])
        self.assertEqual(result["resolved_turns"], 2)
        self.assertFalse(result["talemate_called"])
        self.assertEqual([call.args[4] for call in resolve.call_args_list], [FIRST, SECOND])
        self.assertEqual([call.args[2] for call in narrate.call_args_list], [FIRST, ABSENT])
        self.assertEqual(conn.rollback.call_count, 2)
        conn.commit.assert_not_called()

    def test_model_failure_rolls_back(self):
        conn = Mock()
        conn.autocommit = False
        with tempfile.TemporaryDirectory() as root, \
             patch("integrations.native_dialogue_rehearsal.scalar", side_effect=[CHECKPOINT, "fixture"]), \
             patch("integrations.native_dialogue_rehearsal.resolve_native_turn", side_effect=ContextError("model failed")):
            with self.assertRaises(ContextError):
                self.run_fixture(root, conn)
        conn.rollback.assert_called_once()
        conn.commit.assert_not_called()
