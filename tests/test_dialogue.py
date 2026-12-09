import unittest

from core.dialogue import dialogue_context, validate_dialogue
from core.context import ContextError


class DialogueTests(unittest.TestCase):
    def setUp(self):
        self.packet={'actor':'a','dialogue':'d','turn':1,'revision':12,
                     'counterparty':{'id':'b'},'allowed_actions':['say','offer_payment','disclose_fact']}
        self.ctx=dialogue_context(self.packet,'a','pair',['a','b'])
        self.reply={'actor':'a','context_hash':self.ctx['hash'],'proposal':{'action':'say','speech':'Hello'}}
    def test_speech(self):
        self.assertEqual('a',validate_dialogue(self.reply,self.ctx)['actor'])
    def test_wrong_speaker(self):
        with self.assertRaises(ContextError):
            validate_dialogue(self.reply|{'actor':'b'},self.ctx)
    def test_unconfirmed_member(self):
        with self.assertRaises(ContextError):
            dialogue_context(self.packet,'a','pair',['a','c'])
    def test_extra_outcome(self):
        self.reply['proposal']['outcome']='Everyone obeys'
        with self.assertRaises(ContextError):
            validate_dialogue(self.reply,self.ctx)
    def test_payment(self):
        self.reply['proposal']={'action':'offer_payment','speech':'I offer one coin','payer':'a','coins':1}
        self.assertEqual(1,validate_dialogue(self.reply,self.ctx)['proposal']['coins'])
        self.reply['proposal']['coins']=True
        with self.assertRaises(ContextError):
            validate_dialogue(self.reply,self.ctx)
    def test_player_wait(self):
        packet={'actor':'hero','meeting':'m','turn':2,'revision':2,'status':'await_player',
                'participants':[{'id':'hero'},{'id':'a'},{'id':'b'}],'allowed_actions':['say']}
        with self.assertRaises(ContextError):
            dialogue_context(packet,'hero','group',['hero','a','b'])
    def test_unknown_vote(self):
        packet={'actor':'a','meeting':'m','turn':3,'revision':3,'status':'open',
                'participants':[{'id':'a'},{'id':'b'},{'id':'c'}],
                'allowed_actions':['support'],'transcript':[{'turn':1,'kind':'agent_group_propose'}]}
        ctx=dialogue_context(packet,'a','group',['a','b','c'])
        reply={'actor':'a','context_hash':ctx['hash'],'proposal':{'action':'support','speech':'I agree','proposal_turn':1}}
        self.assertEqual(1,validate_dialogue(reply,ctx)['proposal']['proposal_turn'])
        reply['proposal']['proposal_turn']=2
        with self.assertRaises(ContextError):
            validate_dialogue(reply,ctx)
    def test_context_hash(self):
        self.packet['revision']=13
        with self.assertRaises(ContextError):
            validate_dialogue(self.reply,self.ctx)
