import unittest

from core.context import ContextError
from core.turns import digest
from core.retrieval import split_sources
from core.evidence import compile_source_evidence, verify_batch_notes


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.body='The traveller alone decides whether to cross the bridge. The keeper has not crossed it.'
        self.src={'id':'method','hash':'h1','rank':1,'body':self.body}
        packet={'scope':'director_only','manifest_hash':'manifest','sources':[self.src]}
        self.bundle={'packet':packet,'hash':digest(packet)}
        self.notes=[{'id':'method','hash':'h1','excerpt':self.body[:54],
                     'application':'Do not decide the traveller action.'}]
    def test_exact_source(self):
        r=compile_source_evidence(self.bundle,self.notes)
        self.assertEqual('manifest',r['compiler']['source_manifest_hash'])
        self.assertTrue(r['requires_semantic_review'])
    def test_fabricated_quote(self):
        self.notes[0]['excerpt']='A statement not found in the original document.'
        with self.assertRaises(ContextError):
            compile_source_evidence(self.bundle,self.notes)
    def test_missing_source(self):
        with self.assertRaises(ContextError):
            compile_source_evidence(self.bundle,[])
    def test_stale_hash(self):
        self.notes[0]['hash']='old'
        with self.assertRaises(ContextError):
            compile_source_evidence(self.bundle,self.notes)
    def test_context_mutated(self):
        self.src['body']='Changed'
        with self.assertRaises(ContextError):
            compile_source_evidence(self.bundle,self.notes)
    def test_budget(self):
        with self.assertRaises(ContextError):
            compile_source_evidence(self.bundle,self.notes,limit=20)
    def test_chunk_coverage(self):
        chunks=split_sources([self.src])
        notes=[{'chunk_hash':chunks[0]['chunk_hash'],'relevance':'required',
                'excerpt':self.body[:54],'application':'Retain the agency boundary.'}]
        self.assertEqual(1,verify_batch_notes(chunks,notes)['coverage'])
        with self.assertRaises(ContextError):
            verify_batch_notes(chunks,[])
        notes[0]['excerpt']='The keeper is the owner of the traveller’s choices.'
        with self.assertRaises(ContextError):
            verify_batch_notes(chunks,notes)
