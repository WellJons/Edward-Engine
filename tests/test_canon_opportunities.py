import unittest
from core.context import ContextError
from core.canon_opportunities import opportunity_brief,compile_candidate
from core.turns import digest


class CanonOpportunityTests(unittest.TestCase):
    def setUp(self):
        self.g={'source_id':'card','source_hash':'snapshot','concern':'Preparing to ask about a possible route.',
            'memory':{'promise':'Promised to check the route, not to complete it.'},'speech_mode':'spoken'}
        self.claims=[{'id':'route','statement':'The route remains unknown; search is underway.',
            'channel':'personal observation','access':'direct','source_id':'scene','source_hash':'old-snapshot'},
            {'id':'light','statement':'Observed an unfamiliar light without explanation.',
             'channel':'visual','access':'limited_perception','source_id':'scene','source_hash':'old-snapshot'}]
        self.brief=opportunity_brief('npc',12,self.g,self.claims,['duty','safety'])
        self.spec={'actor':'npc','brief_hash':self.brief['hash'],'kind':'prepare',
            'title':'Check available route information',
            'anchors':[{'type':'memory','key':'promise','excerpt':self.g['memory']['promise']},
                       {'type':'claim','key':'route','excerpt':self.claims[0]['statement']}],
            'benefits':{'duty':60},'burden':{},'risk':0,
            'boundary':'Do not infer that the route was found or travelled.'}
    def test_valid(self):
        r=compile_candidate(self.brief,self.spec)
        self.assertTrue(r['requires_semantic_review'])
        self.assertFalse(r['executed'])
        self.assertEqual('old-snapshot',r['candidate']['evidence'][1]['source_hash'])
    def test_other_actor_claim(self):
        with self.assertRaises(ContextError):
            compile_candidate(self.brief,self.spec|{'anchors':[{'type':'claim','key':'other-secret','excerpt':'Private knowledge of another NPC.'}]})
    def test_limited_perception(self):
        anchors=[{'type':'claim','key':'light','excerpt':'The light proves the ancient god has arrived.'}]
        with self.assertRaises(ContextError):
            compile_candidate(self.brief,self.spec|{'anchors':anchors})
        anchors[0]['excerpt']=self.claims[1]['statement']
        r=compile_candidate(self.brief,self.spec|{'anchors':anchors})
        self.assertEqual('limited_perception',r['candidate']['evidence'][0]['access'])
    def test_stale(self):
        newer=opportunity_brief('npc',13,self.g,self.claims,['duty','safety'])
        with self.assertRaises(ContextError):
            compile_candidate(newer,self.spec)
    def test_cancelled_or_unknown(self):
        for access in ('unknown','cancelled'):
            with self.assertRaises(ContextError):
                opportunity_brief('npc',12,self.g,[self.claims[0]|{'access':access}],['duty'])
    def test_changed_card(self):
        self.brief['packet']['grounding']['concern']='Changed concern'
        with self.assertRaises(ContextError):
            compile_candidate(self.brief,self.spec)
    def test_cannot_execute(self):
        for kind in ('travel','attack','complete'):
            with self.assertRaises(ContextError):
                compile_candidate(self.brief,self.spec|{'kind':kind})
    def test_uncalibrated(self):
        with self.assertRaises(ContextError):
            compile_candidate(self.brief,self.spec|{'benefits':{'power':100}})
    def test_no_motive_effect(self):
        with self.assertRaises(ContextError):
            compile_candidate(self.brief,self.spec|{'benefits':{'duty':0}})
