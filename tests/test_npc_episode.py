import json
import tempfile
import unittest
from core.context import ContextError
from core.turns import digest
from core.npc_rehearsal import initial_state,actor_packet,resolve_choice,visible_events
from core.npc_episode import schedule,advance,verified_fixture
from providers.astra.npc_episode import episode
from providers.astra.narrative import CRITERIA
from providers.astra.client import ProviderPending


def choose(state,actor,choice):
    return resolve_choice(state,actor,{'actor':actor,'brief_hash':actor_packet(state,actor)['hash'],
        'option':choice,'reason':'A bounded test of the available decision.'})


class Model:
    def __init__(self,choices=('allocate','deliver')):
        self.choices=choices
        self.sent={}
        self.pending=False
        self.draft=None
    def submit(self,ident,prompt,*,scope):
        assert scope=='synthetic'
        if ident in self.sent:
            assert self.sent[ident]==prompt
        self.sent[ident]=prompt
    def json_result(self,ident,timeout):
        p=json.loads(self.sent[ident].split('\n')[-1])
        if ident.startswith('npc-review-'):
            return {'draft_hash':p['draft_hash'],
                    'checks':{k:{'pass':True,'evidence':'fixture evidence'} for k in CRITERIA}}
        if ident.startswith('npc-'):
            actor=p['actor']
            return {'actor':actor,'brief_hash':p['brief_hash'],
                'option':self.choices[0 if actor=='quartermaster' else 1],
                'reason':'The character weighs the known duty and constraints.'}
        if self.pending:
            raise ProviderPending('pending')
        assert 'personal_context' not in p
        assert 'clinic_delivered' not in p
        self.draft={'text':' '.join(e['report'] for e in p['visible_events']),
            'event_ids':[e['id'] for e in p['visible_events']],
            'endpoint':'Путник остаётся на складе.'}
        return self.draft


class EpisodeTests(unittest.TestCase):
    def dispatch(self):
        return choose(choose(initial_state(),'quartermaster','allocate'),'courier','deliver')
    def test_arrival_after_time(self):
        s=self.dispatch()
        c=schedule(s)
        a=advance(c,4)
        self.assertEqual(0,a['state']['clinic_delivered'])
        b=advance(a,1)
        self.assertEqual(1,b['state']['clinic_delivered'])
        self.assertEqual(0,b['state']['clinic_in_transit'])
        self.assertEqual(2,b['state']['events'][-1]['cause'])
        self.assertEqual(visible_events(s,'traveller'),visible_events(b['state'],'traveller'))
        self.assertEqual(1,len(visible_events(b['state'],'clinic')))
        self.assertEqual(b['state'],advance(b,10)['state'])
        self.assertEqual(1,s['clinic_in_transit'])
    def test_forged_receipt(self):
        s=self.dispatch()
        with self.assertRaises(ContextError):
            verified_fixture(s|{'clinic_delivered':1})
    def test_wrong_cause(self):
        c=schedule(self.dispatch())
        c['tasks'][0]['cause']=1
        with self.assertRaises(ContextError):
            advance(c,5)
    def test_full_episode_and_replay(self):
        with tempfile.TemporaryDirectory() as root:
            model=Model()
            a=episode(model,root,'demo')
            self.assertTrue(a['accepted'])
            self.assertEqual('published',a['phase'])
            self.assertEqual(1,a['clinic_delivered'])
            self.assertEqual(1,a['hidden_new_events'])
            self.assertEqual([],a['new_player_visible_events'])
            self.assertEqual(4,len(model.sent))
            self.assertEqual(a,episode(model,root,'demo'))
            self.assertEqual(4,len(model.sent))
    def test_quiet_branch_no_narration(self):
        with tempfile.TemporaryDirectory() as root:
            model=Model(('reserve','wait'))
            a=episode(model,root,'quiet')
            self.assertEqual('no_visible_events',a['phase'])
            self.assertIsNone(a['published_text'])
            self.assertEqual(0,a['clinic_delivered'])
            self.assertEqual(2,len(model.sent))
    def test_resume_before_narration(self):
        with tempfile.TemporaryDirectory() as root:
            model=Model()
            model.pending=True
            a=episode(model,root,'demo')
            self.assertTrue(a['pending'])
            self.assertNotIn('clinic_delivered',a)
            model.pending=False
            b=episode(model,root,'demo')
            self.assertTrue(b['accepted'])
            self.assertEqual(4,len(model.sent))
    def test_nonconsecutive_visible_event_ids(self):
        with tempfile.TemporaryDirectory() as root:
            model=Model(('reserve','ask'))
            a=episode(model,root,'ask')
            self.assertTrue(a['accepted'])
            self.assertEqual([2],[e['id'] for e in a['visible_events']])
            self.assertEqual(0,a['clinic_delivered'])
