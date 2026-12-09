"""Durable turn state machine. No provider or database side effects."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

# Only this transition graph can advance a turn. In particular a draft
# can never be published before its validated result is committed and synced.
TRANSITIONS = {
    'created': {'prepared', 'failed'},
    'prepared': {'submitted', 'failed'},
    'submitted': {'draft_received', 'failed'},
    'draft_received': {'validated', 'rejected', 'revision_requested'},
    'revision_requested': {'submitted'},
    'validated': {'committed', 'failed'},
    'committed': {'synced'},
    'synced': {'published'},
    'published': set(),
    'rejected': set(),
    'failed': set(),
}
REQUIRED = {
    'prepared': {'context_hash'},
    'submitted': {'provider_request'},
    'draft_received': {'draft'},
    'validated': {'draft_hash', 'validation'},
    'committed': {'receipt'},
    'synced': {'source_id', 'source_hash'},
    'published': set(),
    'rejected': {'reason'},
    'revision_requested': {'reason','draft_hash','review'},
    'failed': {'reason'},
}


def canonical_json(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(data):
    return hashlib.sha256(canonical_json(data).encode('utf-8')).hexdigest()


class TurnConflict(RuntimeError):
    pass


class TurnStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS turns (
                id TEXT PRIMARY KEY, world TEXT NOT NULL, revision INTEGER NOT NULL,
                player_input TEXT NOT NULL, mode TEXT NOT NULL, phase TEXT NOT NULL,
                created REAL NOT NULL, updated REAL NOT NULL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS turn_history (
                turn_id TEXT NOT NULL REFERENCES turns(id), seq INTEGER NOT NULL,
                phase TEXT NOT NULL, payload TEXT NOT NULL, created REAL NOT NULL,
                PRIMARY KEY(turn_id, seq))''')
            db.execute('''CREATE UNIQUE INDEX IF NOT EXISTS one_active_turn
                ON turns(world, mode)
                WHERE phase NOT IN ('published','rejected','failed')''')

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def create(self, world, revision, player_input, mode='rehearsal', request_id=None):
        if not isinstance(world, str) or not world.strip():
            raise ValueError('World required')
        if type(revision) is not int or revision < 0:
            raise ValueError('Invalid revision')
        if not isinstance(player_input, str) or not player_input.strip():
            raise ValueError('Player input required')
        if mode not in {'rehearsal', 'live'}:
            raise ValueError('Invalid mode')
        ident = request_id or uuid.uuid4().hex
        if not isinstance(ident, str) or not ident or len(ident) > 80:
            raise ValueError('Invalid request ID')
        with self.transaction() as db:
            existing = db.execute('SELECT * FROM turns WHERE id=?', (ident,)).fetchone()
            if existing:
                if tuple(existing[k] for k in ('world','revision','player_input','mode')) != (world, revision, player_input, mode):
                    raise TurnConflict('Request ID reused with different input')
                return dict(existing)
            now = time.time()
            try:
                db.execute('INSERT INTO turns VALUES (?,?,?,?,?,?,?,?)',
                           (ident, world, revision, player_input, mode, 'created', now, now))
            except sqlite3.IntegrityError as exc:
                raise TurnConflict('An unfinished turn already exists for this world and mode') from exc
            db.execute('INSERT INTO turn_history VALUES (?,?,?,?,?)', (ident, 0, 'created', '{}', now))
            return dict(db.execute('SELECT * FROM turns WHERE id=?', (ident,)).fetchone())

    def get(self, ident):
        with self.transaction() as db:
            row = db.execute('SELECT * FROM turns WHERE id=?', (ident,)).fetchone()
            if row is None:
                raise KeyError(ident)
            events = db.execute('SELECT * FROM turn_history WHERE turn_id=? ORDER BY seq', (ident,)).fetchall()
            return dict(row) | {'history': [dict(e) | {'payload': json.loads(e['payload'])} for e in events]}

    def transition(self, ident, expected, target, payload=None):
        payload = {} if payload is None else payload
        if not isinstance(payload, dict) or target not in TRANSITIONS.get(expected, set()):
            raise TurnConflict('Illegal phase transition')
        if not REQUIRED[target].issubset(payload):
            raise TurnConflict('Required transition evidence missing')
        encoded = canonical_json(payload)
        with self.transaction() as db:
            row = db.execute('SELECT * FROM turns WHERE id=?', (ident,)).fetchone()
            if row is None:
                raise KeyError(ident)
            last = db.execute('SELECT * FROM turn_history WHERE turn_id=? ORDER BY seq DESC LIMIT 1', (ident,)).fetchone()
            if row['phase'] == target and last['payload'] == encoded:
                return dict(row)  # safe replay of a completed local transition
            if row['phase'] != expected:
                raise TurnConflict('Stale turn phase')
            if target == 'revision_requested':
                draft = json.loads(last['payload'])['draft']
                if payload['draft_hash'] != digest(draft) or payload['review'].get('accepted') is not False:
                    raise TurnConflict('Revision must refer to a rejected draft')
            if target == 'validated':
                if payload['validation'] is not True:
                    raise TurnConflict('Validation must explicitly pass')
                draft = json.loads(last['payload'])['draft']
                if payload['draft_hash'] != digest(draft):
                    raise TurnConflict('Validation does not match draft')
            if target in {'committed', 'synced'}:
                for key in REQUIRED[target]:
                    if not isinstance(payload[key], str) or not payload[key].strip():
                        raise TurnConflict('Missing external acknowledgement')
            now = time.time()
            db.execute('INSERT INTO turn_history VALUES (?,?,?,?,?)',
                       (ident, last['seq'] + 1, target, encoded, now))
            db.execute('UPDATE turns SET phase=?,updated=? WHERE id=?', (target, now, ident))
            return dict(db.execute('SELECT * FROM turns WHERE id=?', (ident,)).fetchone())
