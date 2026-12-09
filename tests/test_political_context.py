import unittest
from core.context import ContextError
from core.political_context import political_context,summarize_politics,SCOPE


def state(ident='kingdom',model='hereditary_monarchy'):
    return {'id':ident,'name':ident,'model':model,'binding_hash':'h-'+ident,
        'rule':{'source_hash':'h-'+ident,'source_id':'card-'+ident,'evidence':'Local authority is documented.',
                'value':{'name':ident,'type':model}},
        'scope':SCOPE,'economy':{'food':10,'treasury':100,'production':20,
            'upkeep':40,'military':1,'legitimacy':80,'next_due':1440},
        'institutions':dict.fromkeys(('monarchies','constituents','councils','governance','depots','livelihoods','affiliations'),0),
        'ruler':None}


def thread(ident='thread',status='Спящая'):
    return {'id':ident,'hash':'h','title':'Political debt','status':status,'priority':'High',
        'trigger':'Confirmed local change','debt':'Address the institutional response',
        'meaning':'Independent world','escalation':'Possible dispute, not a fact',
        'cost':'Static politics','body':'No crisis is established.'}


class PoliticalContextTests(unittest.TestCase):
    def test_shortage_is_conditional_not_fact(self):
        b=political_context(12,[state()],[thread()],['thread'])
        p=b['packet']['polities'][0]
        self.assertEqual(10,p['conditional_pressure']['shortage_if_next_tick_unchanged'])
        self.assertFalse(p['political_outcome_inferred'])
        self.assertFalse(b['packet']['execution_allowed'])
    def test_different_authority_routes(self):
        s=[state(),state('league','city_league'),state('temple','temple_secular')]
        p=political_context(12,s,[thread()],['thread'])['packet']
        self.assertEqual(3,len({x['institution_route'] for x in p['polities']}))
    def test_generic_crown_blocked(self):
        s=state('league','city_league')
        s['institutions']['monarchies']=1
        with self.assertRaises(ContextError):
            political_context(12,[s],[thread()],['thread'])
    def test_changed_rule(self):
        s=state()
        s['binding_hash']='other'
        with self.assertRaises(ContextError):
            political_context(12,[s],[thread()],['thread'])
    def test_no_actual_census(self):
        s=state()
        s['scope']='actual_census'
        with self.assertRaises(ContextError):
            political_context(12,[s],[thread()],['thread'])
    def test_missing_thread(self):
        with self.assertRaises(ContextError):
            political_context(12,[state()],[thread()],['thread','other'])
    def test_empty_thread_body(self):
        with self.assertRaises(ContextError):
            political_context(12,[state()],[thread()|{'body':''}],['thread'])
    def test_sleeping_not_activated(self):
        b=political_context(12,[state()],[thread(),thread('active','Активна')],['thread','active'])
        r=summarize_politics(b)
        self.assertEqual(1,r['sleeping_political_threads'])
        self.assertEqual(1,r['active_political_threads'])
        self.assertFalse(r['political_outcomes_generated'])
    def test_changed_packet(self):
        b=political_context(12,[state()],[thread()],['thread'])
        b['packet']['threads'][0]['status']='Активна'
        with self.assertRaises(ContextError):
            summarize_politics(b)
