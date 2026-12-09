import unittest

from core.context import ContextError
from core.retrieval import split_sources, verify_coverage, source_batches, retrieve
from core.turns import canonical_json


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.sources = [
            {'id':'s1','rank':1,'hash':'h1','body':('Правила мира\n'*1000)},
            {'id':'s2','rank':10,'hash':'h2','body':('Старое обещание\n'*500)}
        ]
        self.chunks = split_sources(self.sources, max_chars=512)

    def test_lossless(self):
        self.assertTrue(verify_coverage(self.sources,self.chunks))
        self.assertTrue(all(len(c['text'])<=512 for c in self.chunks))

    def test_missing_chunk(self):
        with self.assertRaises(ContextError):
            verify_coverage(self.sources,self.chunks[1:])

    def test_changed_chunk(self):
        broken=list(self.chunks)
        broken[0]=broken[0]|{'text':'Changed'}
        with self.assertRaises(ContextError):
            verify_coverage(self.sources,broken)

    def test_batch_budget(self):
        groups=source_batches(self.chunks,max_chars=1800)
        self.assertTrue(all(len(canonical_json(g))<=1800 for g in groups))
        self.assertEqual(self.chunks,[c for g in groups for c in g])

    def test_relevance(self):
        found=retrieve(self.chunks,'старое обещание')
        self.assertTrue(found)
        self.assertTrue(all(c['id']=='s2' for c in found))


if __name__ == '__main__':
    unittest.main()
