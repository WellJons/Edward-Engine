import json
import tempfile
import unittest
from pathlib import Path
from core.context import ContextError
from core.turns import digest
from providers.astra.reading import fixture_bundle
from providers.astra.scene_pipeline import scene_pipeline,build_fixture_contract,fixture_performance
from providers.astra.narrative import CRITERIA,public_fixture
from core.synthetic import SyntheticWorld
from providers.astra.client import ProviderPending


class Model:
    def __init__(self):
        self.sent={}
        self.pending=False
        self.draft={'text':'Смотритель обратился к путнику: — Осторожнее. Мост повреждён.',
                    'event_ids':[1],'endpoint':'Смотритель ждёт решения путника.'}
    def submit(self,ident,prompt,*,scope):
        assert scope=='synthetic'
        if ident in self.sent:
            assert self.sent[ident]==prompt
        self.sent[ident]=prompt
    def json_result(self,ident,timeout):
        if ident.startswith('read-'):
            p=json.loads(self.sent[ident].split('\\n')[-1])
            return {'batch_hash':p['batch_hash'],'notes':[
                {'chunk_hash':c['chunk_hash'],'relevance':'required','excerpt':c['text'][:60],
                 'application':'Use this source when checking the scene.'} for c in p['chunks']]}
        if ident.startswith('scene-'):
            if self.pending:
                raise ProviderPending('pending')
            assert 'verified_source_evidence' in self.sent[ident]
            assert 'dramatic_direction' in self.sent[ident]
            assert 'obligations' in self.sent[ident]
            assert 'own_state' not in self.sent[ident]
            return self.draft
        return {'draft_hash':digest(self.draft),
                'checks':{k:{'pass':True,'evidence':'fixture evidence'} for k in CRITERIA}}


class ScenePipelineTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.model=Model()
    def test_complete_rehearsal(self):
        a=scene_pipeline(self.model,self.root,'demo')
        self.assertTrue(a['accepted'])
        self.assertTrue(a['performance_verified'])
        self.assertEqual(3,a['source_count'])
        self.assertEqual(1,a['thread_decisions'])
        self.assertEqual(1,a['synthetic_revision'])
        self.assertFalse(a['model_actor_decision'])
        self.assertFalse(a['canonical_write'])
        count=len(self.model.sent)
        self.assertEqual(a,scene_pipeline(self.model,self.root,'demo'))
        self.assertEqual(count,len(self.model.sent))
    def test_resume_after_reading(self):
        self.model.pending=True
        a=scene_pipeline(self.model,self.root,'demo')
        self.assertTrue(a['pending'])
        self.assertEqual(0,a['synthetic_revision'])
        self.model.pending=False
        b=scene_pipeline(self.model,self.root,'demo')
        self.assertTrue(b['accepted'])
    def test_source_mismatch_fails(self):
        b=fixture_bundle()['packet']
        source={'source_manifest_hash':b['manifest_hash'],'source_evidence':[
            {'id':s['id'],'hash':s['hash'],'excerpt':s['body'][:60],
             'application':'Use this as confirmed evidence.'} for s in b['sources']]}
        ctx=SyntheticWorld(self.root/'world.db').prepare({'world':'synthetic-demo','revision':0,
            'id':'demo','player_input':'I approach the bridge'})
        ctx['scene_contract']=build_fixture_contract(ctx,source)
        self.assertIn('verified_source_evidence',public_fixture(ctx))
        with self.assertRaises(ContextError):
            fixture_performance(ctx,self.model.draft|{'event_ids':[8]})
        ctx['scene_contract']['packet']['thread_decisions'][0]['event_ids']=[99]
        with self.assertRaises(ContextError):
            public_fixture(ctx)
    def test_fabricated_quote_fails(self):
        b=fixture_bundle()['packet']
        source={'source_manifest_hash':b['manifest_hash'],'source_evidence':[
            {'id':s['id'],'hash':s['hash'],'excerpt':'A completely invented quotation from the wrong source.',
             'application':'Use this as confirmed evidence.'} for s in b['sources']]}
        ctx=SyntheticWorld(self.root/'world.db').prepare({'world':'synthetic-demo','revision':0,
            'id':'demo','player_input':'I approach the bridge'})
        with self.assertRaises(ContextError):
            build_fixture_contract(ctx,source)
