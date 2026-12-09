"""Two synthetic NPC choices through the real Astra transport.

Requests and resolved state are reproducible from the same fixture and
durable bridge results. No actual NPC memory or canon goes to Astra.
"""
import re
from pathlib import Path
import sqlite3
from contextlib import closing
from core.npc_rehearsal import ACTORS,VIEWER,initial_state,actor_packet,resolve_choice,visible_events
from core.turns import digest,canonical_json
from core.context import ContextError
from providers.astra.client import ProviderPending


def rehearsal(client,root,request,timeout=45):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,60}',request):
        raise ValueError('Invalid NPC rehearsal ID')
    base=Path(root)/'npc-rehearsal'
    base.mkdir(parents=True,exist_ok=True)
    state=initial_state()
    for actor in ACTORS:
        brief=actor_packet(state,actor)
        # Exclude director state hash and other actors' private memories.
        p=brief['packet']
        data={'actor':actor,'brief_hash':brief['hash'],
              'personal_context':p['context']['packet'],
              'options':p['options']}
        prompt=('Отдельный вымышленный тест выбора NPC. Не вызывай инструменты. '
                'Ты принимаешь решение за указанного персонажа, не за путника. '
                'Учитывай только его собственные мотивы, память, наблюдения и доступные варианты. '
                'Не используй сведения из других запросов. Не считай выбор уже исполненным. '
                'Можно ждать или отказаться от инициативы. Выбери один вариант без blocked. '
                'Ответ только JSON с полями actor, brief_hash (точная копия), option (ID варианта), '
                'reason (краткая причина, основанная на известных мотивах и обстоятельствах).\n'+canonical_json(data))
        ident='npc-'+digest(['npc-choice-v1',request,actor,brief['hash']])[:48]
        try:
            client.submit(ident,prompt,scope='synthetic')
            response=client.json_result(ident,timeout=timeout)
        except ProviderPending:
            return {'request':request,'pending':True,'accepted':False,
                    'completed_decisions':len(state['decisions']),'canonical_write':False,
                    'context_isolation_proven':False}
        try:
            state=resolve_choice(state,actor,response)
        except ContextError as exc:
            return {'request':request,'pending':False,'accepted':False,
                    'rejected_actor':actor,'reason':str(exc),'completed_decisions':len(state['decisions']),
                    'canonical_write':False,'context_isolation_proven':False}
    # One atomic local receipt per completed rehearsal. Replay never doubles
    # supplies or events. The fixture starts anew for each request ID.
    report={'request':request,'pending':False,'accepted':True,'canonical_write':False,
            'context_isolation_proven':False,'model_actor_decision':True,
            'actor_count':len(ACTORS),'decisions':state['decisions'],
            'world_revision':state['revision'],'stock':state['stock'],
            'clinic_reserved':state['clinic_reserved'],'clinic_in_transit':state['clinic_in_transit'],
            'clinic_delivered':state['clinic_delivered'],
            'player_visible_events':visible_events(state,VIEWER),
            'event_count':len(state['events']),'state_hash':digest(state),
            'semantic_review_required':True}
    with closing(sqlite3.connect(base/'receipts.sqlite3')) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS receipts (id TEXT PRIMARY KEY, hash TEXT NOT NULL, state TEXT NOT NULL)')
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT hash,state FROM receipts WHERE id=?',(request,)).fetchone()
        expected=(report['state_hash'],canonical_json(state))
        if row is not None and row!=expected:
            raise ContextError('NPC rehearsal receipt mismatch')
        if row is None:
            db.execute('INSERT INTO receipts VALUES (?,?,?)',(request,*expected))
    return report
