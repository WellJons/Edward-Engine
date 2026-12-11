"""Private source capture regression without DB access or model calls."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock
from core.turns import digest
from scripts.canon_transfer import export,verify,write_rows,WORLD_TABLES,BATCH_TABLES


class CanonTransferTests(unittest.TestCase):
    def source(self):
        return {"scope":"director_private_migration_source","world":"live","canonical_graph":"canon",
            "worlds":["canon","live"],"batches":["current"],"current_batch":"current",
            "checkpoint":{"scene_id":"source","scene_number":294,"source_hash":"known",
                "endpoint":"A confirmed stopped boundary.","revision":112,"minute":0,"status":"await_player"},
            "available_tables":len(WORLD_TABLES+BATCH_TABLES)+1,
            "selected_tables":sorted(WORLD_TABLES+BATCH_TABLES),"unmapped_tables":["unmapped_table"],
            "migration_ready":False,"canonical_write":False}
    def fake_rows(self,conn,table,worlds,batches):
        self.assertEqual(worlds,["canon","live"])
        self.assertEqual(batches,["current"])
        if table=="worlds":return [{"id":"live","revision":112,"minute":0}]
        if table=="canon_checkpoint":return [{"world":"canon","batch":"current","source_id":"source",
            "scene_no":294,"endpoint":"A confirmed stopped boundary."}]
        if table=="canon_source_snapshots":return [{"batch":"current","source_id":"source",
            "content_hash":"known","properties":{"Конечная секунда":"A confirmed stopped boundary."},"body":"Full original text."}]
        if table=="live_story_runtime":return [{"world":"live","status":"await_player","active_request":None,
            "source_id":"source","source_scene":294,"source_hash":"known","endpoint":"A confirmed stopped boundary."}]
        if table=="story_sessions":return [{"world":"live","pending_scene":None}]
        if table=="actors":return [{"world":"live","id":"ed"}]
        return []
    def test_exact_snapshot_and_tamper_detection(self):
        conn=Mock();conn.execute.return_value.fetchone.return_value=("on","repeatable read")
        with tempfile.TemporaryDirectory() as folder,patch("scripts.canon_transfer.inspect",return_value=self.source()):
            path=Path(folder)/"new-export"
            result=export(conn,"live",path,row_reader=self.fake_rows)
            self.assertFalse(result["packet"]["native_activation_allowed"])
            check=verify(path)
            self.assertEqual(check["tables"],54)
            self.assertEqual(check["scene"],294)
            self.assertFalse(check["migration_ready"])
            self.assertEqual(check["unmapped_tables"],1)
            with self.assertRaises(FileExistsError):export(conn,"live",path,row_reader=self.fake_rows)
            (path/"actors.jsonl").write_text('{"world":"another","id":"ed"}\n',encoding="utf-8")
            with self.assertRaises(ValueError):verify(path)
    def test_writable_or_inconsistent_transaction_refused(self):
        conn=Mock()
        for mode in (("off","repeatable read"),("on","read committed")):
            conn.execute.return_value.fetchone.return_value=mode
            with patch("scripts.canon_transfer.inspect") as inspect:
                with self.assertRaises(ValueError):export(conn,"live","unused")
                inspect.assert_not_called()
    def test_postgres_numeric_precision_is_not_round_tripped(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"raw.jsonl"
            raw='{"world": "live", "precise": 0.123456789012345678901234567890123456789}'
            self.assertEqual(write_rows(p,[raw])["rows"],1)
            self.assertEqual(p.read_bytes(),(raw+"\n").encode())
    def test_resealed_runtime_boundary_still_checked(self):
        conn=Mock();conn.execute.return_value.fetchone.return_value=("on","repeatable read")
        with tempfile.TemporaryDirectory() as folder,patch("scripts.canon_transfer.inspect",return_value=self.source()):
            path=Path(folder)/"new-export"
            result=export(conn,"live",path,row_reader=self.fake_rows)
            p=path/"worlds.jsonl";p.unlink()
            result["packet"]["files"]["worlds"]=write_rows(p,[{"id":"live","revision":113,"minute":0}])
            result["hash"]=digest(result["packet"])
            m=path/"manifest.jsonl";m.unlink();write_rows(m,[result])
            with self.assertRaises(ValueError):verify(path)
