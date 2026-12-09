import tempfile
import unittest
from pathlib import Path

from core.turns import TurnStore, TurnConflict, digest


class TurnTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'turns.sqlite3'
        self.store = TurnStore(self.path)
        self.id = self.store.create('demo', 112, 'Speak', request_id='turn-one')['id']

    def move(self, old, new, **payload):
        return self.store.transition(self.id, old, new, payload)

    def draft(self):
        self.move('created', 'prepared', context_hash=digest({'time': 0}))
        self.move('prepared', 'submitted', provider_request='request-1')
        self.move('submitted', 'draft_received', draft='NPC speaks')

    def test_illegal_publish(self):
        with self.assertRaises(TurnConflict):
            self.move('created', 'published')

    def test_one_active_turn(self):
        with self.assertRaises(TurnConflict):
            self.store.create('demo', 112, 'Different action')

    def test_idempotent_request(self):
        self.assertEqual(self.id, self.store.create('demo',112,'Speak',request_id=self.id)['id'])
        with self.assertRaises(TurnConflict):
            self.store.create('demo',112,'Different',request_id=self.id)

    def test_recovery_and_replay(self):
        self.draft()
        self.store = TurnStore(self.path)
        self.assertEqual('draft_received', self.store.get(self.id)['phase'])
        self.move('submitted','draft_received',draft='NPC speaks')
        self.assertEqual(4, len(self.store.get(self.id)['history']))

    def test_mismatched_review(self):
        self.draft()
        with self.assertRaises(TurnConflict):
            self.move('draft_received','validated',draft_hash=digest('other'),validation=True)

    def test_full_state_machine(self):
        self.draft()
        self.move('draft_received','validated',draft_hash=digest('NPC speaks'),validation=True)
        with self.assertRaises(TurnConflict):
            self.move('validated','committed',receipt='')
        self.move('validated','committed',receipt='fake-test-receipt')
        self.move('committed','synced',source_id='fake-test-source',source_hash='test-hash')
        self.move('synced','published')
        self.assertEqual('published', self.store.get(self.id)['phase'])

    def test_rejection_is_terminal(self):
        self.draft()
        self.move('draft_received','rejected',reason='NPC knows impossible information')
        with self.assertRaises(TurnConflict):
            self.move('rejected','published')
        self.store.create('demo',112,'Try again')


if __name__ == '__main__':
    unittest.main()
