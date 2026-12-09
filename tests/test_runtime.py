import tempfile
import unittest
from pathlib import Path

from core.turns import TurnStore
from core.runtime import TurnRuntime, RuntimeErrorState
from core.synthetic import SyntheticWorld, FixtureProvider, FixtureReviewer, SyntheticArchive
from providers.astra.client import ProviderPending


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.make_runtime()
        self.id='test-turn'
        self.runtime.begin('synthetic-demo',0,'I approach the bridge',self.id)

    def make_runtime(self):
        self.store=TurnStore(self.root/'turns.sqlite3')
        self.world=SyntheticWorld(self.root/'world.sqlite3')
        self.provider=FixtureProvider()
        self.archive=SyntheticArchive(self.root/'archive.sqlite3')
        self.runtime=TurnRuntime(self.store,self.world,self.provider,FixtureReviewer(),self.archive)

    def test_complete_cycle(self):
        self.assertEqual('published',self.runtime.run(self.id)['phase'])
        self.assertEqual(1,self.world.revision())
        self.assertIn('Мост',self.runtime.visible(self.id))
        self.runtime.run(self.id)
        self.assertEqual(1,self.world.revision())

    def test_no_premature_publication(self):
        for _ in range(7):
            self.assertIsNone(self.runtime.visible(self.id))
            self.runtime.advance(self.id)
        self.assertIsNotNone(self.runtime.visible(self.id))

    def test_resume_before_generation(self):
        self.runtime.advance(self.id)
        self.runtime.advance(self.id)
        self.make_runtime()
        self.assertEqual('published',self.runtime.run(self.id)['phase'])

    def test_crash_after_world_commit(self):
        for _ in range(4):
            self.runtime.advance(self.id)
        original=self.store.transition
        def fail(*args,**kwargs):
            raise OSError('Simulated disk failure')
        self.store.transition=fail
        with self.assertRaises(OSError):
            self.runtime.advance(self.id)
        self.assertEqual(1,self.world.revision())
        self.make_runtime()
        self.assertEqual('published',self.runtime.run(self.id)['phase'])
        self.assertEqual(1,self.world.revision())

    def test_crash_after_archive_sync(self):
        for _ in range(5):
            self.runtime.advance(self.id)
        self.store.transition=lambda *a,**k: (_ for _ in ()).throw(OSError('Simulated interruption'))
        with self.assertRaises(OSError):
            self.runtime.advance(self.id)
        self.make_runtime()
        self.assertEqual('published',self.runtime.run(self.id)['phase'])
        self.assertEqual(1,self.world.revision())

    def test_rejected_draft(self):
        self.provider.receive=lambda ident: {'text':'The hero chooses to cross'}
        self.assertEqual('rejected',self.runtime.run(self.id)['phase'])
        self.assertEqual(0,self.world.revision())
        self.assertIsNone(self.runtime.visible(self.id))

    def test_pending(self):
        def pending(ident):
            raise ProviderPending('pending')
        self.provider.receive=pending
        self.assertTrue(self.runtime.run(self.id)['pending'])
        self.assertEqual(0,self.world.revision())
        self.make_runtime()
        self.assertEqual('published',self.runtime.run(self.id)['phase'])

    def test_pending_submission(self):
        def pending(*args):
            raise ProviderPending('uncertain submission')
        self.provider.submit=pending
        self.assertTrue(self.runtime.run(self.id)['pending'])
        self.assertEqual('submitted',self.store.get(self.id)['phase'])
        self.assertEqual(0,self.world.revision())
        self.make_runtime()
        self.assertEqual('published',self.runtime.run(self.id)['phase'])

    def test_live_disabled(self):
        self.store.create('other',0,'Speak',mode='live',request_id='live-test')
        with self.assertRaises(RuntimeErrorState):
            self.runtime.advance('live-test')
