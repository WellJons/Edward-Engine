import unittest
from core.direction import director_brief, validate_direction
from core.context import ContextError


class DirectionTests(unittest.TestCase):
    def setUp(self):
        self.brief=director_brief({'id':'s','revision':4,'events':[{'id':1},{'id':2}]},
                                  ['politics','politics'],'hero')
        self.plan={'brief_hash':self.brief['hash'],'mode':'politics',
                   'beats':[{'event_ids':[1,2],'emphasis':'Focus on consequences'}],
                   'stop_reason':'player_decision'}

    def test_complete_plan(self):
        result=validate_direction(self.plan,self.brief)
        self.assertTrue(result['repetition_warning'])
        self.assertTrue(result['requires_semantic_review'])

    def test_invented_event(self):
        self.plan['beats'][0]['event_ids']=[1,3]
        with self.assertRaises(ContextError):
            validate_direction(self.plan,self.brief)

    def test_omitted_event(self):
        self.plan['beats'][0]['event_ids']=[1]
        with self.assertRaises(ContextError):
            validate_direction(self.plan,self.brief)

    def test_battle_is_a_supported_v5_direction_mode(self):
        self.plan['mode']='battle'
        self.assertEqual(validate_direction(self.plan,self.brief)['plan']['mode'],'battle')

    def test_stale_plan(self):
        self.plan['brief_hash']='old'
        with self.assertRaises(ContextError):
            validate_direction(self.plan,self.brief)
