import copy
import unittest
from core.context import ContextError
from core.director_handoff import proposal_receipt,approved_config
from providers.astra.director_rehearsal import fixture
from tests.test_director_intake import proposal


class DirectorHandoffTests(unittest.TestCase):
    def setUp(self):
        self.b,self.resources=fixture()
        self.r=proposal(self.b)
        self.resources=[{'id':k,**v} for k,v in self.resources.items()]
        self.receipt=proposal_receipt(self.b,self.r,self.resources)
        self.bundle={'mode':'director_rollback_only','proposal':self.r,'resources':self.resources,
                     'approval':{'receipt_hash':self.receipt['hash'],'accepted':True,
                       'selected':[{'id':'singer-prepare','rationale':'Trusted review: only preparation is supported; performance is not authorized.'}]}}
    def test_select_one(self):
        h=approved_config(self.b,self.bundle)
        self.assertEqual(1,h['selected_count'])
        self.assertEqual(1,h['unselected_count'])
        self.assertEqual(['singer-prepare'],[r['id'] for r in h['config']['rules']])
        self.assertEqual(self.bundle['approval']['selected'][0]['rationale'],h['config']['rules'][0]['review_rationale'])
        self.assertEqual([],h['config']['resources'])
        self.assertEqual('rollback_only',h['config']['mode'])
    def test_rejected_review(self):
        self.bundle['approval']['accepted']=False
        with self.assertRaises(ContextError):
            approved_config(self.b,self.bundle)
    def test_changed_proposal(self):
        self.r['rules'][0]['work']['duration']=9
        with self.assertRaises(ContextError):
            approved_config(self.b,self.bundle)
    def test_changed_unused_resource(self):
        self.resources[0]['capacity']=2
        with self.assertRaises(ContextError):
            approved_config(self.b,self.bundle)
    def test_changed_zone(self):
        self.resources[0]['zone']='different'
        with self.assertRaises(ContextError):
            approved_config(self.b,self.bundle)
    def test_changed_checkpoint(self):
        self.b['packet']['checkpoint']['endpoint']='A different last second'
        with self.assertRaises(ContextError):
            approved_config(self.b,self.bundle)
    def test_wrong_rule(self):
        self.bundle['approval']['selected'][0]['id']='invented'
        with self.assertRaises(ContextError):
            approved_config(self.b,self.bundle)
    def test_duplicate_approval(self):
        self.bundle['approval']['selected']*=2
        with self.assertRaises(ContextError):
            approved_config(self.b,self.bundle)
    def test_missing_approval(self):
        del self.bundle['approval']
        with self.assertRaises(ContextError):
            approved_config(self.b,self.bundle)
    def test_live_rejected(self):
        self.bundle['mode']='live'
        with self.assertRaises(ContextError):
            approved_config(self.b,self.bundle)
