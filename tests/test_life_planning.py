import copy
import unittest
from core.context import ContextError
from core.canon_opportunities import opportunity_brief
from core.life_planning import prepare_project,approved_project
from integrations.postgres_autonomy import coverage


class LifePlanningTests(unittest.TestCase):
    def setUp(self):
        self.g={'source_id':'card','source_hash':'snapshot',
            'concern':'Wants to learn a craft through real work.',
            'memory':{'study':'Previously returned to practice after recovering.'},
            'speech_mode':'spoken'}
        self.b=opportunity_brief('npc',12,self.g,[],['discovery','duty'])
        self.s={'opportunity':{'actor':'npc','brief_hash':self.b['hash'],'kind':'prepare',
            'title':'Study the known craft techniques',
            'anchors':[{'type':'memory','key':'study','excerpt':self.g['memory']['study']}],
            'benefits':{'discovery':65},'burden':{},'risk':0,
            'boundary':'Do not infer mastery or knowledge of a new technique.'},
            'kind':'study','priority':90,'effort':3,'cost_per_work':2}
    def approved(self,b=None,s=None):
        b=b or self.b
        s=s or self.s
        p=prepare_project(b,s)
        review={'project_hash':p['hash'],'accepted':True,
                'rationale':'The known personal goal justifies study, not a guaranteed skill improvement.'}
        return p,review,approved_project(b,p,review)
    def test_project_not_performed(self):
        p,r,a=self.approved()
        self.assertFalse(p['executed'])
        self.assertFalse(p['canonical_write_allowed'])
        self.assertEqual(3,a['effort'])
        self.assertEqual(2,a['cost_per_work'])
        self.assertEqual('snapshot',a['evidence'][0]['source_hash'])
    def test_stable_identity_across_revision(self):
        _,_,a=self.approved()
        b=opportunity_brief('npc',13,self.g,[],['discovery','duty'])
        s=copy.deepcopy(self.s)
        s['opportunity']['brief_hash']=b['hash']
        _,_,c=self.approved(b,s)
        self.assertEqual(a['id'],c['id'])
    def test_stale_review(self):
        p,r,_=self.approved()
        s=self.s|{'effort':9}
        with self.assertRaises(ContextError):
            approved_project(self.b,prepare_project(self.b,s),r)
    def test_declined_review(self):
        p,r,_=self.approved()
        with self.assertRaises(ContextError):
            approved_project(self.b,p,r|{'accepted':False})
    def test_stale_context(self):
        p,r,_=self.approved()
        b=opportunity_brief('npc',13,self.g,[],['discovery','duty'])
        with self.assertRaises(ContextError):
            approved_project(b,p,r)
    def test_invalid_effort_and_cost(self):
        for k,v in [('effort',0),('cost_per_work',-1),('priority',101),('effort',True)]:
            with self.assertRaises(ContextError):
                prepare_project(self.b,self.s|{k:v})
    def test_unsupported_care(self):
        with self.assertRaises(ContextError):
            prepare_project(self.b,self.s|{'kind':'care'})
    def test_wrong_actor_memory(self):
        self.s['opportunity']['anchors'][0]['excerpt']='Another character knows this private fact.'
        with self.assertRaises(ContextError):
            prepare_project(self.b,self.s)
    def test_coverage_distinguishes_dormant_from_unlocated(self):
        class Rows:
            def fetchall(self):
                return [(True,True,True,False,5),(True,True,False,False,5),
                        (False,True,False,True,35)]
        class Conn:
            def execute(self,q,args):
                return Rows()
        self.assertEqual({'living':45,'confirmed_presence':10,'grounded':45,'daily_runtime':5,
                          'present_without_runtime':5,'unknown_location':35,
                          'runtime_without_confirmed_presence':0},coverage(Conn(),'world'))
