"""Relation-first, read-only canonical autonomy matrix.

The caller supplies a consistent read-only transaction. No model call,
future action or private narrative text is emitted by the CLI audit.
"""
from core.context import ContextError
from core.director_intake import matrix
from integrations.checkpoint import load_checkpoint
from integrations.postgres_canon_opportunities import load_opportunity_brief
from integrations.postgres_context import scalar


def load_matrix(conn,world,session='rehearsal'):
    checkpoint=load_checkpoint(conn,world)
    viewer=scalar(conn,'SELECT viewer FROM engine.story_sessions WHERE world=%s AND id=%s',(world,session))
    graph=scalar(conn,'SELECT engine.canon_graph_world(%s)',(world,))
    batch=scalar(conn,'SELECT batch FROM engine.canon_checkpoint WHERE world=%s',(graph,))
    source=checkpoint['scene_id']
    # Use the relation index, not a city-wide list or guessed cast.
    rows=conn.execute('''
      SELECT DISTINCT e.target_id,c.actor,a.controller,a.alive,a.location,
        p.actor IS NOT NULL,g.goal,g.fear,g.boundary,g.voice
      FROM engine.canon_index_edges e
      JOIN engine.canon_catalog k ON (k.world,k.id)=(e.world,e.target_id)
      LEFT JOIN engine.canon_character_state c ON c.world=%s AND c.source_id=e.target_id
      LEFT JOIN engine.actors a ON (a.world,a.id)=(c.world,c.actor)
      LEFT JOIN engine.rehearsal_presence p ON (p.world,p.actor,p.zone)=(a.world,a.id,a.location)
      LEFT JOIN engine.canon_agent_grounding g ON (g.world,g.actor)=(a.world,a.id)
      WHERE e.world=%s AND e.source_id=%s AND e.relation='Персонажи'
        AND k.kind='character' AND k.disposition<>'excluded'
      ORDER BY e.target_id
    ''',(world,graph,source)).fetchall()
    if not rows or len({r[0] for r in rows})!=len(rows):
        raise ContextError('Ambiguous scene cast')
    participants=[]
    players=0
    for sid,actor,controller,alive,location,present,goal,fear,boundary,voice in rows:
        if actor==viewer and controller=='player' and alive and present:
            players+=1
            continue
        if not actor or controller!='world' or not alive or not present or not all((goal,fear,boundary,voice)):
            raise ContextError('Scene participant lacks confirmed grounding or presence')
        b=load_opportunity_brief(conn,world,actor)
        if b['packet']['grounding']['source_id']!=sid:
            raise ContextError('Participant source mismatch')
        participants.append({'actor':actor,'brief':b,'goal':goal,'fear':fear,
                             'boundary':boundary,'voice':voice,'location':location})
    if players!=1:
        raise ContextError('Player not confirmed in current cast')
    threads=conn.execute('''
      SELECT r.id,s.content_hash,r.dramatic_debt,r.trigger_context,r.priority
      FROM engine.canon_thread_records r
      JOIN engine.canon_catalog c ON (c.world,c.id)=(r.world,r.id)
      JOIN engine.canon_source_snapshots s ON (s.batch,s.source_id)=(r.batch,r.source_id)
      WHERE r.world=%s AND r.batch=%s AND r.status='Активна'
        AND c.kind='thread' AND c.disposition<>'excluded'
        AND c.source_status=r.status AND c.priority=r.priority ORDER BY r.id
    ''',(graph,batch)).fetchall()
    required=conn.execute('''
      SELECT e.target_id FROM engine.canon_index_edges e
      JOIN engine.canon_catalog c ON (c.world,c.id)=(e.world,e.target_id)
      WHERE e.world=%s AND e.source_id=%s AND e.relation='Нарративные нити'
        AND c.kind='thread' AND c.source_status='Активна' AND c.disposition<>'excluded'
    ''',(graph,source)).fetchall()
    if not {r[0] for r in required}<={r[0] for r in threads}:
        raise ContextError('Active linked thread missing')
    return matrix(checkpoint,viewer,participants,[dict(zip(
        ('id','hash','debt','trigger','priority'),t)) for t in threads])


def director_preflight(conn,world,session='rehearsal'):
    b=load_matrix(conn,world,session)
    p=b['packet']
    return {'scene':p['checkpoint']['scene_number'],'revision':p['checkpoint']['revision'],
            'matrix_hash':b['hash'],'scene_npcs':len(p['participants']),
            'personal_memory_anchors':sum(len(a['brief']['packet']['grounding']['memory']) for a in p['participants']),
            'known_claim_anchors':sum(len(a['brief']['packet']['claims']) for a in p['participants']),
            'active_threads':len(p['active_threads']),
            'awaiting_player':True,'proposal_generated':False,'provider_called':False,
            'canonical_write':False}
