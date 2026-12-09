import unittest
from core.context import ContextError
from core.continuity import continuity_brief
from core.threads import thread_brief
from core.turns import digest
from integrations.postgres_context import bind_scene_context


class PreparedContextTests(unittest.TestCase):
    def setUp(self):
        self.events=[{'id':7,'minute':1,'kind':'live_dialogue',
            'payload':{'actor':'npc','report':'Only the observed report.'},'performances':[]}]
        self.source={'id':'source','hash':'snapshot','rank':1,'title':'Rules',
            'body':'The traveller may only know what has been directly observed.'}
        self.scene={'id':'scene','revision':12,'events':self.events,
            'source_manifest':{'status':'ready','manifest_hash':'manifest',
            'sources':[{'id':'source','hash':'snapshot','rank':1}]}}
        self.continuity=continuity_brief('scene',12,'traveller',self.events,[],None,[])
        self.threads=thread_brief('manifest',self.scene['source_manifest']['sources'],[],[])
    def bind(self):
        return bind_scene_context(self.scene,[self.source],'Watch','traveller',
            self.continuity,self.threads)
    def test_exact_package(self):
        b=self.bind()
        p=b['packet']
        self.assertEqual(digest(p),b['hash'])
        self.assertEqual(p['context']['hash'],p['reading']['plan']['context_hash'])
        self.assertEqual(self.events,p['direction']['packet']['events'])
        self.assertFalse(p['model_allowed'])
        self.assertFalse(p['canonical_write_allowed'])
    def test_same_id_different_report(self):
        e=self.events[0]|{'payload':{'actor':'npc','report':'Private report, not observed.'}}
        self.continuity=continuity_brief('scene',12,'traveller',[e],[],None,[])
        with self.assertRaises(ContextError):
            self.bind()
    def test_wrong_revision(self):
        self.continuity=continuity_brief('scene',13,'traveller',self.events,[],None,[])
        with self.assertRaises(ContextError):
            self.bind()
    def test_wrong_viewer(self):
        self.continuity=continuity_brief('scene',12,'other',self.events,[],None,[])
        with self.assertRaises(ContextError):
            self.bind()
    def test_wrong_manifest(self):
        self.threads=thread_brief('different',self.scene['source_manifest']['sources'],[],[])
        with self.assertRaises(ContextError):
            self.bind()
    def test_changed_continuity(self):
        self.continuity['packet']['previous_pressure']='high'
        with self.assertRaises(ContextError):
            self.bind()
    def test_missing_source(self):
        self.source['hash']='stale'
        with self.assertRaises(ContextError):
            self.bind()
