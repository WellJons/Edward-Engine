import unittest
import tempfile
from pathlib import Path
from core.turns import TurnStore
from core.runtime import TurnRuntime
from core.synthetic import SyntheticArchive

from core.synthetic import SyntheticWorld
from core.turns import digest
from providers.astra.narrative import AstraSceneProvider, AstraSceneReviewer, CRITERIA
from providers.astra.client import ProviderError, ProviderPending


class FakeClient:
    def __init__(self):
        self.sent={}
        self.result=None
    def submit(self,ident,prompt,*,scope):
        if ident in self.sent:
            assert self.sent[ident]==(prompt,scope)
        self.sent[ident]=(prompt,scope)
    def json_result(self,ident,timeout):
        if self.result is None:
            raise ProviderPending('test')
        return self.result


class NarrativeTests(unittest.TestCase):
    def setUp(self):
        self.client=FakeClient()
        self.context={'player_input':'I approach the bridge',
                      'events':[{'id':1,'actor':'keeper','report':'The keeper warns that the bridge is damaged.'}],
                      'intent':{'private':'DO NOT TRANSMIT'}}
        self.draft={'text':'Смотритель посмотрел на путника. — Мост повреждён.',
                    'event_ids':[1],'endpoint':'Смотритель ждёт ответа путника.'}
        self.review={'draft_hash':digest(self.draft),
                     'checks':{k:{'pass':True,'evidence':'fixture evidence'} for k in CRITERIA}}
    def test_only_public_evidence(self):
        AstraSceneProvider(self.client).submit('test',self.context)
        prompt,scope=self.client.sent['test']
        self.assertNotIn('DO NOT TRANSMIT',prompt)
        self.assertEqual('synthetic',scope)
    def test_nonfixture_blocked(self):
        with self.assertRaises(ProviderError):
            AstraSceneProvider(self.client).submit('test',self.context|{'player_input':'Other story'})
        self.assertFalse(self.client.sent)
    def test_review_pass(self):
        self.client.result=self.review
        self.assertTrue(AstraSceneReviewer(self.client).review(self.context,self.draft)['accepted'])
    def test_review_fail(self):
        self.review['checks']['agency']['pass']=False
        self.client.result=self.review
        self.assertFalse(AstraSceneReviewer(self.client).review(self.context,self.draft)['accepted'])
    def test_stale_review(self):
        self.review['draft_hash']='wrong'
        self.client.result=self.review
        self.assertFalse(AstraSceneReviewer(self.client).review(self.context,self.draft)['accepted'])
    def test_structure_precedes_cloud(self):
        self.assertFalse(AstraSceneReviewer(self.client).review(self.context,self.draft|{'event_ids':[2]})['accepted'])
        self.assertFalse(self.client.sent)
    def test_pending_review_same_request(self):
        reviewer=AstraSceneReviewer(self.client)
        with self.assertRaises(ProviderPending):
            reviewer.review(self.context,self.draft)
        self.client.result=self.review
        self.assertTrue(reviewer.review(self.context,self.draft)['accepted'])
        self.assertEqual(1,len(self.client.sent))


    def test_complete_runtime_with_model_transport_double(self):
        class ModelTransport(FakeClient):
            def json_result(inner, ident, timeout):
                if ident.startswith('scene-'):
                    return self.draft
                return self.review
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            world=SyntheticWorld(root/'world.sqlite3')
            store=TurnStore(root/'turns.sqlite3')
            archive=SyntheticArchive(root/'archive.sqlite3')
            transport=ModelTransport()
            runtime=TurnRuntime(store,world,AstraSceneProvider(transport),AstraSceneReviewer(transport),archive)
            runtime.begin('synthetic-demo',0,'I approach the bridge','astra-test')
            self.assertEqual('published',runtime.run('astra-test')['phase'])
            self.assertEqual(2,len(transport.sent))
            self.assertEqual(1,world.revision())
            self.assertEqual(self.draft['text'],runtime.visible('astra-test'))
            runtime.run('astra-test')
            self.assertEqual(1,world.revision())
            self.assertEqual(2,len(transport.sent))
