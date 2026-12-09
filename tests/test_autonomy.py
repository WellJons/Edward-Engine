import unittest

from core.context import ContextError
from core.autonomy import agenda_brief,summarize_agenda,verify_tick


class AutonomyTests(unittest.TestCase):
    def setUp(self):
        self.options=[
            {'opportunity':'x','title':'Task','action':'plan','score':30,'blocked':None,'source_event':1},
            {'opportunity':'y','title':'Unknown','action':'plan','score':99,'blocked':'absent','source_event':2},
            {'opportunity':None,'title':None,'action':'wait','score':0,'blocked':None,'source_event':None}]
    def test_summary(self):
        result=summarize_agenda(agenda_brief('npc',10,self.options))
        self.assertEqual(1,result['positive_options'])
        self.assertEqual(1,result['blocked'])
        self.assertFalse(result['executed'])
    def test_missing_source(self):
        self.options[0]['source_event']=None
        with self.assertRaises(ContextError):
            agenda_brief('npc',10,self.options)
    def test_wait_required(self):
        with self.assertRaises(ContextError):
            agenda_brief('npc',10,self.options[:2])
    def test_tampering(self):
        brief=agenda_brief('npc',10,self.options)
        self.options[0]['score']=99
        with self.assertRaises(ContextError):
            summarize_agenda(brief)
    def test_clock(self):
        self.assertEqual(5,verify_tick({'minute':0,'revision':1},{'minute':5,'revision':2},5,
            {'minute':5,'revision':2,'stop_reason':None})['elapsed_minutes'])
    def test_clock_overrun(self):
        with self.assertRaises(ContextError):
            verify_tick({'minute':0,'revision':1},{'minute':6,'revision':2},5,{'minute':6,'revision':2})
    def test_stop(self):
        self.assertEqual('await_player',verify_tick({'minute':0,'revision':1},{'minute':2,'revision':2},5,
            {'minute':2,'revision':2,'stop_reason':'await_player'})['stop_reason'])
    def test_unexplained_stop(self):
        with self.assertRaises(ContextError):
            verify_tick({'minute':0,'revision':1},{'minute':2,'revision':2},5,{'minute':2,'revision':2})


    def test_observed_task(self):
        from core.autonomy import observed_task
        spec={'actor':'npc','source_event':1,'excerpt':'The bridge needs repair.',
              'title':'Inspect the bridge','benefits':{'duty':30},'burden':{},'risk':5}
        event={'id':1,'payload':{'report':'The bridge needs repair.'}}
        self.assertTrue(observed_task(spec,event,'npc',{'duty','safety'})['requires_semantic_review'])
        with self.assertRaises(ContextError):
            observed_task(spec,event,'other',{'duty','safety'})
        with self.assertRaises(ContextError):
            observed_task(spec,event,'npc',{'duty'})
        with self.assertRaises(ContextError):
            observed_task(spec,{'id':1,'payload':{}},'npc',{'duty','safety'})
        with self.assertRaises(ContextError):
            observed_task(spec|{'benefits':{'unknown':90}},event,'npc',{'duty','safety'})
