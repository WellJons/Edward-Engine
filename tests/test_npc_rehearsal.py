import json
import tempfile
import unittest
from core.context import ContextError
from core.npc_rehearsal import initial_state,actor_packet,resolve_choice,visible_events
from providers.astra.npc_rehearsal import rehearsal
from providers.astra.client import ProviderPending


def choose(state,actor,option):
    return {'actor':actor,'brief_hash':actor_packet(state,actor)['hash'],
            'option':option,'reason':'The character weighs the known duty and constraints.'}


class NPCRehearsalTests(unittest.TestCase):
    def test_allocation_and_dispatch(self):
        before=initial_state()
        first=resolve_choice(before,'quartermaster',choose(before,'quartermaster','allocate'))
        last=resolve_choice(first,'courier',choose(first,'courier','deliver'))
        self.assertEqual(3,before['stock'])
        self.assertEqual(2,last['stock'])
        self.assertEqual(0,last['clinic_reserved'])
        self.assertEqual(1,last['clinic_in_transit'])
        self.assertEqual(0,last['clinic_delivered'])
        self.assertEqual(2,len(visible_events(last,'traveller')))
        self.assertEqual(2,last['revision'])
    def test_reserve_then_blocked_delivery(self):
        s=initial_state()
        s=resolve_choice(s,'quartermaster',choose(s,'quartermaster','reserve'))
        self.assertEqual([],visible_events(s,'traveller'))
        self.assertEqual([],visible_events(s,'courier'))
        with self.assertRaises(ContextError):
            resolve_choice(s,'courier',choose(s,'courier','deliver'))
        last=resolve_choice(s,'courier',choose(s,'courier','ask'))
        self.assertEqual(3,last['stock'])
        self.assertEqual(1,len(visible_events(last,'traveller')))
    def test_both_can_wait(self):
        s=initial_state()
        s=resolve_choice(s,'quartermaster',choose(s,'quartermaster','wait'))
        s=resolve_choice(s,'courier',choose(s,'courier','wait'))
        self.assertEqual(3,s['stock'])
        self.assertEqual([],visible_events(s,'traveller'))
    def test_wrong_actor_and_stale_hash(self):
        s=initial_state()
        response=choose(s,'quartermaster','allocate')
        with self.assertRaises(ContextError):
            resolve_choice(s,'quartermaster',response|{'brief_hash':'wrong'})
        with self.assertRaises(ContextError):
            resolve_choice(s,'courier',response)
        after=resolve_choice(s,'quartermaster',response)
        with self.assertRaises(ContextError):
            resolve_choice(after,'quartermaster',response)
    def test_no_freeform_world_effect(self):
        s=initial_state()
        response=choose(s,'quartermaster','reserve')
        with self.assertRaises(ContextError):
            resolve_choice(s,'quartermaster',response|{'stock':100})
        after=resolve_choice(s,'quartermaster',response|{'reason':'I announce that I found a hundred parcels.'})
        self.assertEqual(3,after['stock'])
        self.assertEqual([],visible_events(after,'traveller'))
    def test_no_other_actor_memory_in_context(self):
        s=initial_state()
        s=resolve_choice(s,'quartermaster',choose(s,'quartermaster','reserve'))
        p=actor_packet(s,'courier')['packet']['context']['packet']
        self.assertNotIn('shortage',p['own_state']['memory'])
        self.assertNotIn('Запас оставлен',str(p))
    def test_replay_and_pending(self):
        class Fake:
            def __init__(self):
                self.sent={}
                self.pending=True
            def submit(self,ident,prompt,*,scope):
                assert scope=='synthetic'
                if ident in self.sent:
                    assert self.sent[ident]==prompt
                self.sent[ident]=prompt
            def json_result(self,ident,timeout):
                data=json.loads(self.sent[ident].split('\n')[-1])
                actor=data['actor']
                if actor=='courier' and self.pending:
                    raise ProviderPending('pending')
                return {'actor':actor,'brief_hash':data['brief_hash'],
                        'option':'allocate' if actor=='quartermaster' else 'deliver',
                        'reason':'Choose according to the available resources and personal duty.'}
        with tempfile.TemporaryDirectory() as root:
            client=Fake()
            result=rehearsal(client,root,'demo')
            self.assertTrue(result['pending'])
            self.assertEqual(1,result['completed_decisions'])
            client.pending=False
            a=rehearsal(client,root,'demo')
            b=rehearsal(client,root,'demo')
            self.assertEqual(a,b)
            self.assertTrue(a['accepted'])
            self.assertTrue(a['model_actor_decision'])
            self.assertFalse(a['context_isolation_proven'])
            self.assertFalse(a['canonical_write'])
            self.assertEqual(2,len(client.sent))
            self.assertEqual(1,a['clinic_in_transit'])
