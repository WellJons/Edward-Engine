"""Authoritative NPC proposal adapter.

Rehearsal is intentionally rolled back. Production resolution is not enabled:
the database currently records intentions separately from their consequences.
"""
from __future__ import annotations

import uuid
from core.agents import decision_context, validate_proposal, observation_rehearsal
from core.context import ContextError
from integrations.postgres_context import scalar


def load_agent(conn, world, actor, observations, confirmed_contacts):
    own = scalar(conn, 'SELECT engine.canon_agent_packet(%s,%s)', (world,actor))
    return decision_context(actor, own, observations, confirmed_contacts)


def proposal_rehearsal(conn, world, actor):
    from psycopg.types.json import Jsonb
    try:
        conn.execute("SET LOCAL statement_timeout = '60s'")
        conn.execute("SET LOCAL lock_timeout = '5s'")
        before = scalar(conn, 'SELECT engine.live_story_status(%s)', (world,))
        if before['world']['mode'] != 'sandbox' or before['runtime']['status'] != 'await_player':
            raise ContextError('Unsafe rehearsal checkpoint')
        context = load_agent(conn, world, actor, [], [])
        decision = validate_proposal(observation_rehearsal(context), context)
        ident = 'agent-rehearsal-' + uuid.uuid4().hex
        params = (world,ident,actor,decision['revision'],Jsonb(decision['proposal']))
        query = 'SELECT engine.canon_agent_submit_intent(%s,%s,%s,%s,%s)'
        first = scalar(conn, query, params)
        repeat = scalar(conn, query, params)
        if first.get('status') != 'proposed' or first.get('world_changed') is not False:
            raise ContextError('Unexpected proposal result')
        if repeat.get('status') != 'already_proposed':
            raise ContextError('Proposal replay was not idempotent')
        summary = {'mode':'ROLLBACK_AGENT_REHEARSAL',
                   'proposal_accepted':True,'duplicate_idempotent':True,
                   'context_hash':context['hash'],'model_called':False,
                   'action_executed':False}
    finally:
        conn.rollback()
    conn.execute('SET TRANSACTION READ ONLY')
    try:
        after = scalar(conn, 'SELECT engine.live_story_status(%s)', (world,))
    finally:
        conn.rollback()
    if before['world'] != after['world'] or before['runtime'] != after['runtime']:
        raise ContextError('Checkpoint differs after rollback')
    return summary | {'checkpoint_unchanged':True}
