"""Read-only native archive audit and backup behavior."""
import tempfile
from pathlib import Path
import unittest
import uuid
from local_web.store import Store,Conflict
from local_web.archive_audit import audit,verified_backup,readonly

class ArchiveAuditTests(unittest.TestCase):
    def test_empty_and_pending_archive_are_not_mistaken_for_migration_ready(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/"chat.sqlite3"
            store=Store(source)
            with self.assertRaises(ValueError):audit(source)
            store.enable_native();store.enable_quality()
            result=audit(source)
            self.assertEqual(result["revision"],0)
            self.assertFalse(result["canonical"])
            self.assertTrue(result["ready_for_stopped_migration"])
            request=str(uuid.uuid4());store.send("chronicles",request,"Chosen action")
            pending=audit(source)
            self.assertTrue(pending["pending_action"])
            self.assertFalse(pending["ready_for_stopped_migration"])
            backup=root/"backup.sqlite3"
            verified=verified_backup(source,backup)
            self.assertEqual(verified["pending_action"],True)
            self.assertEqual(audit(backup),pending)
            with self.assertRaises(FileExistsError):verified_backup(source,backup)
            self.assertEqual(audit(source),pending)
            with self.assertRaises(Conflict):list(store.iter_native_history(expected_head="stale"))
            self.assertEqual(list(store.iter_native_history(expected_head=None)),[])
    def test_readonly_and_invalid_backup_never_initialize_or_replace_source(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            missing=root/"missing.sqlite3"
            with self.assertRaises(ValueError):audit(missing)
            self.assertFalse(missing.exists())
            source=root/"chat.sqlite3";Store(source)
            from contextlib import closing
            import sqlite3
            with closing(readonly(source)) as conn:
                with self.assertRaises(sqlite3.OperationalError):conn.execute("DELETE FROM turns")
            backup=root/"backup.sqlite3"
            with self.assertRaises(ValueError):verified_backup(source,backup)
            self.assertFalse(backup.exists())
            self.assertTrue(source.exists())
