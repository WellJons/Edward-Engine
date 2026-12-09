import json
import tempfile
import unittest
from pathlib import Path

from providers.astra.client import AstraClient, ProviderError, ProviderPending


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.client=AstraClient(self.root)

    def submit(self):
        return self.client.submit('request-one','Synthetic scene',scope='synthetic')

    def complete(self,text='{"ok":true}',ident='request-one'):
        path=self.root/'outbox'/'request-one.json'
        path.write_text(json.dumps({'id':ident,'status':'success','text':text}),encoding='utf-8')

    def test_submit_once(self):
        self.assertEqual('queued',self.submit())
        self.assertEqual('queued',self.submit())
        self.assertEqual(1,len(list((self.root/'inbox').glob('*.json'))))
        with self.assertRaises(ProviderError):
            self.client.submit('request-one','Changed',scope='synthetic')

    def test_resume_without_resubmit(self):
        self.submit()
        with self.assertRaises(ProviderPending):
            self.client.result('request-one',timeout=0)
        self.complete()
        self.assertEqual({'ok':True},AstraClient(self.root).json_result('request-one',timeout=0))
        self.assertEqual('complete',self.submit())

    def test_bad_json(self):
        self.submit()
        self.complete('File created')
        with self.assertRaises(ProviderError):
            self.client.json_result('request-one',timeout=0)

    def test_bad_identity(self):
        self.submit()
        self.complete(ident='another')
        with self.assertRaises(ProviderError):
            self.client.result('request-one',timeout=0)

    def test_private_context_refused(self):
        with self.assertRaises(ProviderError):
            self.client.submit('request-one','private NPC packet',scope='private_actor')
        self.assertEqual('new',self.client.status('request-one'))

    def test_uncertain_never_replayed(self):
        self.submit()
        (self.root/'inbox'/'request-one.json').unlink()
        with self.assertRaises(ProviderPending):
            self.submit()
        self.assertEqual('uncertain',self.client.status('request-one'))
