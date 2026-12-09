import unittest

from core.agents import decision_context, validate_proposal, observation_rehearsal
from core.context import ContextError


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.own = {'actor':'guard','revision':10,'allowed_intents':['observe','gesture','communicate'],
                    'speech_mode':'spoken','memory':{'old_debt':'A promise'},
                    'known_claims':[{'id':'known','statement':'The gate is closed'}]}
        self.context = decision_context('guard',self.own,[],['merchant'])
        self.response = observation_rehearsal(self.context)

    def test_evidenced_intent(self):
        result=validate_proposal(self.response,self.context)
        self.assertEqual('guard',result['actor'])
        self.assertEqual(10,result['revision'])

    def test_unknown_memory(self):
        self.response['proposal']['memory_keys']=['other']
        with self.assertRaises(ContextError):
            validate_proposal(self.response,self.context)

    def test_unknown_claim(self):
        self.response['proposal']['claim_ids']=['secret']
        with self.assertRaises(ContextError):
            validate_proposal(self.response,self.context)

    def test_stale_context(self):
        self.response['context_hash']='old'
        with self.assertRaises(ContextError):
            validate_proposal(self.response,self.context)

    def test_context_mutation(self):
        self.context['packet']['own_state']['revision']=11
        with self.assertRaises(ContextError):
            validate_proposal(self.response,self.context)

    def test_communication(self):
        self.response['proposal'].update(action='communicate',target='merchant',channel='spoken')
        self.assertEqual('communicate',validate_proposal(self.response,self.context)['proposal']['action'])
        self.response['proposal']['target']='absent-person'
        with self.assertRaises(ContextError):
            validate_proposal(self.response,self.context)

    def test_nonverbal(self):
        self.own['speech_mode']='nonverbal'
        ctx=decision_context('guard',self.own,[],['merchant'])
        reply=observation_rehearsal(ctx)
        reply['proposal'].update(action='communicate',target='merchant',channel='nonverbal')
        with self.assertRaises(ContextError):
            validate_proposal(reply,ctx)

    def test_no_outcome_field(self):
        self.response['proposal']['outcome']='I win'
        with self.assertRaises(ContextError):
            validate_proposal(self.response,self.context)

    def test_director_memory_not_in_actor_context(self):
        own=self.own|{'presence_memory':{'scope':'director_only','memories':['private direction']}}
        context=decision_context('guard',own,[],['merchant'])
        self.assertNotIn('presence_memory',context['packet']['own_state'])
