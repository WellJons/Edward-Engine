"""Read the actual engine packets, inside an explicitly rolled-back rehearsal.

No secrets or story text are printed. No model call happens here.
"""
from __future__ import annotations

import uuid
from core.context import compile_director_context, ordered_manifest, ContextError
from core.reading import reading_plan
from core.direction import director_brief
from core.turns import digest
from integrations.postgres_threads import load_threads


def scalar(conn, query, params):
    row = conn.execute(query, params).fetchone()
    if not row or row[0] is None:
        raise ContextError('Engine returned no packet')
    return row[0]


def bind_scene_context(scene,sources,player_input,viewer,continuity,threads,budget=65000):
    """Single director-only input for reading, dramaturgy and later review.

    Does not authorize a model call or claim that sources were understood.
    Exact observer projections are verified before any literary planning.
    """
    bundle=compile_director_context(scene,sources,player_input,limit=2_000_000)
    p=bundle['packet']
    if digest(continuity['packet'])!=continuity['hash'] or digest(threads['packet'])!=threads['hash']:
        raise ContextError('Changed continuity or thread packet')
    c=continuity['packet']
    if c.get('scope')!='director_only' or (c['scene'],c['revision'],c['viewer'],c['events'])!=(p['scene'],p['revision'],viewer,p['visible_events']):
        raise ContextError('Continuity does not match exact scene observations')
    if threads['packet']['manifest_hash']!=p['manifest_hash']:
        raise ContextError('Thread sources do not match prepared scene')
    reading=reading_plan(bundle,batch_chars=budget)
    direction=director_brief(scene,[],viewer)
    package={'scope':'director_only','context':bundle,'reading':reading,
             'continuity':continuity,'threads':threads,'direction':direction,
             'model_allowed':False,'canonical_write_allowed':False}
    return {'packet':package,'hash':digest(package)}


def load_prepared_context(conn,world,session,scene,player_input,budget=65000,*,notion_data=None,notion_reader=None):
    """Read the actual pending plan inside the caller-owned transaction."""
    from integrations.postgres_continuity import load_continuity
    row=conn.execute('''
      SELECT s.viewer,t.input_text FROM engine.story_sessions s
      JOIN engine.live_story_runtime l ON l.world=s.world
      JOIN engine.live_story_turns t ON (t.world,t.request_id)=(l.world,l.active_request)
      JOIN engine.director_plans p ON (p.world,p.id)=(s.world,s.pending_scene)
      JOIN engine.worlds w ON w.id=s.world
      WHERE s.world=%s AND s.id=%s AND s.pending_scene=%s
        AND l.status='turn_open' AND t.status='open' AND p.state='draft'
        AND p.revision=w.revision AND p.revision=%s
    ''',(world,session,scene['id'],scene['revision'])).fetchone()
    if not row or row[1]!=player_input:
        raise ContextError('Prepared plan not bound to active player input')
    viewer=row[0]
    authoritative=scalar(conn,'SELECT engine.story_scene_packet(%s,%s)',(world,session))['scene']
    if scene!=authoritative:
        raise ContextError('Prepared scene changed')
    sources=[scalar(conn,'SELECT engine.director_read_source(%s,%s,%s)',
                    (world,scene['id'],s['id'])) for s in ordered_manifest(scene['source_manifest'])]
    package=bind_scene_context(scene,sources,player_input,viewer,
        load_continuity(conn,world,scene['id']),
        load_threads(conn,world,scene['source_manifest']),budget)
    if notion_data is None and notion_reader is None:
        import os
        notion_data=os.environ.get("EDWARD_NOTION_MEMORY_DIR")
        if not notion_data:return package
        token=os.environ.get("EDWARD_NOTION_TOKEN")
        if not token:raise ContextError("Configured Notion memory requires EDWARD_NOTION_TOKEN")
        from integrations.notion_canon_reader import NotionCanonReader
        notion_reader=NotionCanonReader.from_token(token)
    if notion_data is None or notion_reader is None:
        raise ContextError('Configure both private Notion memory and reader')
    # The source_id and scene number come from the same existing runtime,
    # not from a guessed scene number or a historical page mention.
    boundary=conn.execute('SELECT source_id,source_scene FROM engine.live_story_runtime WHERE world=%s AND status=%s',(world,'turn_open')).fetchone()
    if not boundary:raise ContextError('No active canonical source boundary')
    from local_web.canon_memory import recall_for_scene
    recall=recall_for_scene(notion_data,notion_reader,source_id=boundary[0],source_scene=boundary[1],
        player_input=player_input,events=package['packet']['context']['packet']['visible_events'])
    packet=package['packet']|{'historical_recall':recall}
    return {'packet':packet,'hash':digest(packet)}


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
        package=load_prepared_context(conn,world,session,scene,fixture,budget)
        p=package['packet']
        bundle=p['context']
        batches=p['reading']['plan']['batches']
        thread_ledger=p['threads']
        summary = {'mode': 'ROLLBACK_CONTEXT_REHEARSAL',
                   'source_count': len(manifest),
                   'event_count': len(scene['events']),
                   'context_hash': bundle['hash'],
                   'context_characters': bundle['characters'],
                   'source_chunks': sum(len(b['chunks']) for b in batches),
                   'source_batches': len(batches),
                   'coverage_verified': True,
                   'registered_threads':len(thread_ledger['packet']['threads']),
                   'active_threads':sum(t['status']=='Активна' for t in thread_ledger['packet']['threads']),
                   'thread_ledger_hash':thread_ledger['hash'],
                   'source_ranks': [s['rank'] for s in manifest],
                   'scene_package_hash':package['hash'],
                   'witness_count':len(p['continuity']['packet']['witnesses']),
                   'continuity_hash':p['continuity']['hash'],
                   'direction_hash':p['direction']['hash'],
                   'reading_plan_hash':p['reading']['hash'],
                   'simulated_minutes': tick.get('minute'),
                   'model_called': False}
        if 'historical_recall' in p:
            h=p['historical_recall']
            summary['historical_recall']={k:h[k] for k in ('status','indexed_scene_count','cached_body_count','fetched_count')}
            summary['historical_recall']['excerpt_count']=len(h['excerpts'])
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
