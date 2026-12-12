"""Immutable archive envelope and durable, fail-closed staging delivery.

The staged archive is not the canonical Notion checkpoint. Its acknowledgement
must never be used as live_story_ack_notion's source hash.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager, closing
from pathlib import Path
from core.turns import canonical_json, digest


class ArchiveError(RuntimeError):
    pass


class ArchivePending(ArchiveError):
    pass


TEXT_FIELDS = ('title','world_date','location','prose','endpoint')
DELTA_FIELDS = ('knowledge','relationships','emotional_memory','injuries',
                'world','threads','promises')
RELATION_FIELDS = ('actors','places','threads','predecessors','arcs')


def require_text(x, field, limit):
    if not isinstance(x,str) or not x.strip() or len(x)>limit:
        raise ArchiveError('Invalid '+field)


def make_envelope(scene):
    required={'world','receipt','previous_source','previous_scene','scene_number',
              'title','world_date','location','prose','endpoint','event_ids',
              'relations','deltas'}
    if not isinstance(scene,dict) or set(scene)!=required:
        raise ArchiveError('Complete archive envelope required')
    for k in ('world','receipt','previous_source'):
        require_text(scene[k],k,256)
    if type(scene['previous_scene']) is not int or scene['previous_scene']<0:
        raise ArchiveError('Invalid previous scene')
    if type(scene['scene_number']) is not int or scene['scene_number']!=scene['previous_scene']+1:
        raise ArchiveError('Archive must follow previous scene')
    for k in TEXT_FIELDS:
        require_text(scene[k],k,120000 if k=='prose' else 2000)
    ids=scene['event_ids']
    if not isinstance(ids,list) or not ids or any(type(i) is not int or i<1 for i in ids) or len(set(ids))!=len(ids):
        raise ArchiveError('Invalid receipt event IDs')
    for key, fields in (('relations',RELATION_FIELDS),('deltas',DELTA_FIELDS)):
        obj=scene[key]
        if not isinstance(obj,dict) or set(obj)!=set(fields):
            raise ArchiveError('Incomplete '+key)
        for field in fields:
            values=obj[field]
            if not isinstance(values,list) or any(not isinstance(x,str) or not x.strip() or len(x)>4000 for x in values):
                raise ArchiveError('Invalid '+key+'.'+field)
            if len(set(values))!=len(values):
                raise ArchiveError('Duplicate '+key+'.'+field)
    if scene['previous_source'] not in scene['relations']['predecessors']:
        raise ArchiveError('Missing immediate causal predecessor')
    # Deep copy; no later mutation of caller data can change this envelope.
    import json
    payload=json.loads(canonical_json(scene))
    return {'payload':payload,'hash':digest(payload),
            'key':'edward-stage-'+digest([payload['world'],payload['receipt']])[:40]}


def verify_envelope(envelope):
    if not isinstance(envelope,dict) or set(envelope)!={'payload','hash','key'}:
        raise ArchiveError('Invalid envelope')
    if make_envelope(envelope['payload'])!=envelope:
        raise ArchiveError('Changed envelope')
    return envelope


class ArchiveOutbox:
    """One local writer at a time; claim creation under a SQLite write lock.

    After ambiguous create, search by immutable key but NEVER auto-create again.
    A verified staging record still needs canonical promotion and graph import.
    """
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS archive_jobs (
                key TEXT PRIMARY KEY, envelope TEXT NOT NULL, state TEXT NOT NULL,
                remote_id TEXT, verified_hash TEXT)''')

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path,timeout=10)) as db:
            with db:
                db.execute('BEGIN IMMEDIATE')
                yield db

    def enqueue(self,envelope):
        verify_envelope(envelope)
        key=envelope['key']
        encoded=canonical_json(envelope)
        with self.db() as db:
            row=db.execute('SELECT envelope FROM archive_jobs WHERE key=?',(key,)).fetchone()
            if row and row[0]!=encoded:
                raise ArchiveError('Receipt reused with different archive content')
            if not row:
                db.execute("INSERT INTO archive_jobs VALUES (?,?,'queued',NULL,NULL)",(key,encoded))
        return key

    def state(self,key):
        with self.db() as db:
            row=db.execute('SELECT state,remote_id,verified_hash FROM archive_jobs WHERE key=?',(key,)).fetchone()
            if row is None:
                raise ArchiveError('Archive job not enqueued')
            return dict(zip(('state','remote_id','verified_hash'),row))

    def deliver(self,envelope,transport):
        if getattr(transport,'staging_only',False) is not True:
            raise ArchiveError('Canonical archive transport not enabled')
        return self._deliver(envelope,transport)

    def _deliver(self,envelope,transport):
        # Shared idempotent delivery mechanics; the public staging API still
        # refuses canonical transports. Canonical scene publication uses a
        # distinct outbox and a committed SQL receipt, never this staging API.
        key=self.enqueue(envelope)
        status=self.state(key)
        # Re-read even on verified replay: external edits must be detected.
        existing=transport.find(key)
        if not isinstance(existing,list) or len(existing)>1:
            raise ArchiveError('Ambiguous archive key')
        if existing:
            remote=existing[0]
            if status['remote_id'] and remote!=status['remote_id']:
                raise ArchiveError('Archive identity changed')
        else:
            with self.db() as db:
                row=db.execute('SELECT state FROM archive_jobs WHERE key=?',(key,)).fetchone()
                if row[0]!='queued':
                    raise ArchivePending('Uncertain previous creation; reconcile by key, never duplicate')
                db.execute("UPDATE archive_jobs SET state='creating' WHERE key=?",(key,))
            # No transaction is held across the network. A timeout preserves
            # creating state, so a second caller only searches, never writes.
            remote=transport.create(envelope)
            if not isinstance(remote,str) or not remote.strip():
                raise ArchivePending('Creation returned no page ID')
            with self.db() as db:
                db.execute("UPDATE archive_jobs SET remote_id=? WHERE key=?",(remote,key))
        actual=transport.read(remote)
        if actual!=envelope:
            raise ArchiveError('Archive content readback mismatch')
        with self.db() as db:
            row=db.execute('SELECT remote_id FROM archive_jobs WHERE key=?',(key,)).fetchone()
            if row[0] and row[0]!=remote:
                raise ArchiveError('Archive identity conflict')
            db.execute("UPDATE archive_jobs SET state='verified',remote_id=?,verified_hash=? WHERE key=?",
                       (remote,envelope['hash'],key))
        return {'stage_page_id':remote,'envelope_hash':envelope['hash'],
                'status':'staged_verified','canonical_ack_allowed':False}
