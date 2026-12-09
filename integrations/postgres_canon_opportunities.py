"""Read local canonical knowledge and prepare a reviewed private agenda task.

This is not a live story entrypoint. A caller owns the transaction and
semantic review. Recalling a source is not a newly witnessed world event.
"""
from core.context import ContextError
from core.canon_opportunities import opportunity_brief,compile_candidate
from core.turns import digest
from integrations.postgres_context import scalar
from integrations.postgres_agenda import register_observed_task


def load_opportunity_brief(conn,world,actor):
    # The card must match its imported snapshot and current character state.
    row=conn.execute('''
      SELECT w.revision,g.source_id,g.source_hash,g.current_concern,g.memory,g.speech_mode
      FROM engine.canon_agent_grounding g JOIN engine.worlds w ON w.id=g.world
      JOIN engine.actors a ON (a.world,a.id)=(g.world,g.actor)
      JOIN engine.rehearsal_presence p ON (p.world,p.actor,p.zone)=(a.world,a.id,a.location)
      JOIN engine.canon_character_state c ON (c.world,c.actor,c.batch,c.source_id)=(g.world,g.actor,g.batch,g.source_id)
      JOIN engine.canon_source_snapshots s ON (s.batch,s.source_id,s.content_hash)=(g.batch,g.source_id,g.source_hash)
      WHERE g.world=%s AND g.actor=%s AND a.alive AND a.controller='world'
        AND engine.canon_graph_world(g.world)='chronicles'
    ''',(world,actor)).fetchone()
    if not row:
        raise ContextError('No verified present canonical NPC')
    revision,sid,sh,concern,memory,speech=row
    claims=scalar(conn,'SELECT engine.canon_known_claims(%s,%s)',(world,actor))
    sources=conn.execute('''
       SELECT c.id,c.source_id,s.content_hash
       FROM engine.canon_claims c JOIN engine.canon_claim_access a
         ON (a.world,a.claim)=(c.world,c.id)
       JOIN engine.canon_source_snapshots s ON (s.batch,s.source_id)=(c.batch,c.source_id)
       WHERE c.world=%s AND a.actor=%s AND c.certainty='confirmed'
         AND a.access IN ('direct','reported','limited_perception')
    ''',(world,actor)).fetchall()
    mapping={r[0]:(r[1],r[2]) for r in sources}
    if set(mapping)!={c['id'] for c in claims}:
        raise ContextError('Known claim source snapshot missing')
    claims=[{**c,'source_id':mapping[c['id']][0],'source_hash':mapping[c['id']][1]} for c in claims]
    motives=[r[0] for r in conn.execute(
        'SELECT motive FROM engine.effective_agenda_motives WHERE world=%s AND actor=%s',
        (world,actor)).fetchall()]
    return opportunity_brief(actor,revision,{'source_id':sid,'source_hash':sh,'concern':concern,
        'memory':memory,'speech_mode':speech},claims,motives)


def canon_opportunity_audit(conn,world):
    """No personal text or hidden narrative plan returned to the console."""
    rows=conn.execute('''
        SELECT a.id,EXISTS(SELECT 1 FROM engine.canon_agent_grounding g
            WHERE (g.world,g.actor)=(a.world,a.id))
        FROM engine.actors a JOIN engine.rehearsal_presence p
          ON (p.world,p.actor,p.zone)=(a.world,a.id,a.location)
        WHERE a.world=%s AND a.alive AND a.controller='world' ORDER BY a.id
    ''',(world,)).fetchall()
    grounded=claims=memories=limited=0
    for actor,has_card in rows:
        if not has_card:
            continue
        p=load_opportunity_brief(conn,world,actor)['packet']
        grounded+=1
        claims+=len(p['claims'])
        memories+=len(p['grounding']['memory'])
        limited+=sum(c['access']=='limited_perception' for c in p['claims'])
    return {'present_npcs':len(rows),'grounded_present_npcs':grounded,
            'personal_memory_anchors':memories,'known_claim_anchors':claims,
            'limited_perception_anchors':limited,'ungrounded_present_npcs':len(rows)-grounded,
            'provider_called':False,'canonical_write':False}


def register_reviewed_candidate(conn,world,request,compiled,review):
    """Register a *private recall* of known evidence, never a performed action.

    A trusted director must assess the proposal before invoking this internal
    adapter. The supplied review is an attestation, not independent review.
    No CLI calls this function for live play. Roll back on any exception.
    """
    from psycopg.types.json import Jsonb
    if not isinstance(compiled,dict) or digest(compiled['candidate'])!=compiled['hash']:
        raise ContextError('Changed candidate')
    if not isinstance(review,dict) or set(review)!={'candidate_hash','accepted','rationale'} or review['candidate_hash']!=compiled['hash'] or review['accepted'] is not True:
        raise ContextError('Trusted director review required')
    if not isinstance(review['rationale'],str) or not 30<=len(review['rationale'].strip())<=2000:
        raise ContextError('Review rationale required')
    if not conn.execute("SELECT 1 FROM engine.live_story_runtime WHERE world=%s AND status='turn_open' AND active_request=%s FOR UPDATE",(world,request)).fetchone():
        raise ContextError('Active request required')
    status=scalar(conn,'SELECT engine.live_story_status(%s)',(world,))
    if status['world']['mode']!='sandbox' or status['runtime']['active_request']!=request:
        raise ContextError('Unsafe request')
    if conn.execute('SELECT 1 FROM engine.story_sessions WHERE world=%s AND pending_scene IS NOT NULL',(world,)).fetchone():
        raise ContextError('Scene already prepared')
    spec=compiled['candidate']['spec']
    fresh=load_opportunity_brief(conn,world,spec['actor'])
    if compile_candidate(fresh,spec)!=compiled:
        raise ContextError('Stale candidate or changed source')
    ident='canon-task-'+digest([world,request,compiled['hash']])[:48]
    # The observation is explicitly a recall, with no external audience.
    # The known excerpt is not a new perception or proof of task completion.
    report='Вспоминает известное обстоятельство: '+compiled['candidate']['evidence'][0]['excerpt']
    payload={'subject':ident,'request':request,'risk':spec['risk'],'available':True,
             'report':report,'basis':'canonical_recall','candidate_hash':compiled['hash'],
             'anchors':compiled['candidate']['evidence'],'review_hash':digest(review)}
    old=conn.execute("SELECT seq,payload FROM engine.events WHERE world=%s AND kind='agenda_observation' AND payload->>'subject'=%s",(world,ident)).fetchone()
    if old:
        if old[1]!=payload:
            raise ContextError('Conflicting recall receipt')
        event=old[0]
    else:
        event=scalar(conn,'SELECT engine.add_event(%s,%s,%s,%s,%s)',
                     (world,status['world']['minute'],'agenda_observation',Jsonb(payload),[spec['actor']]))
    receipt=register_observed_task(conn,world,request,{'actor':spec['actor'],'source_event':event,
        'excerpt':compiled['candidate']['evidence'][0]['excerpt'],'title':spec['title'],
        'benefits':spec['benefits'],'burden':spec['burden'],'risk':spec['risk']})
    return receipt|{'candidate_hash':compiled['hash'],'review_hash':digest(review),
                    'new_world_fact':False,'independent_review':False}
