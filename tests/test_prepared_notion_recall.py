import unittest
from unittest.mock import Mock, patch
from core.turns import digest
from core.context import ContextError
from integrations.postgres_context import load_prepared_context

class PreparedRecallTests(unittest.TestCase):
    def setUp(self):
        self.conn=Mock()
        self.scene={"id":"prepared-1","revision":112,"source_manifest":{"status":"ready",
            "manifest_hash":"manifest","sources":[{"id":"s","hash":"h","rank":1}]}}
        self.events=[{"id":1,"report":"Тарек ждёт ответа."}]
        self.packet={"scope":"director_only","model_allowed":False,"canonical_write_allowed":False,
            "context":{"packet":{"visible_events":self.events}}}
        self.base={"packet":self.packet,"hash":digest(self.packet)}
        self.conn.execute.return_value.fetchone.side_effect=[("ed","Да"),("source-id",294)]

    def load(self,**kwargs):
        with patch("integrations.postgres_context.scalar",side_effect=[{"scene":self.scene},{"id":"s"}]), \
            patch("integrations.postgres_context.bind_scene_context",return_value=self.base), \
            patch("integrations.postgres_continuity.load_continuity"), \
            patch("integrations.postgres_context.load_threads"), \
            patch("local_web.canon_memory.recall_for_scene",return_value={"scope":"private_director",
                "model_export_allowed":False,"excerpts":[]}) as recall:
            result=load_prepared_context(self.conn,"world","session",self.scene,"Да",**kwargs)
            return result,recall

    def test_existing_preparation_automatically_reuses_configured_memory(self):
        reader=Mock()
        with patch.dict("os.environ",{"EDWARD_NOTION_MEMORY_DIR":"private","EDWARD_NOTION_TOKEN":"token"}), \
            patch("integrations.notion_canon_reader.NotionCanonReader.from_token",return_value=reader):
            result,recall=self.load()
        recall.assert_called_once_with("private",reader,source_id="source-id",source_scene=294,
            player_input="Да",events=self.events)
        self.assertIn("historical_recall",result["packet"])
        self.assertFalse(result["packet"]["model_allowed"])
        self.assertEqual(result["hash"],digest(result["packet"]))
        self.assertNotIn("historical_recall",self.base["packet"])

    def test_unconfigured_context_preserves_existing_behavior(self):
        with patch.dict("os.environ",{},clear=True):
            result,recall=self.load()
        self.assertEqual(result,self.base)
        recall.assert_not_called()
