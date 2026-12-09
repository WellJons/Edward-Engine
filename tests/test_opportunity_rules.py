import copy
import unittest
from core.context import ContextError
from core.canon_opportunities import opportunity_brief
from core.opportunity_rules import discover,rebind_after_own_registration
from integrations.postgres_rule_plan import resource_map


def brief(actor,rev=12,source_hash='snapshot'):
    return opportunity_brief(actor,rev,{'source_id':'card-'+actor,'source_hash':source_hash,
        'concern':'Preparing to check an unresolved local problem.',
        'memory':{'duty':'Promised to investigate without promising a result.'},'speech_mode':'spoken'},
        [],['duty','safety'])


def rule(actor,ident):
    return {'id':ident,'actor':actor,'kind':'prepare','title':'Prepare a list of questions',
        'anchors':[{'type':'memory','key':'duty','excerpt':'Promised to investigate without promising a result.',
                    'source_id':'card-'+actor,'source_hash':'snapshot'}],
        'benefits':{'duty':60},'burden':{},'risk':0,
        'boundary':'Do not infer that the problem was resolved.',
        'review_rationale':'Preparation follows the established promise without adding a world fact.',
        'work':{'duration':2,'output':'Questions prepared','resource':{'id':'slot','units':1,'wait_cost':1,'max_wait':60},
                'followup':{'id':'review','title':'Review the questions','benefits':{'duty':40},'burden':{},
                            'duration':2,'output':'Questions reviewed'}}}


class RuleTests(unittest.TestCase):
    def setUp(self):
        self.briefs={'a':brief('a'),'b':brief('b')}
        self.rules=[rule('a','first'),rule('b','second')]
        self.resources={'slot':{'id':'slot','zone':'test','capacity':1}}
    def test_conflict_detected_not_executed(self):
        p=discover(self.briefs,self.rules,self.resources)['plan']
        self.assertEqual(2,len(p['matches']))
        self.assertEqual([{'resource':'slot','actors':['a','b'],'demand':2,'capacity':1}],p['potential_contention'])
        self.assertFalse(p['executed'])
    def test_capacity_sufficient(self):
        self.resources['slot']['capacity']=2
        self.assertEqual([],discover(self.briefs,self.rules,self.resources)['plan']['potential_contention'])
    def test_alternatives_not_parallel_demands(self):
        r=rule('a','alternate')
        r['title']='Consider a different list of questions'
        p=discover(self.briefs,[self.rules[0],r],self.resources)['plan']
        self.assertEqual(2,len(p['matches']))
        self.assertEqual([],p['potential_contention'])
    def test_changed_source(self):
        self.briefs['a']=brief('a',source_hash='new')
        p=discover(self.briefs,self.rules,self.resources)['plan']
        self.assertEqual(1,len(p['matches']))
        self.assertEqual('source_pin_changed',p['deferred'][0]['reason'])
    def test_actor_absent(self):
        del self.briefs['a']
        p=discover(self.briefs,self.rules,self.resources)['plan']
        self.assertEqual('actor_not_grounded_or_present',p['deferred'][0]['reason'])
    def test_followup_unknown_motive(self):
        self.rules[0]['work']['followup']['benefits']={'unknown':100}
        p=discover(self.briefs,self.rules,self.resources)['plan']
        self.assertEqual('followup_motives_uncalibrated',p['deferred'][0]['reason'])
    def test_resource_unknown(self):
        p=discover(self.briefs,self.rules,{})['plan']
        self.assertEqual(0,len(p['matches']))
        self.assertTrue(all(x['reason']=='resource_unavailable' for x in p['deferred']))
    def test_duplicate_task(self):
        with self.assertRaises(ContextError):
            discover(self.briefs,[self.rules[0],self.rules[0]|{'id':'different'}],self.resources)
    def test_mixed_revision(self):
        self.briefs['a']=brief('a',13)
        with self.assertRaises(ContextError):
            discover(self.briefs,self.rules,self.resources)
    def test_revision_rebind(self):
        c=discover(self.briefs,self.rules,self.resources)['plan']['matches'][0]['candidate']
        new=rebind_after_own_registration(self.briefs['a'],brief('a',13),c)
        self.assertEqual(13,new['candidate']['revision'])
        self.assertEqual(c['candidate']['evidence'],new['candidate']['evidence'])
        with self.assertRaises(ContextError):
            rebind_after_own_registration(self.briefs['a'],brief('a',13,'changed'),c)
    def test_rollback_config_only(self):
        cfg={'mode':'rollback_only','rules':self.rules,'resources':list(self.resources.values())}
        self.assertEqual(self.resources,resource_map(cfg))
        with self.assertRaises(ContextError):
            resource_map(cfg|{'mode':'live'})
        with self.assertRaises(ContextError):
            resource_map(cfg|{'resources':[{'id':'slot','zone':'test','capacity':0}]})
