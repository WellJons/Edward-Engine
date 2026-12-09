"""Local agenda controller for the real engine; no model or network disclosure.

The DB owns presence, motive calibration, scoring and causal intentions.
A proposed opportunity is not an observation. Register only inside a
sandbox transaction with an existing matching observed event.
"""
from core.context import ContextError
from core.autonomy import agenda_brief,summarize_agenda,observed_task
from integrations.postgres_context import scalar


def audit_agendas(conn,world):
    status=scalar(conn,'SELECT engine.live_story_status(%s)',(world,))
    revision=status['world']['revision']
    rows=conn.execute('''
      SELECT a.id,(SELECT count(*) FROM engine.effective_agenda_motives m
        WHERE m.world=a.world AND m.actor=a.id)
      FROM engine.actors a JOIN engine.rehearsal_presence p
        ON (p.world,p.actor,p.zone)=(a.world,a.id,a.location)
      WHERE a.world=%s AND a.controller='world' AND a.alive ORDER BY a.id
    ''',(world,)).fetchall()
    eligible=blocked=positive=ready=waiting=0
    for actor,motives in rows:
        opts=scalar(conn,'SELECT engine.agenda_candidates(%s,%s)',(world,actor))
        summary=summarize_agenda(agenda_brief(actor,revision,opts))
        ready+=int(motives>0)
        waiting+=int(summary['eligible']==0)
        eligible+=summary['eligible']
        blocked+=summary['blocked']
        positive+=summary['positive_options']
    counts=conn.execute('''
      SELECT (SELECT count(*) FROM engine.agenda_opportunities WHERE world=%s),
             (SELECT count(*) FROM engine.agenda_perceptions WHERE world=%s),
             (SELECT count(*) FROM engine.agenda_intentions WHERE world=%s)
    ''',(world,)*3).fetchone()
    return {'revision':revision,'minute':status['world']['minute'],
            'scene':status['runtime']['source_scene'],'status':status['runtime']['status'],
            'confirmed_npcs':len(rows),'calibrated_npcs':ready,'no_eligible_option':waiting,
            'eligible_options':eligible,'blocked_options':blocked,'positive_options':positive,
            'registered_opportunities':counts[0],'perceptions':counts[1],'intentions':counts[2],
            'provider_called':False,'canonical_write':False}


def register_observed_task(conn,world,request,spec):
    """No commit here; caller must own the rollback/commit transaction.

    The observation must already exist, belong to the actor and active turn,
    and bind the opportunity ID, risk and availability. This adapter does
    not manufacture observations, decide narrative relevance or authorize
    a live turn. Only calibrated motive keys and a confirmed zone qualify.
    """
    from psycopg.types.json import Jsonb
    status=scalar(conn,'SELECT engine.live_story_status(%s)',(world,))
    if status['world']['mode']!='sandbox' or status['runtime']['status']!='turn_open' or status['runtime']['active_request']!=request or not request:
        raise ContextError('Active sandbox request required')
    if conn.execute('SELECT 1 FROM engine.story_sessions WHERE world=%s AND pending_scene IS NOT NULL',(world,)).fetchone():
        raise ContextError('Scene already prepared')
    actor=spec.get('actor')
    row=conn.execute('''
       SELECT a.location FROM engine.actors a JOIN engine.rehearsal_presence p
         ON (p.world,p.actor,p.zone)=(a.world,a.id,a.location)
       WHERE a.world=%s AND a.id=%s AND a.alive AND a.controller='world'
    ''',(world,actor)).fetchone()
    if not row:
        raise ContextError('Actor presence not confirmed')
    zone=row[0]
    event=conn.execute('''
       SELECT e.seq,e.payload FROM engine.events e JOIN engine.event_audience a
         ON (a.world,a.event_seq)=(e.world,e.seq)
       WHERE e.world=%s AND e.seq=%s AND a.actor=%s
         AND e.kind='agenda_observation' AND e.minute<=%s AND e.payload->>'request'=%s
    ''',(world,spec.get('source_event'),actor,status['world']['minute'],request)).fetchone()
    if not event:
        raise ContextError('Actor has no matching observation')
    ident=event[1].get('subject')
    if not isinstance(ident,str) or not ident or len(ident)>160 or event[1].get('risk')!=spec.get('risk') or event[1].get('available') is not True:
        raise ContextError('Observation identity, risk or availability mismatch')
    known={r[0] for r in conn.execute(
        'SELECT motive FROM engine.effective_agenda_motives WHERE world=%s AND actor=%s',
        (world,actor)).fetchall()}
    verified=observed_task(spec,{'id':event[0],'payload':event[1]},actor,known)
    # This operation is intentionally actor-targeted, not a broadcast.
    values=(zone,spec['title'],'task',actor,None,None,spec['benefits'],spec['burden'])
    conn.execute('''INSERT INTO engine.agenda_opportunities
      (world,id,zone,title,kind,target,requester,ability,benefits,burden)
      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(world,id) DO NOTHING''',
      (world,ident,*values[:6],Jsonb(values[6]),Jsonb(values[7])))
    old=conn.execute('''SELECT zone,title,kind,target,requester,ability,benefits,burden
       FROM engine.agenda_opportunities WHERE world=%s AND id=%s''',(world,ident)).fetchone()
    if old!=values:
        raise ContextError('Opportunity identity conflict')
    conn.execute('SELECT engine.agenda_observe(%s,%s,%s,%s,%s,%s)',
                 (world,actor,ident,event[0],spec['risk'],True))
    return {'opportunity':ident,'actor':actor,'source_event':event[0],
            'proposal_hash':verified['hash'],'intention_executed':False,
            'requires_semantic_review':True}
