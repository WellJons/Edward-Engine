import unittest
from core.context import ContextError
from core.regional_recall import build_recall,summarize_recall


def row(actor='npc'):
    return {'actor':actor,'card_id':'card-'+actor,'card_hash':'h-'+actor,
            'card_location':'The eastern district before departure','card_date':'Day 4',
            'runtime_location':'population_unconfirmed:'+actor,'region':'town',
            'activation_hash':'h-'+actor,'profile_card_hash':'h-'+actor,
            'profile_location':'The eastern district before departure',
            'scene_id':'scene','scene_hash':'s','verified_scene_hash':'s',
            'goal':'Find independent work','boundary':'Does not know the recent journey.',
            'concern':'Wishes to prepare before leaving.'}


class RegionalRecallTests(unittest.TestCase):
    def test_group_not_meeting(self):
        b=build_recall(112,[row(),row('other')])
        self.assertEqual(1,len(b['packet']['historical_regions']))
        self.assertFalse(b['packet']['historical_regions'][0]['co_presence_proven'])
        self.assertTrue(all(not a['current_presence_confirmed'] for a in b['packet']['actors']))
        self.assertFalse(b['packet']['execution_allowed'])
    def test_card_only(self):
        r=row()
        for k in ('region','activation_hash','profile_card_hash','profile_location',
                  'scene_id','scene_hash','verified_scene_hash'):
            r[k]=None
        b=build_recall(112,[r])
        s=summarize_recall(b)
        self.assertEqual(1,s['card_only'])
        self.assertEqual(0,s['region_anchors'])
        self.assertFalse(s['current_presence_inferred'])
    def test_changed_card(self):
        with self.assertRaises(ContextError):
            build_recall(112,[row()|{'card_hash':'new'}])
    def test_changed_location_evidence(self):
        with self.assertRaises(ContextError):
            build_recall(112,[row()|{'profile_location':'A different place'}])
    def test_changed_scene(self):
        with self.assertRaises(ContextError):
            build_recall(112,[row()|{'verified_scene_hash':'other'}])
    def test_missing_activated_profile(self):
        r=row()
        for k in ('region','profile_card_hash','profile_location','scene_id',
                  'scene_hash','verified_scene_hash'):
            r[k]=None
        with self.assertRaises(ContextError):
            build_recall(112,[r])
    def test_duplicate_or_present_actor(self):
        with self.assertRaises(ContextError):
            build_recall(112,[row(),row()])
        with self.assertRaises(ContextError):
            build_recall(112,[row()|{'runtime_location':'town'}])
    def test_modified_dossier(self):
        b=build_recall(112,[row()])
        b['packet']['actors'][0]['current_presence_confirmed']=True
        with self.assertRaises(ContextError):
            summarize_recall(b)
