import tempfile
import unittest
from pathlib import Path

from core.turns import TurnStore,digest
from core.runtime import TurnRuntime
from core.synthetic import SyntheticWorld,SyntheticArchive
from providers.astra.narrative import AstraSceneProvider,AstraSceneReviewer,CRITERIA
from providers.astra.client import ProviderPending


class Transport:
    def __init__(self):
        self.sent={}
        self.bad={'text':'Смотритель сообщил, что мост повреждён после прошлогоднего наводнения.',
                  'event_ids':[1],'endpoint':'Смотритель ждёт решения путника.'}
        self.good={'text':'— Осторожнее, — предупредил смотритель. — Мост повреждён.',
                   'event_ids':[1],'endpoint':'Смотритель ждёт решения путника.'}
        self.pending_repair=False
        self.always_bad=False
    def submit(self,ident,prompt,*,scope):
        assert scope=='synthetic'
        if ident in self.sent:
            assert self.sent[ident]==prompt
        self.sent[ident]=prompt
    def json_result(self,ident,timeout):
        if ident.startswith('scene-'):
            return self.bad
        if ident.startswith('repair-'):
            if self.pending_repair:
                raise ProviderPending('test pending')
            return self.bad if self.always_bad else self.good
        bad_hash=digest(self.bad)
        bad=bad_hash in self.sent[ident]
        checks={k:{'pass':True,'evidence':'fixture evidence'} for k in CRITERIA}
        if bad:
            checks['causality']={'pass':False,'evidence':'Unknown date and cause of damage.'}
        return {'draft_hash':bad_hash if bad else digest(self.good),'checks':checks}


class RevisionTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.model=Transport()
        self.init_runtime()
        self.runtime.begin('synthetic-demo',0,'I approach the bridge','test')
    def init_runtime(self):
        self.store=TurnStore(self.root/'turns.db')
        self.world=SyntheticWorld(self.root/'world.db')
        self.runtime=TurnRuntime(self.store,self.world,AstraSceneProvider(self.model),
            AstraSceneReviewer(self.model),SyntheticArchive(self.root/'archive.db'))
    def test_revision_and_publication(self):
        self.assertEqual('published',self.runtime.run('test')['phase'])
        self.assertEqual(self.model.good['text'],self.runtime.visible('test'))
        self.assertEqual(4,len(self.model.sent))
        self.assertEqual(1,self.world.revision())
        self.runtime.run('test')
        self.assertEqual(4,len(self.model.sent))
        self.assertEqual(1,self.world.revision())
    def test_restart_pending_repair(self):
        self.model.pending_repair=True
        self.assertTrue(self.runtime.run('test')['pending'])
        self.assertIsNone(self.runtime.visible('test'))
        self.assertEqual(0,self.world.revision())
        self.init_runtime()
        self.model.pending_repair=False
        self.assertEqual('published',self.runtime.run('test')['phase'])
        self.assertEqual(4,len(self.model.sent))
    def test_limit_no_commit(self):
        self.model.always_bad=True
        self.assertEqual('rejected',self.runtime.run('test')['phase'])
        self.assertEqual(3,len(self.model.sent))
        self.assertEqual(0,self.world.revision())
        self.assertIsNone(self.runtime.visible('test'))
        turn=self.store.get('test')
        self.assertEqual(1,sum(h['phase']=='revision_requested' for h in turn['history']))
        self.assertIn('review',turn['history'][-1]['payload'])
    def test_revision_requires_actual_rejected_draft(self):
        self.runtime.advance('test')
        self.runtime.advance('test')
        self.runtime.advance('test')
        from core.turns import TurnConflict
        with self.assertRaises(TurnConflict):
            self.store.transition('test','draft_received','revision_requested',
                {'reason':'test','draft_hash':'wrong','review':{'accepted':False}})
