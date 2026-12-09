import sys
import types
import unittest
from unittest.mock import patch
from integrations.postgres_agenda import audit_agendas,register_observed_task
from core.context import ContextError


class Rows:
    def __init__(self,rows):
        self.rows=rows
    def fetchone(self):
        return self.rows[0] if self.rows else None
    def fetchall(self):
        return self.rows


class Connection:
    def __init__(self):
        self.request='diag'
        self.calls=[]
        self.pending=False
        self.observed=True
        self.conflict=False
        self.status={'world':{'mode':'sandbox','revision':112,'minute':0},
                     'runtime':{'status':'turn_open','active_request':'diag','source_scene':294}}
    def execute(self,sql,params=()):
        sql=' '.join(sql.split())
        self.calls.append((sql,params))
        if 'live_story_status' in sql:
            return Rows([(self.status,)])
        if 'FOR UPDATE' in sql:
            return Rows([(1,)] if params[-1]==self.request else [])
        if 'pending_scene' in sql:
            return Rows([(1,)] if self.pending else [])
        if 'count(*) FROM engine.effective_agenda_motives' in sql:
            return Rows([('a',2),('b',3)])
        if 'agenda_candidates' in sql:
            return Rows([([{'opportunity':None,'title':None,'action':'wait','score':0,'blocked':None,'source_event':None}],)])
        if 'count(*) FROM engine.agenda_opportunities' in sql:
            return Rows([(0,0,0)])
        if 'SELECT a.location' in sql:
            return Rows([('zone',)])
        if 'SELECT e.seq,e.payload' in sql:
            assert "e.payload->>'request'=%s" in sql
            return Rows([(4,{'subject':'diag-a','risk':0,'available':True,'report':'Technical observed opportunity only.'})] if self.observed else [])
        if 'SELECT motive' in sql:
            return Rows([('duty',),('discovery',)])
        if 'SELECT zone,title,kind' in sql:
            return Rows([('zone','Diagnostic','task','a',None,None,{'duty':100},{})] if not self.conflict else [('zone','Changed','task','a',None,None,{'duty':100},{})])
        return Rows([])


class AgendaTests(unittest.TestCase):
    def setUp(self):
        self.conn=Connection()
        self.spec={'actor':'a','source_event':4,'excerpt':'Technical observed opportunity only.',
                   'title':'Diagnostic','benefits':{'duty':100},'burden':{},'risk':0}
        # Only the Jsonb wrapper is replaced; no psycopg needed in unit CI.
        modules={k:types.ModuleType(k) for k in ('psycopg','psycopg.types','psycopg.types.json')}
        modules['psycopg.types.json'].Jsonb=lambda x:x
        p=patch.dict(sys.modules,modules)
        p.start()
        self.addCleanup(p.stop)
    def test_audit(self):
        r=audit_agendas(self.conn,'world')
        self.assertEqual(2,r['calibrated_npcs'])
        self.assertEqual(2,r['no_eligible_option'])
        self.assertFalse(r['provider_called'])
    def test_register_observed(self):
        r=register_observed_task(self.conn,'world','diag',self.spec)
        self.assertEqual('diag-a',r['opportunity'])
        self.assertFalse(r['intention_executed'])
        self.assertTrue(any('agenda_observe' in q for q,_ in self.conn.calls))
    def test_wrong_request(self):
        with self.assertRaises(ContextError):
            register_observed_task(self.conn,'world','wrong',self.spec)
        self.assertFalse(any('INSERT' in q for q,_ in self.conn.calls))
    def test_unobserved(self):
        self.conn.observed=False
        with self.assertRaises(ContextError):
            register_observed_task(self.conn,'world','diag',self.spec)
        self.assertFalse(any('INSERT' in q for q,_ in self.conn.calls))
    def test_pending_scene(self):
        self.conn.pending=True
        with self.assertRaises(ContextError):
            register_observed_task(self.conn,'world','diag',self.spec)
    def test_uncalibrated(self):
        with self.assertRaises(ContextError):
            register_observed_task(self.conn,'world','diag',self.spec|{'benefits':{'unknown':100}})
        self.assertFalse(any('INSERT' in q for q,_ in self.conn.calls))
    def test_conflicting_existing_task(self):
        self.conn.conflict=True
        with self.assertRaises(ContextError):
            register_observed_task(self.conn,'world','diag',self.spec)
        self.assertFalse(any('agenda_observe' in q for q,_ in self.conn.calls))
