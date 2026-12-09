"""Use existing PostgreSQL clocks and NPC deliberation in rollback rehearsals.

No fictional results are persisted or sent to the model. Output is technical,
not a player's view. Real opportunities require reviewed scene evidence;
this module deliberately does not auto-create canonical opportunities.
"""
from __future__ import annotations

import uuid
from core.context import ContextError
from core.autonomy import agenda_brief,summarize_agenda,verify_tick
from integrations.postgres_context import scalar


def audit(conn,world):
    counts=conn.execute('''
      SELECT (SELECT count(*) FROM engine.agenda_opportunities WHERE world=%s),
             (SELECT count(*) FROM engine.agenda_perceptions WHERE world=%s),
             (SELECT count(*) FROM engine.director_tracks WHERE world=%s),
             (SELECT count(*) FROM engine.dramatic_threads WHERE world=%s),
             (SELECT count(*) FROM engine.director_motifs WHERE world=%s),
             (SELECT count(*) FROM engine.life_projects WHERE world=%s),
             (SELECT count(*) FROM engine.cultural_calendar WHERE world=%s)
    ''',(world,)*7).fetchone()
    out=dict(zip(('opportunities','perceptions','tracks','threads','motifs','life_projects','culture'),counts))
    rows=conn.execute('''SELECT subsystem,count(*),min(due) FROM engine.world_due_items(%s,
        (SELECT minute FROM engine.worlds WHERE id=%s)) GROUP BY subsystem ORDER BY subsystem''',(world,world)).fetchall()
    out['scheduled']=[{'subsystem':s,'jobs':n,'first_due':d} for s,n,d in rows]
    return out


def state(conn,world):
    return scalar(conn,'SELECT engine.live_story_status(%s)',(world,))


def rehearse(conn,world,minutes=1440):
    if type(minutes) is not int or not 1<=minutes<=1440:
        raise ValueError('Rehearsal duration must be 1..1440 minutes')
    try:
        conn.execute("SET LOCAL statement_timeout = '120s'")
        conn.execute("SET LOCAL lock_timeout = '5s'")
        before=state(conn,world)
        if before['world']['mode']!='sandbox' or before['runtime']['status']!='await_player':
            raise ContextError('Unsafe rehearsal checkpoint')
        viewers=conn.execute("SELECT id,location FROM engine.actors WHERE world=%s AND controller='player' AND alive",(world,)).fetchall()
        if len(viewers)!=1:
            raise ContextError('Exactly one living player required')
        viewer,location=viewers[0]
        request='world-rehearsal-'+uuid.uuid4().hex
        baseline=scalar(conn,'SELECT coalesce(max(seq),0) FROM engine.events WHERE world=%s',(world,))
        opened=scalar(conn,'SELECT engine.live_story_open_turn(%s,%s,%s,%s)',
                      (world,request,before['world']['revision'],'Technical world clock rehearsal, not a canonical action.'))
        if opened.get('status')!='turn_open':
            raise ContextError('Rehearsal did not open')
        tick=scalar(conn,'SELECT engine.live_story_advance(%s,%s,%s)',(world,request,minutes))
        after=state(conn,world)
        result=verify_tick(before['world'],after['world'],minutes,tick)
        rows=conn.execute('''
          SELECT e.kind,count(*),count(*) FILTER(WHERE v.actor IS NOT NULL)
          FROM engine.events e LEFT JOIN engine.event_audience v
          ON (v.world,v.event_seq,v.actor)=(e.world,e.seq,%s)
          WHERE e.world=%s AND e.seq>%s GROUP BY e.kind ORDER BY e.kind
        ''',(viewer,world,baseline)).fetchall()
        total=sum(r[1] for r in rows)
        visible=sum(r[2] for r in rows)
        # Compare actual packet IDs, not just the audience counts.
        packet=scalar(conn,'SELECT engine.scene_packet(%s,%s,%s)',(world,viewer,baseline))
        expected=conn.execute('''SELECT event_seq FROM engine.event_audience
          WHERE world=%s AND actor=%s AND event_seq>%s''',(world,viewer,baseline)).fetchall()
        if {e['id'] for e in packet['events']}!={r[0] for r in expected}:
            raise ContextError('Viewer event projection mismatch')
        if conn.execute('SELECT location FROM engine.actors WHERE world=%s AND id=%s',(world,viewer)).fetchone()[0]!=location:
            raise ContextError('Player location changed without an action')
        repeat=scalar(conn,'SELECT engine.live_story_advance(%s,%s,%s)',(world,request,minutes))
        if repeat!=tick or state(conn,world)['world']!=after['world']:
            raise ContextError('Scheduler replay mismatch')
        result.update(mode='ROLLBACK_WORLD_REHEARSAL',events_total=total,events_visible=visible,
                      events_offscreen=total-visible,projection_verified=True,duplicate_idempotent=True,
                      event_kinds=[{'kind':k,'total':n,'visible':v} for k,n,v in rows],
                      model_called=False,player_location_unchanged=True)
    finally:
        conn.rollback()
    conn.execute('SET TRANSACTION READ ONLY')
    try:
        restored=state(conn,world)
    finally:
        conn.rollback()
    if before['world']!=restored['world'] or before['runtime']!=restored['runtime']:
        raise ContextError('Checkpoint differs after rollback')
    return result|{'checkpoint_unchanged':True}


def prepare_observed_task(conn,world,actor,spec):
    """Read the real viewer-specific report and allowed motive calibration.

    Returns a director-only proposal, not an inserted opportunity. A later
    reviewed resolver must create an agenda_observation and causal link.
    """
    from core.autonomy import observed_task
    row=conn.execute("""SELECT a.controller,a.alive,w.revision
        FROM engine.actors a JOIN engine.worlds w ON w.id=a.world
        WHERE a.world=%s AND a.id=%s""",(world,actor)).fetchone()
    if not row or row[0]!='world' or row[1] is not True:
        raise ContextError('Living NPC required')
    source=spec.get('source_event') if isinstance(spec,dict) else None
    if type(source) is not int or source<1:
        raise ContextError('Invalid source event')
    packet=scalar(conn,'SELECT engine.scene_packet(%s,%s,%s)',(world,actor,source-1))
    seen=[e for e in packet['events'] if e['id']==source]
    if len(seen)!=1:
        raise ContextError('Event outside actor knowledge')
    motives=conn.execute('SELECT motive FROM engine.effective_agenda_motives WHERE world=%s AND actor=%s',(world,actor)).fetchall()
    result=observed_task(spec,seen[0],actor,{r[0] for r in motives})
    return result|{'revision':row[2],'scope':'director_only','executed':False}
