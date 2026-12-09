"""Read the actual engine packets, inside an explicitly rolled-back rehearsal.

No secrets or story text are printed. No model call happens here.
"""
from __future__ import annotations

import uuid
from core.context import compile_director_context, ordered_manifest, ContextError
from core.retrieval import split_sources, verify_coverage, source_batches
from integrations.postgres_threads import load_threads


def scalar(conn, query, params):
    row = conn.execute(query, params).fetchone()
    if not row or row[0] is None:
        raise ContextError('Engine returned no packet')
    return row[0]


def prepare_rehearsal(conn, world, session, minutes=1, budget=65000):
    if type(minutes) is not int or not 1 <= minutes <= 1440:
        raise ValueError('Minutes must be 1..1440')
    from psycopg.types.json import Jsonb
    before = None
    try:
        conn.execute("SET LOCAL statement_timeout = '60s'")
        conn.execute("SET LOCAL lock_timeout = '5s'")
        before = scalar(conn, 'SELECT engine.live_story_status(%s)', (world,))
        if before['world']['mode'] != 'sandbox' or before['runtime']['status'] != 'await_player':
            raise ContextError('Unsafe rehearsal checkpoint')
        # Discover the registered player from the selected story session.
        row = conn.execute('SELECT viewer FROM engine.story_sessions WHERE world=%s AND id=%s', (world, session)).fetchone()
        if not row:
            raise ContextError('Story session missing')
        viewer = row[0]
        request = 'context-rehearsal-' + uuid.uuid4().hex
        fixture = 'Technical context rehearsal only; not a canonical action.'
        opened = scalar(conn, 'SELECT engine.live_story_open_turn(%s,%s,%s,%s)',
                        (world, request, before['world']['revision'], fixture))
        if opened.get('status') != 'turn_open':
            raise ContextError('Could not open rehearsal')
        # Technical event supplies an explicit viewer-visible piece of evidence.
        # It is ALWAYS rolled back and is never handed to a narrator.
        scalar(conn, 'SELECT engine.live_story_record_observed_event(%s,%s,%s,%s,%s,%s,%s,%s)',
               (world, request, 'technical-action', viewer, 'live_player_action', fixture, Jsonb({}), None))
        tick = scalar(conn, 'SELECT engine.live_story_advance(%s,%s,%s)', (world, request, minutes))
        ready = scalar(conn, 'SELECT engine.story_prepare_next(%s,%s)', (world, session))
        if ready.get('status') != 'scene_ready':
            raise ContextError('Scene preparation stopped: ' + str(ready.get('status')))
        scene = ready['scene']
        manifest = ordered_manifest(scene['source_manifest'])
        thread_ledger = load_threads(conn,world,scene['source_manifest'])
        sources = []
        for source in manifest:
            sources.append(scalar(conn, 'SELECT engine.director_read_source(%s,%s,%s)',
                                  (world, scene['id'], source['id'])))
        bundle = compile_director_context(scene, sources, fixture, limit=2_000_000)
        chunks = split_sources(bundle['packet']['sources'])
        verify_coverage(bundle['packet']['sources'], chunks)
        batches = source_batches(chunks, max_chars=budget)
        summary = {'mode': 'ROLLBACK_CONTEXT_REHEARSAL',
                   'source_count': len(sources),
                   'event_count': len(scene['events']),
                   'context_hash': bundle['hash'],
                   'context_characters': bundle['characters'],
                   'source_chunks': len(chunks),
                   'source_batches': len(batches),
                   'coverage_verified': True,
                   'registered_threads':len(thread_ledger['packet']['threads']),
                   'active_threads':sum(t['status']=='Активна' for t in thread_ledger['packet']['threads']),
                   'thread_ledger_hash':thread_ledger['hash'],
                   'source_ranks': [s['rank'] for s in manifest],
                   'simulated_minutes': tick.get('minute'),
                   'model_called': False}
    finally:
        conn.rollback()
    conn.execute('SET TRANSACTION READ ONLY')
    try:
        after = scalar(conn, 'SELECT engine.live_story_status(%s)', (world,))
    finally:
        conn.rollback()
    unchanged = before['world'] == after['world'] and before['runtime'] == after['runtime']
    if not unchanged:
        raise ContextError('Checkpoint differs after rollback; inspect concurrent changes')
    return summary | {'checkpoint_unchanged': True}
