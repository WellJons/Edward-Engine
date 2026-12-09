import json
import tempfile
import unittest
from core.context import ContextError
from core.reading import reading_plan,reduce_reading
from providers.astra.reading import fixture_bundle,reading_rehearsal
from providers.astra.isolation import probe_context
from providers.astra.client import ProviderPending


def response(batch):
    return {'batch_hash':batch['hash'],'notes':[
        {'chunk_hash':c['chunk_hash'],'relevance':'required','excerpt':c['text'][:60],
         'application':'Use only this exact source as evidence.'} for c in batch['chunks']]}


class ReadingTests(unittest.TestCase):
    def setUp(self):
        self.bundle=fixture_bundle()
        self.plan=reading_plan(self.bundle,256,640)
        self.responses=[response(b) for b in self.plan['plan']['batches']]
    def test_complete_reduction(self):
        r=reduce_reading(self.bundle,self.plan,self.responses)
        self.assertEqual(3,r['source_count'])
        self.assertGreater(r['batch_count'],1)
        self.assertTrue(r['requires_semantic_review'])
    def test_missing_batch(self):
        with self.assertRaises(ContextError):
            reduce_reading(self.bundle,self.plan,self.responses[:-1])
    def test_wrong_hash(self):
        self.responses[0]['batch_hash']='wrong'
        with self.assertRaises(ContextError):
            reduce_reading(self.bundle,self.plan,self.responses)
    def test_no_evidence_for_source(self):
        self.responses[0]['notes'][0].update(relevance='not_selected',excerpt='')
        with self.assertRaises(ContextError):
            reduce_reading(self.bundle,self.plan,self.responses)
    def test_fake_quote(self):
        self.responses[0]['notes'][0]['excerpt']='This sentence never appeared in the source.'
        with self.assertRaises(ContextError):
            reduce_reading(self.bundle,self.plan,self.responses)
    def test_real_transport_contract(self):
        class Fake:
            def __init__(self):
                self.sent={}
                self.pending=True
            def submit(self,ident,prompt,*,scope):
                assert scope=='synthetic'
                if ident in self.sent:
                    assert self.sent[ident]==prompt
                self.sent[ident]=prompt
            def json_result(self,ident,timeout):
                if self.pending and len(self.sent)>1:
                    raise ProviderPending('pending')
                p=json.loads(self.sent[ident].split('\\n')[-1])
                return response({'hash':p['batch_hash'],'chunks':p['chunks']})
        client=Fake()
        self.assertTrue(reading_rehearsal(client,'demo')['pending'])
        client.pending=False
        result=reading_rehearsal(client,'demo')
        self.assertTrue(result['accepted'])
        self.assertEqual(result['batch_count'],len(client.sent))
        self.assertFalse(result['canonical_sent'])


class IsolationTests(unittest.TestCase):
    def test_recall_does_not_authorize_private_scope(self):
        class Fake:
            def __init__(self,recall):
                self.recall=recall
                self.marker=None
                self.sent={}
            def submit(self,ident,prompt,*,scope):
                assert scope=='synthetic'
                if ident in self.sent:
                    assert self.sent[ident]==prompt
                self.sent[ident]=prompt
                if ident.endswith('-seed'):
                    import re
                    self.marker=re.search(r'EDTEST-[0-9a-f]{32}',prompt).group()
                else:
                    assert self.marker not in prompt
            def json_result(self,ident,timeout):
                return {'ack':True} if ident.endswith('-seed') else {'marker':self.marker if self.recall else None}
        with tempfile.TemporaryDirectory() as root:
            a=probe_context(Fake(True),root,'a')
            b=probe_context(Fake(False),root,'b')
            self.assertTrue(a['cross_request_recall'])
            self.assertFalse(b['cross_request_recall'])
            self.assertFalse(a['private_scope_enabled'])
            self.assertFalse(b['isolation_proven'])
