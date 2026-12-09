"""Adapter to existing NPC dialogue and meeting resolution in PostgreSQL.

No provider access. Rehearsals use explicit technical events, always roll
back, and never print character packets, NPC secrets or dialogue.
"""
from __future__ import annotations

import uuid
from core.context import ContextError
from core.dialogue import dialogue_context, validate_dialogue
from integrations.postgres_context import scalar


def load_turn(conn,world,conversation,actor,mode,confirmed_members):
    query={'pair':'SELECT engine.agent_turn_packet(%s,%s,%s)',
           'group':'SELECT engine.agent_group_packet(%s,%s,%s)'}[mode]
    packet=scalar(conn,query,(world,conversation,actor))
    return dialogue_context(packet,actor,mode,confirmed_members)


def require_active(conn,world,request):
    # Existing engine takes the world lock. Use the same lock order here.
    scalar(conn,'SELECT engine.assert_sandbox(%s) IS NULL',(world,))
    row=conn.execute('SELECT status,active_request FROM engine.live_story_runtime WHERE world=%s FOR UPDATE',(world,)).fetchone()
    if not row or tuple(row)!=('turn_open',request):
        raise ContextError('Request is not the active world turn')


def submit_npc_turn(conn,world,request,response,context):
    from psycopg.types.json import Jsonb
    require_active(conn,world,request)
    d=validate_dialogue(response,context)
    args=(world,d['conversation'],d['actor'],d['turn'],d['revision'],Jsonb(d['proposal']))
    if d['mode']=='pair':
        return scalar(conn,'SELECT engine.agent_submit_turn(%s,%s,%s,%s,%s,%s)',args)
    return scalar(conn,'SELECT engine.agent_group_submit(%s,%s,%s,%s,%s,%s,false)',args)


def dialogue_rehearsal(conn,world,first,second):
    from psycopg.types.json import Jsonb
    if first==second:
        raise ContextError('Two distinct NPCs required')
    try:
        conn.execute("SET LOCAL statement_timeout = '60s'")
        conn.execute("SET LOCAL lock_timeout = '5s'")
        before=scalar(conn,'SELECT engine.live_story_status(%s)',(world,))
        if before['world']['mode']!='sandbox' or before['runtime']['status']!='await_player':
            raise ContextError('Unsafe rehearsal checkpoint')
        request='dialogue-rehearsal-'+uuid.uuid4().hex
        dialogue=request+'-pair'
        opened=scalar(conn,'SELECT engine.live_story_open_turn(%s,%s,%s,%s)',
                      (world,request,before['world']['revision'],'Technical NPC dialogue rehearsal. Not canonical.'))
        if opened.get('status')!='turn_open':
            raise ContextError('Cannot open test turn')
        members=[first,second]
        cause=scalar(conn,'SELECT engine.add_event(%s,%s,%s,%s,%s)',
                     (world,before['world']['minute'],'world_observation',
                      Jsonb({'actor':first,'report':'Technical fixture, not canonical.'}),members))
        scalar(conn,'SELECT engine.agent_open_dialogue(%s,%s,%s,%s,%s,%s)',
               (world,dialogue,first,second,cause,4))
        ctx=load_turn(conn,world,dialogue,first,'pair',members)
        response={'actor':first,'context_hash':ctx['hash'],
                  'proposal':{'action':'say','speech':'Technical rehearsal utterance.'}}
        result=submit_npc_turn(conn,world,request,response,ctx)
        repeat=submit_npc_turn(conn,world,request,response,ctx)
        if result.get('status')!='committed' or repeat.get('status')!='already_committed' or result.get('event')!=repeat.get('event'):
            raise ContextError('Dialogue did not commit or replay safely')
        event=result['event']
        audience=conn.execute('SELECT actor FROM engine.event_audience WHERE world=%s AND event_seq=%s ORDER BY actor',(world,event)).fetchall()
        if {a[0] for a in audience}!=set(members):
            raise ContextError('Unexpected dialogue audience')
        next_ctx=load_turn(conn,world,dialogue,second,'pair',members)
        reply={'actor':second,'context_hash':next_ctx['hash'],
               'proposal':{'action':'close','speech':'Technical rehearsal end.'}}
        closed=submit_npc_turn(conn,world,request,reply,next_ctx)
        if closed.get('dialogue_status')!='closed':
            raise ContextError('Dialogue failed to close')
        summary={'mode':'ROLLBACK_DIALOGUE_REHEARSAL','event_created':True,
                 'duplicate_idempotent':True,'audience_verified':True,
                 'alternate_speaker':True,'closed':True,'model_called':False}
    finally:
        conn.rollback()
    conn.execute('SET TRANSACTION READ ONLY')
    try:
        after=scalar(conn,'SELECT engine.live_story_status(%s)',(world,))
    finally:
        conn.rollback()
    if before['world']!=after['world'] or before['runtime']!=after['runtime']:
        raise ContextError('Checkpoint differs after rollback')
    return summary|{'checkpoint_unchanged':True}
