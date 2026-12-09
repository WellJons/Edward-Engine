import tempfile
import unittest
from unittest.mock import patch
from core.integration_check import synthetic_check,integration_check
from integrations.checkpoint import verify_notion_page,public_checkpoint
from core.context import ContextError
from core.turns import digest
from providers.astra.narrative import CRITERIA

PAGE='11111111-1111-4111-8111-111111111111'
CP={'scene_id':PAGE,'scene_number':9,'endpoint':'The scene is not a test prompt.',
    'source_hash':'imported','revision':10,'minute':0,'status':'await_player'}


class Notion:
    def call(self,method,path):
        assert method=='GET'
        return {'id':PAGE,'properties':{'Порядок':{'number':9},
                'Статус':{'select':{'name':'Текущая'}},
                'Конечная секунда':{'rich_text':[{'type':'text','text':{'content':CP['endpoint']}}]}}}


class Conn:
    def execute(self,query):
        assert query=='SET TRANSACTION READ ONLY'
    def rollback(self):
        pass


class FakeAstra:
    def __init__(self):
        self.sent={}
        self.draft={'text':'Смотритель предупредил путника: — Мост повреждён.',
                    'event_ids':[1],'endpoint':'Смотритель ждёт решения путника.'}
    def submit(self,ident,prompt,*,scope):
        assert scope=='synthetic'
        assert CP['endpoint'] not in prompt
        self.sent[ident]=prompt
    def json_result(self,ident,timeout):
        if ident.startswith('scene-'):
            return self.draft
        return {'draft_hash':digest(self.draft),
                'checks':{k:{'pass':True,'evidence':'fixture evidence'} for k in CRITERIA}}


class IntegrationTests(unittest.TestCase):
    def test_metadata_only(self):
        result=verify_notion_page(Notion(),CP)
        self.assertEqual('metadata_verified',result['status'])
        self.assertFalse(result['body_verified'])
        self.assertFalse(result['write_tested'])
        self.assertNotIn('endpoint',public_checkpoint(CP))
    def test_metadata_mismatch(self):
        with self.assertRaises(ContextError):
            verify_notion_page(Notion(),CP|{'scene_number':10})
    def test_offline_and_replay(self):
        with tempfile.TemporaryDirectory() as root:
            a=synthetic_check(root,'demo')
            b=synthetic_check(root,'demo')
            self.assertEqual(a,b)
            self.assertEqual('published',a['phase'])
            self.assertEqual('queued',a['archive_state'])
            self.assertEqual(1,a['synthetic_revision'])
    def test_no_canon_sent_to_provider(self):
        with tempfile.TemporaryDirectory() as root:
            model=FakeAstra()
            with patch('core.integration_check.database_check',return_value=(CP,{'checked':True})), patch('core.integration_check.load_checkpoint',return_value=CP):
                report=integration_check(root,Conn(),'world','demo',use_astra=True,client=model,notion_http=Notion())
            self.assertTrue(report['accepted'])
            self.assertFalse(report['live_enabled'])
            self.assertEqual(2,len(model.sent))
            self.assertTrue(report['real_checkpoint_unchanged'])
    def test_changed_checkpoint_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            with patch('core.integration_check.database_check',return_value=(CP,{'checked':True})), patch('core.integration_check.load_checkpoint',return_value=CP|{'revision':11}):
                with self.assertRaises(RuntimeError):
                    integration_check(root,Conn(),'world','demo')
