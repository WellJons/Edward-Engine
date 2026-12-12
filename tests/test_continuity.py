import copy
import unittest
from core.context import ContextError
from core.continuity import continuity_brief, validate_continuity


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        def witness(actor,event):
            return {'actor':actor,'known_events':[event],
                    'presence_memory':[{'actor':actor,'source_id':'old-scene','phenomenon':'danger',
                    'channel':'direct','lasting_change':'Remembers the old loss.',
                    'visible_cue':'Hesitates','boundary':'Only witnessed the danger.'}],
                    'emotional_state':{},'personal_scenes':[]}
        self.prose='The guard lowered his voice. The merchant dropped her cup. The old bell rang again.'
        self.brief=continuity_brief('scene',3,'hero',[{'id':1},{'id':2}],
            [witness('guard',1),witness('merchant',2)],'high',
            [{'id':'bell','payoff_event':2}])
        def beat(actor,event,quote):
            return {'actor':actor,'known_events':[event],'excerpt':quote,
                    'lasting_change':'Old loss still affects the current decision.',
                    'knowledge_boundary':'Only what this person witnessed.'}
        self.plan={'brief_hash':self.brief['hash'],'entry_pressure':'high','exit_pressure':'echo',
            'presence_beats':[beat('guard',1,'The guard lowered his voice.'),beat('merchant',2,'The merchant dropped her cup.')],
            'motif_beats':[{'id':'bell','excerpt':'The old bell rang again.',
                           'new_meaning':'The familiar bell now carries a warning.','payoff_event':2}],
            'hook':{'mode':'relationship','event_ids':[1,2],'stake':'Their trust is now in question.',
                    'open_question':'Will the merchant tell the truth?',
                    'next_pressure':'A response remains unresolved.'}}
    def test_valid(self):
        self.assertEqual(['bell'],validate_continuity(self.plan,self.brief,self.prose)['motifs'])
    def test_missing_witness(self):
        self.plan['presence_beats'].pop()
        with self.assertRaises(ContextError):
            validate_continuity(self.plan,self.brief,self.prose)
    def test_shared_reaction(self):
        self.plan['presence_beats'][1]['excerpt']=self.plan['presence_beats'][0]['excerpt']
        with self.assertRaises(ContextError):
            validate_continuity(self.plan,self.brief,self.prose)
    def test_unlearned_event(self):
        self.plan['presence_beats'][0]['known_events']=[2]
        with self.assertRaises(ContextError):
            validate_continuity(self.plan,self.brief,self.prose)
    def test_unearned_release(self):
        self.plan['exit_pressure']='low'
        with self.assertRaises(ContextError):
            validate_continuity(self.plan,self.brief,self.prose)
    def test_earned_release(self):
        self.plan['exit_pressure']='low'
        self.plan['earned_release']={'excerpt':'The guard lowered his voice.',
           'cause':'A separately confirmed change has reduced immediate danger.',
           'remaining_consequence':'The earlier damage remains unresolved.'}
        self.assertIn('earned_release',validate_continuity(self.plan,self.brief,self.prose)['performance_fields'])
    def test_pressure_reset(self):
        self.plan['entry_pressure']='low'
        with self.assertRaises(ContextError):
            validate_continuity(self.plan,self.brief,self.prose)
    def test_unearned_motif(self):
        self.plan['motif_beats'][0]['payoff_event']=1
        with self.assertRaises(ContextError):
            validate_continuity(self.plan,self.brief,self.prose)
    def test_invented_hook(self):
        self.plan['hook']['event_ids']=[99]
        with self.assertRaises(ContextError):
            validate_continuity(self.plan,self.brief,self.prose)
    def test_battle_is_a_supported_v5_continuity_hook(self):
        self.plan['hook']['mode']='battle'
        self.assertEqual(validate_continuity(self.plan,self.brief,self.prose)['motifs'],['bell'])

    def test_fake_excerpt(self):
        self.plan['presence_beats'][0]['excerpt']='He laughed happily.'
        with self.assertRaises(ContextError):
            validate_continuity(self.plan,self.brief,self.prose)
