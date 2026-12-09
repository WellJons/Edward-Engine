import tempfile
import unittest
from pathlib import Path

from core.archive import (make_envelope, ArchiveOutbox, ArchiveError,
                          ArchivePending, DELTA_FIELDS, RELATION_FIELDS)


def envelope():
    return make_envelope({'world':'synthetic','receipt':'receipt-1',
        'previous_source':'previous-page','previous_scene':3,'scene_number':4,
        'title':'A warning','world_date':'Day 3','location':'Bridge',
        'prose':'The keeper warned the traveller.','endpoint':'He waits for a decision.',
        'event_ids':[1],
        'relations':{k:['previous-page'] if k=='predecessors' else [] for k in RELATION_FIELDS},
        'deltas':{k:[] for k in DELTA_FIELDS}})


class Remote:
    staging_only=True
    def __init__(self):
        self.pages={}
        self.creates=0
        self.fail=False
        self.lost=False
    def find(self,key):
        return [i for i,e in self.pages.items() if e['key']==key]
    def create(self,e):
        self.creates+=1
        if self.fail:
            raise TimeoutError('No confirmed creation')
        self.pages['p']=e
        if self.lost:
            raise TimeoutError('Response lost after creation')
        return 'p'
    def read(self,i):
        return self.pages[i]


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'outbox.db'
        self.box=ArchiveOutbox(self.path)
        self.remote=Remote()
        self.e=envelope()
    def test_roundtrip(self):
        result=self.box.deliver(self.e,self.remote)
        self.assertEqual('staged_verified',result['status'])
        self.assertFalse(result['canonical_ack_allowed'])
        ArchiveOutbox(self.path).deliver(self.e,self.remote)
        self.assertEqual(1,self.remote.creates)
    def test_response_lost(self):
        self.remote.lost=True
        with self.assertRaises(TimeoutError):
            self.box.deliver(self.e,self.remote)
        self.assertEqual('creating',self.box.state(self.e['key'])['state'])
        self.assertEqual('staged_verified',ArchiveOutbox(self.path).deliver(self.e,self.remote)['status'])
        self.assertEqual(1,self.remote.creates)
    def test_no_blind_retry(self):
        self.remote.fail=True
        with self.assertRaises(TimeoutError):
            self.box.deliver(self.e,self.remote)
        with self.assertRaises(ArchivePending):
            ArchiveOutbox(self.path).deliver(self.e,self.remote)
        self.assertEqual(1,self.remote.creates)
    def test_remote_mutation(self):
        self.box.deliver(self.e,self.remote)
        self.remote.pages['p']=self.e|{'hash':'altered'}
        with self.assertRaises(ArchiveError):
            self.box.deliver(self.e,self.remote)
    def test_conflict(self):
        self.box.enqueue(self.e)
        changed=make_envelope(self.e['payload']|{'prose':'Different prose'})
        with self.assertRaises(ArchiveError):
            self.box.enqueue(changed)
    def test_missing_delta(self):
        data=self.e['payload']
        del data['deltas']['injuries']
        with self.assertRaises(ArchiveError):
            make_envelope(data)
    def test_predecessor(self):
        self.e['payload']['relations']['predecessors']=[]
        with self.assertRaises(ArchiveError):
            make_envelope(self.e['payload'])
    def test_no_canonical_transport(self):
        self.remote.staging_only=False
        with self.assertRaises(ArchiveError):
            self.box.deliver(self.e,self.remote)
        self.assertEqual(0,self.remote.creates)
