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
    out['npc_coverage']=coverage(conn,world)
    from core.regional_recall import summarize_recall
    out['regional_recall']=summarize_recall(load_regional_recall(conn,world))
    from integrations.postgres_politics import political_audit
    out['politics']=political_audit(conn,world)
    return out


def coverage(conn,world):
    """Distinguish grounded characters from active, safely located actors."""
    rows=conn.execute('''
      SELECT (p.actor IS NOT NULL AND p.zone=a.location) AS present,
             g.actor IS NOT NULL AS grounded,n.actor IS NOT NULL AS runtime,
             a.location LIKE '%%unconfirmed%%' AS unknown_location,count(*)
      FROM engine.actors a
      LEFT JOIN engine.rehearsal_presence p ON (p.world,p.actor)=(a.world,a.id)
      LEFT JOIN engine.canon_agent_grounding g ON (g.world,g.actor)=(a.world,a.id)
      LEFT JOIN engine.npc_runtime n ON (n.world,n.actor)=(a.world,a.id)
      WHERE a.world=%s AND a.controller='world' AND a.alive
      GROUP BY 1,2,3,4 ORDER BY 1 DESC,2 DESC,3 DESC,4 DESC
    ''',(world,)).fetchall()
    return {'living':sum(r[4] for r in rows),
            'confirmed_presence':sum(r[4] for r in rows if r[0]),
            'grounded':sum(r[4] for r in rows if r[1]),
            'daily_runtime':sum(r[4] for r in rows if r[2]),
            'present_without_runtime':sum(r[4] for r in rows if r[0] and not r[2]),
            'unknown_location':sum(r[4] for r in rows if r[3]),
            'runtime_without_confirmed_presence':sum(r[4] for r in rows if r[2] and not r[0])}


def start_reviewed_project(conn,world,request,spec,review):
    """Internal rollback-only caller; never silently activate another actor."""
    from psycopg.types.json import Jsonb
    from core.life_planning import prepare_project,approved_project
    from integrations.postgres_canon_opportunities import load_opportunity_brief
    if not isinstance(spec,dict) or not isinstance(spec.get('opportunity'),dict):
        raise ContextError('Invalid project proposal')
    if not conn.execute("SELECT 1 FROM engine.live_story_runtime WHERE world=%s AND active_request=%s AND status='turn_open' FOR UPDATE",(world,request)).fetchone():
        raise ContextError('Active rehearsal request required')
    if state(conn,world)['world']['mode']!='sandbox':
        raise ContextError('Sandbox required')
    if conn.execute('SELECT 1 FROM engine.story_sessions WHERE world=%s AND pending_scene IS NOT NULL',(world,)).fetchone():
        raise ContextError('Scene already prepared')
    actor=spec['opportunity'].get('actor')
    if not isinstance(actor,str) or not actor:
        raise ContextError('Missing project actor')
    brief=load_opportunity_brief(conn,world,actor)
    p=approved_project(brief,prepare_project(brief,spec),review)
    if not conn.execute('''SELECT 1 FROM engine.npc_runtime n JOIN engine.identity_core i
      ON (i.world,i.actor)=(n.world,n.actor) WHERE n.world=%s AND n.actor=%s''',(world,actor)).fetchone():
        raise ContextError('Personal runtime not calibrated')
    if conn.execute('SELECT 1 FROM engine.life_projects WHERE world=%s AND id=%s',(world,p['id'])).fetchone():
        raise ContextError('Existing project; never restart automatically')
    event=scalar(conn,'SELECT engine.start_life_project(%s,%s,%s,%s,%s,%s,%s,%s,%s)',
        (world,p['id'],actor,p['kind'],p['goal'],None,p['priority'],p['effort'],p['cost_per_work']))
    conn.execute("UPDATE engine.events SET payload=payload||%s WHERE world=%s AND seq=%s AND kind='life_project_started'",
        (Jsonb({'basis':'canonical_recall','request':request,'source_anchors':p['evidence'],
                'review_hash':p['review_hash'],'result_boundary':p['boundary']}),world,event))
    return {'id':p['id'],'start_event':event,'actor':actor}


def state(conn,world):
    return scalar(conn,'SELECT engine.live_story_status(%s)',(world,))


def rehearse(conn,world,minutes=1440,project_plan=None):
    if type(minutes) is not int or not 1<=minutes<=10080:
        raise ValueError('Rehearsal duration must be 1..10080 minutes')
    project=None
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
        project=None
        if project_plan is not None:
            if not isinstance(project_plan,dict) or set(project_plan)!={'mode','spec','review'} or project_plan['mode']!='rollback_only':
                raise ContextError('Explicit rollback-only personal project plan required')
            project=start_reviewed_project(conn,world,request,project_plan['spec'],project_plan['review'])
        scheduler_baseline=scalar(conn,'SELECT coalesce(max(seq),0) FROM engine.events WHERE world=%s',(world,))
        tick=scalar(conn,'SELECT engine.live_story_advance(%s,%s,%s)',(world,request,minutes))
        after=state(conn,world)
        result=verify_tick(before['world'],after['world'],minutes,tick)
        rows=conn.execute('''
          SELECT e.kind,count(*),count(*) FILTER(WHERE v.actor IS NOT NULL)
          FROM engine.events e LEFT JOIN engine.event_audience v
          ON (v.world,v.event_seq,v.actor)=(e.world,e.seq,%s)
          WHERE e.world=%s AND e.seq>%s GROUP BY e.kind ORDER BY e.kind
        ''',(viewer,world,baseline)).fetchall()
        actual_new=scalar(conn,'SELECT count(*) FROM engine.events WHERE world=%s AND seq>%s',(world,scheduler_baseline))
        if tick.get('new_events',0)!=actual_new:
            raise ContextError('Scheduler event receipt mismatch')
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
        if project is not None:
            row=conn.execute('''SELECT status,effort_done,effort_required,last_event FROM engine.life_projects
              WHERE world=%s AND id=%s AND actor=%s''',(world,project['id'],project['actor'])).fetchone()
            if not row:
                raise ContextError('Project state missing')
            if row[3]!=project['start_event'] and not scalar(conn,
                'SELECT engine.is_causal_ancestor(%s,%s,%s)',(world,project['start_event'],row[3])):
                raise ContextError('Project progress has no causal origin')
            if conn.execute('''SELECT 1 FROM engine.events e JOIN engine.event_audience v
                ON (v.world,v.event_seq)=(e.world,e.seq)
                WHERE e.world=%s AND e.payload->>'subject'=%s AND v.actor=%s''',
                (world,project['id'],viewer)).fetchone():
                raise ContextError('Private project exposed')
            result['personal_project']={'status':row[0],'effort_done':row[1],
                'effort_required':row[2],'causal_origin_verified':True}
        result.update(ticks=tick.get('ticks'),coverage=coverage(conn,world),
                      mode='ROLLBACK_WORLD_REHEARSAL',events_total=total,events_visible=visible,
                      events_offscreen=total-visible,projection_verified=True,duplicate_idempotent=True,
                      event_kinds=[{'kind':k,'total':n,'visible':v} for k,n,v in rows],
                      model_called=False,player_location_unchanged=True)
    finally:
        conn.rollback()
    conn.execute('SET TRANSACTION READ ONLY')
    try:
        restored=state(conn,world)
        if project is not None and conn.execute('SELECT 1 FROM engine.life_projects WHERE world=%s AND id=%s',(world,project['id'])).fetchone():
            raise ContextError('Project survived rollback')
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



def load_regional_recall(conn,world):
    """Use existing historical population anchors and exact card snapshots.

    Caller owns the read-only, repeatable-read transaction. The dossier is
    private; audit returns counts, never character plans or source text.
    """
    from core.regional_recall import build_recall,FIELDS
    revision=scalar(conn,'SELECT revision FROM engine.worlds WHERE id=%s',(world,))
    keys=('actor','card_id','card_hash','card_location','card_date',
        'runtime_location','region','activation_hash','profile_card_hash','profile_location',
        'scene_id','scene_hash','verified_scene_hash','goal','boundary','concern')
    assert set(keys)==FIELDS
    rows=conn.execute('''
      SELECT x.id,c.source_id,s.content_hash,s.properties->>'Текущая локация',
             s.properties->>'Точка канона',x.location,
             p.region_anchor,a.source_hash,p.source_hash,p.location_evidence,p.scene_source,p.scene_hash,
             ss.content_hash,g.goal,g.boundary,g.current_concern
      FROM engine.actors x
      LEFT JOIN engine.canon_character_state c ON (c.world,c.actor)=(x.world,x.id)
      LEFT JOIN engine.canon_agent_grounding g ON (g.world,g.actor,g.source_id,g.batch)=(c.world,c.actor,c.source_id,c.batch)
      LEFT JOIN engine.canon_source_snapshots s ON (s.batch,s.source_id,s.content_hash)=(c.batch,c.source_id,g.source_hash)
      LEFT JOIN engine.canon_population_activations a ON (a.world,a.actor)=(x.world,x.id)
      LEFT JOIN engine.canon_population_profiles p ON p.source_id=a.source_id AND p.actor_id=x.id AND p.source_hash=a.source_hash
      LEFT JOIN engine.canon_source_snapshots ss ON (ss.batch,ss.source_id,ss.content_hash)=(p.batch,p.scene_source,p.scene_hash)
      WHERE x.world=%s AND x.controller='world' AND x.alive AND x.location LIKE '%%unconfirmed%%'
      ORDER BY x.id
    ''',(world,)).fetchall()
    return build_recall(revision,[dict(zip(keys,r)) for r in rows])
