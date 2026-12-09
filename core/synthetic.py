"""Small isolated story fixture for exercising the complete runtime.

No PostgreSQL, Notion, Astra, or actual story data. The deterministic provider
is a fixture, not a language model. SQLite writes exercise idempotency.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from contextlib import contextmanager, closing
from core.turns import canonical_json, digest
from core.agents import decision_context, validate_proposal
from core.direction import director_brief
from core.runtime import RuntimeErrorState


@contextmanager
def database(path):
    with closing(sqlite3.connect(path, timeout=10)) as db:
        with db:
            yield db


class SyntheticWorld:
    synthetic_only=True

    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with database(self.path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS world_state (id INTEGER PRIMARY KEY, revision INTEGER NOT NULL)')
            db.execute('INSERT OR IGNORE INTO world_state VALUES (1,0)')
            db.execute('CREATE TABLE IF NOT EXISTS receipts (turn_id TEXT PRIMARY KEY, draft_hash TEXT NOT NULL, context_hash TEXT NOT NULL, receipt TEXT NOT NULL)')

    def revision(self):
        with database(self.path) as db:
            return db.execute('SELECT revision FROM world_state WHERE id=1').fetchone()[0]

    def prepare(self,t):
        if t['world']!='synthetic-demo' or self.revision()!=t['revision']:
            raise RuntimeErrorState('Synthetic checkpoint mismatch')
        own={'actor':'keeper','revision':t['revision'],'allowed_intents':['observe','communicate'],
             'speech_mode':'spoken','memory':{'duty':'Keep the bridge safe'},
             'known_claims':[],'goal':'Protect travellers','fear':'Bridge collapse'}
        ctx=decision_context('keeper',own,[{'observer':'keeper','text':'A traveller is here'}],['traveller'])
        proposal={'actor':'keeper','context_hash':ctx['hash'],'proposal':{
            'action':'communicate','intent':'Warn the traveller about the bridge',
            'reason':'The keeper is responsible for safety','memory_keys':['duty'],
            'claim_ids':[],'target':'traveller','channel':'spoken'}}
        decision=validate_proposal(proposal,ctx)
        # In this small fixture only this known communication is resolved.
        events=[{'id':1,'actor':'keeper','report':'The keeper warns that the bridge is damaged.'}]
        scene={'id':t['id'],'revision':t['revision'],'events':events}
        brief=director_brief(scene,[],'traveller')
        direction={'brief_hash':brief['hash'],'mode':'travel','beats':[{'event_ids':[1],
                    'emphasis':'A practical warning changes the traveller’s next choice'}],
                    'stop_reason':'player_decision'}
        return {'revision':t['revision'],'player_input':t['player_input'],'events':events,
                'intent':decision,'brief':brief,'direction':direction}

    def commit(self,t,context,draft,review):
        dh,ch=digest(draft),digest(context)
        if review.get('accepted') is not True or review.get('draft_hash')!=dh or review.get('context_hash')!=ch:
            raise RuntimeErrorState('Unreviewed commit')
        receipt='synthetic-receipt-'+digest(t['id'])[:24]
        with database(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT draft_hash,context_hash,receipt FROM receipts WHERE turn_id=?',(t['id'],)).fetchone()
            if old:
                if old!=(dh,ch,receipt):
                    raise RuntimeErrorState('Commit replay conflict')
            else:
                if db.execute('SELECT revision FROM world_state WHERE id=1').fetchone()[0]!=t['revision']:
                    raise RuntimeErrorState('Stale world commit')
                db.execute('INSERT INTO receipts VALUES (?,?,?,?)',(t['id'],dh,ch,receipt))
                db.execute('UPDATE world_state SET revision=revision+1 WHERE id=1')
        return {'id':receipt,'draft_hash':dh,'synthetic':True}


class FixtureProvider:
    synthetic_only=True
    def __init__(self):
        self.requests={}
    def submit(self,ident,context):
        h=digest(context)
        if ident in self.requests and self.requests[ident]!=h:
            raise RuntimeErrorState('Provider request conflict')
        self.requests[ident]=h
    def receive(self,ident):
        if ident not in self.requests:
            raise RuntimeErrorState('Unknown request')
        return {'text':'— Мост повреждён, — предупредил смотритель. Он указал на тропу у реки.',
                'event_ids':[1],'endpoint':'The keeper waits for the traveller’s decision.'}


class FixtureReviewer:
    synthetic_only=True
    def review(self,context,draft):
        # Fixture-level evidence checking only. No semantic LLM review.
        expected={'text':'— Мост повреждён, — предупредил смотритель. Он указал на тропу у реки.',
                  'event_ids':[1],'endpoint':'The keeper waits for the traveller’s decision.'}
        ok=draft==expected and [x['id'] for x in context['events']]==draft.get('event_ids')
        return {'accepted':ok,'reason':'Unexpected fixture draft' if not ok else '',
                'context_hash':digest(context),'draft_hash':digest(draft)}


class SyntheticArchive:
    synthetic_only=True
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with database(self.path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS scenes (turn_id TEXT PRIMARY KEY, receipt TEXT NOT NULL, body TEXT NOT NULL, hash TEXT NOT NULL)')
    def sync(self,ident,receipt,draft):
        body=canonical_json(draft)
        h=digest(draft)
        if receipt.get('draft_hash')!=h:
            raise RuntimeErrorState('Archive draft mismatch')
        with database(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT receipt,body,hash FROM scenes WHERE turn_id=?',(ident,)).fetchone()
            row=(receipt['id'],body,h)
            if old and old!=row:
                raise RuntimeErrorState('Archive replay conflict')
            if not old:
                db.execute('INSERT INTO scenes VALUES (?,?,?,?)',(ident,*row))
        return {'id':'synthetic-source-'+digest(ident)[:24],'hash':h,
                'receipt':receipt['id'],'synthetic':True}
