import unittest
from unittest.mock import patch
from integrations.postgres_autonomy import rehearse
from core.context import ContextError


class Rows:
    def __init__(self,rows):
        self.rows=rows
    def fetchone(self):
        return self.rows[0] if self.rows else None
    def fetchall(self):
        return self.rows


class Connection:
    def __init__(self,stop=None):
        self.before={'world':{'mode':'sandbox','revision':12,'minute':0},
                     'runtime':{'status':'await_player'}}
        self.current=self.before
        self.stop=stop
        self.tick=None
        self.events=[]
        self.rollbacks=0
    def execute(self,sql,args=()):
        q=' '.join(sql.split())
        if q.startswith('SET '):
            return Rows([])
        if 'live_story_status' in q:
            return Rows([(self.current,)])
        if 'SELECT id,location' in q:
            return Rows([('ed','town')])
        if 'coalesce(max(seq)' in q:
            return Rows([(0,)])
        if 'live_story_open_turn' in q:
            return Rows([({'status':'turn_open'},)])
        if 'live_story_advance' in q:
            if self.tick is None:
                elapsed=0 if self.stop else args[-1]
                self.current={'world':{'mode':'sandbox','revision':12 if self.stop else 13,
                    'minute':elapsed},'runtime':{'status':'turn_open'}}
                self.tick={'minute':elapsed,'revision':self.current['world']['revision'],
                           'stop_reason':self.stop}
                if not self.stop:
                    self.tick.update(ticks=1,new_events=1)
                    self.events=[('npc_work',1,0)]
            return Rows([(self.tick,)])
        if 'SELECT e.kind,count(*)' in q:
            return Rows(self.events)
        if 'SELECT count(*) FROM engine.events' in q:
            return Rows([(len(self.events),)])
        if 'engine.scene_packet' in q:
            return Rows([({'events':[]},)])
        if 'SELECT event_seq FROM engine.event_audience' in q:
            return Rows([])
        if 'SELECT location FROM engine.actors' in q:
            return Rows([('town',)])
        if 'SELECT (p.actor IS NOT NULL' in q:
            return Rows([(True,True,True,False,1)])
        if 'SELECT status,effort_done' in q:
            return Rows([('completed',3,3,7)])
        if 'engine.is_causal_ancestor' in q:
            return Rows([(True,)])
        if 'SELECT 1 FROM engine.events' in q or 'SELECT 1 FROM engine.life_projects' in q:
            return Rows([])
        raise AssertionError(q)
    def rollback(self):
        self.rollbacks+=1
        self.current=self.before


class WorldRehearsalTests(unittest.TestCase):
    def test_seven_days_entrypoint(self):
        c=Connection()
        r=rehearse(c,'world',10080,project_plan=None)
        self.assertEqual(10080,r['elapsed_minutes'])
        self.assertEqual(1,r['events_offscreen'])
        self.assertTrue(r['checkpoint_unchanged'])
        self.assertEqual(2,c.rollbacks)
    def test_immediate_pause_without_tick_count(self):
        r=rehearse(Connection('group_dialogue'),'world',1440)
        self.assertEqual(0,r['elapsed_minutes'])
        self.assertEqual('group_dialogue',r['stop_reason'])
        self.assertEqual(0,r['events_total'])
    def test_project_entrypoint(self):
        c=Connection()
        with patch('integrations.postgres_autonomy.start_reviewed_project',
                   return_value={'id':'project','actor':'npc','start_event':1}) as start:
            r=rehearse(c,'world',4320,project_plan={
                'mode':'rollback_only','spec':{},'review':{}})
        start.assert_called_once()
        self.assertEqual(3,r['personal_project']['effort_done'])
        self.assertTrue(r['checkpoint_unchanged'])
    def test_reject_live_project(self):
        c=Connection()
        with self.assertRaises(ContextError):
            rehearse(c,'world',4320,project_plan={'mode':'live','spec':{},'review':{}})
        self.assertEqual(1,c.rollbacks)
    def test_invalid_duration(self):
        for n in (0,10081,True):
            with self.assertRaises(ValueError):
                rehearse(Connection(),'world',n)
