import copy
import json
import unittest
from core.context import ContextError
from core.director_intake import compile_direction_proposals,matrix
from core.turns import digest
from providers.astra.director_rehearsal import fixture,rehearsal,CHECKS
from providers.astra.client import ProviderPending


def proposal(brief):
    p=brief['packet']
    rules=[]
    for a in p['participants']:
        b=a['brief']['packet']
        g=b['grounding']
        actor=a['actor']
        rules.append({'id':actor+'-prepare','actor':actor,'kind':'prepare',
            'title':'Подготовить предложение о порядке использования зала',
            'anchors':[{'type':'concern','key':'current','excerpt':g['concern'],
                        'source_id':g['source_id'],'source_hash':g['source_hash']}],
            'benefits':{'duty':60},'burden':{},'risk':0,
            'boundary':'Не считать решение принятым или песню исполненной.',
            'review_rationale':'Подготовка касается известного обстоятельства без утверждения нового факта.',
            'work':{'duration':2,'output':'Предложение подготовлено','resource':None,'followup':None}})
    ids=[r['id'] for r in rules]
    return {'matrix_hash':brief['hash'],'rules':rules,
        'actors':[{'actor':a['actor'],'disposition':'propose','reason':'Продолжает собственное ранее обозначенное обязательство.',
                   'rule_ids':[a['actor']+'-prepare']} for a in p['participants']],
        'threads':[{'id':t['id'],'hash':t['hash'],'disposition':'consider',
                    'reason':'Сохраняет долг открытым, не утверждает его исполнение.',
                    'rule_ids':['singer-prepare']} for t in p['active_threads']],
        'tensions':[{'rules':ids,'reason':'Порядок доступа может столкнуться с желанием выступить.'}]}


class DirectorIntakeTests(unittest.TestCase):
    def setUp(self):
        self.b,self.resources=fixture()
        self.r=proposal(self.b)
    def test_valid(self):
        result=compile_direction_proposals(self.b,self.r,self.resources)['packet']
        self.assertEqual(2,len(result['compiled']['plan']['matches']))
        self.assertEqual(1,len(result['potential_tensions']))
        self.assertFalse(result['execution_allowed'])
    def test_thread_omitted(self):
        self.r['threads']=[]
        with self.assertRaises(ContextError):
            compile_direction_proposals(self.b,self.r,self.resources)
    def test_actor_omitted(self):
        self.r['actors'].pop()
        with self.assertRaises(ContextError):
            compile_direction_proposals(self.b,self.r,self.resources)
    def test_other_actor_evidence(self):
        self.r['rules'][0]['anchors']=copy.deepcopy(self.r['rules'][1]['anchors'])
        with self.assertRaises(ContextError):
            compile_direction_proposals(self.b,self.r,self.resources)
    def test_player_rule(self):
        self.r['rules'][0]['actor']='traveller'
        with self.assertRaises(ContextError):
            compile_direction_proposals(self.b,self.r,self.resources)
    def test_payoff_not_permitted(self):
        self.r['threads'][0]['disposition']='resolved'
        with self.assertRaises(ContextError):
            compile_direction_proposals(self.b,self.r,self.resources)
    def test_deferral_and_no_forced_tension(self):
        self.r['rules']=[]
        self.r['tensions']=[]
        for a in self.r['actors']:
            a.update(disposition='defer',rule_ids=[])
        self.r['threads'][0].update(disposition='defer',rule_ids=[])
        result=compile_direction_proposals(self.b,self.r,self.resources)['packet']
        self.assertIsNone(result['compiled'])
        self.assertEqual([],result['potential_tensions'])
    def test_stale_brief(self):
        self.b['packet']['checkpoint']['revision']=1
        with self.assertRaises(ContextError):
            compile_direction_proposals(self.b,self.r,self.resources)
    def test_model_review_rejection_and_resume(self):
        response=self.r
        class Fake:
            def __init__(self):
                self.sent={}
                self.pending=True
                self.approve=False
            def submit(self,ident,prompt,*,scope):
                assert scope=='synthetic'
                if ident in self.sent:
                    assert self.sent[ident]==prompt
                self.sent[ident]=prompt
            def json_result(self,ident,timeout):
                if not ident.startswith('director-review-'):
                    return response
                if self.pending:
                    raise ProviderPending('pending')
                data=json.loads(self.sent[ident].split('\n')[-1])
                return {'compiled_hash':data['compiled_hash'],'checks':{
                    k:{'pass':self.approve or k!='motives','evidence':'Specific fixture evidence'} for k in CHECKS}}
        client=Fake()
        self.assertTrue(rehearsal(client,'demo')['pending'])
        client.pending=False
        result=rehearsal(client,'demo')
        self.assertFalse(result['accepted'])
        self.assertFalse(result['checks']['motives']['pass'])
        self.assertFalse(result['execution_allowed'])
        self.assertEqual(2,len(client.sent))
        client.approve=True
        accepted=rehearsal(client,'new-demo')
        self.assertTrue(accepted['accepted'])
        self.assertFalse(accepted['independent_review'])
        self.assertFalse(accepted['canonical_write'])
