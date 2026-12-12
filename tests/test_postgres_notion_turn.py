import unittest
from unittest.mock import Mock, patch
from core.archive import ArchiveError
from integrations.postgres_notion_turn import commit_with_projection
from test_notion_canon_reconcile import changes
from test_notion_canon_publish import envelope

class CommitProjectionTests(unittest.TestCase):
    def setUp(self):
        self.e=envelope()
        self.p=self.e["payload"]
        self.meta={k:self.p[k] for k in ("title","world_date","location","relations","deltas")}
        self.conn=Mock()
        self.conn.execute.return_value.fetchone.return_value=(
            self.p["previous_source"],self.p["previous_scene"],self.p["event_ids"])
    def commit(self):
        p=self.p
        return commit_with_projection(self.conn,p["world"],p["receipt"],p["prose"],
            p["endpoint"],{"canon":True},self.meta,changes())
    def test_existing_sql_commit_receives_exact_projection(self):
        from types import ModuleType, SimpleNamespace
        import sys
        jsonb=ModuleType("psycopg.types.json")
        jsonb.Jsonb=lambda obj:SimpleNamespace(obj=obj)
        with patch.dict(sys.modules,{"psycopg.types.json":jsonb}), \
            patch("integrations.postgres_notion_turn.scalar",return_value={"live_status":"notion_pending"}) as scalar, \
            patch("integrations.postgres_notion_turn.committed_publication_plan",return_value=(self.e,changes())):
            self.assertEqual(self.commit()["live_status"],"notion_pending")
            args=scalar.call_args.args[2]
            self.assertEqual(args[4].obj["notion_projection"]["envelope_hash"],self.e["hash"])
            self.assertEqual(args[4].obj["notion_projection"]["updates"],changes())
            self.assertIn("p.event_ids",self.conn.execute.call_args.args[0])
            self.conn.commit.assert_not_called()
    def test_missing_prepared_scene_never_commits(self):
        self.conn.execute.return_value.fetchone.return_value=None
        with patch("integrations.postgres_notion_turn.scalar") as scalar:
            with self.assertRaises(ArchiveError):self.commit()
            scalar.assert_not_called()
