import unittest

from core.context import ContextError
from core.threads import thread_brief,validate_thread_use


class ThreadTests(unittest.TestCase):
    def setUp(self):
        self.row={'id':'t1','hash':'h1','title':'Old promise','status':'Активна',
            'priority':'Критический','trigger_context':'Return','dramatic_debt':'A promise',
            'emotional_meaning':'Trust','cost_of_ignoring':'Loss of continuity',
            'directly_related':True}
        self.manifest=[{'id':'t1','hash':'h1'}]
        self.brief=thread_brief('m',self.manifest,[self.row],['t1'])
        self.evidence=[{'id':'t1','hash':'h1'}]
        self.decisions=[{'id':'t1','disposition':'deferred','reason':'No actual return has occurred in this scene.','event_ids':[]}]
    def test_deferral_does_not_close_thread(self):
        self.assertFalse(validate_thread_use(self.brief,self.evidence,self.decisions,[{'id':1}])['may_change_canon'])
    def test_required_manifest(self):
        with self.assertRaises(ContextError):
            thread_brief('m',[],[self.row],['t1'])
    def test_stale_snapshot(self):
        with self.assertRaises(ContextError):
            thread_brief('m',[{'id':'t1','hash':'old'}],[self.row],['t1'])
    def test_missing_review(self):
        with self.assertRaises(ContextError):
            validate_thread_use(self.brief,self.evidence,[],[])
    def test_missing_source_evidence(self):
        with self.assertRaises(ContextError):
            validate_thread_use(self.brief,[],self.decisions,[])
    def test_no_invented_payoff(self):
        self.decisions[0].update(disposition='payoff_candidate',event_ids=[9])
        with self.assertRaises(ContextError):
            validate_thread_use(self.brief,self.evidence,self.decisions,[{'id':1}])
    def test_no_empty_payoff(self):
        self.decisions[0]['disposition']='payoff_candidate'
        with self.assertRaises(ContextError):
            validate_thread_use(self.brief,self.evidence,self.decisions,[])
    def test_payoff_is_only_candidate(self):
        self.decisions[0].update(disposition='payoff_candidate',event_ids=[1])
        self.assertTrue(validate_thread_use(self.brief,self.evidence,self.decisions,[{'id':1}])['requires_semantic_review'])
