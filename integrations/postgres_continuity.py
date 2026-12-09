"""Read existing engine evidence without inventing retrospective memories."""
from core.context import ContextError
from core.continuity import continuity_brief
from integrations.postgres_context import scalar


def load_continuity(conn,world,scene_id):
    row=conn.execute('''
      SELECT p.viewer,p.arc,p.revision,p.event_ids,w.revision,p.state
      FROM engine.director_plans p JOIN engine.worlds w ON w.id=p.world
      WHERE p.world=%s AND p.id=%s
    ''',(world,scene_id)).fetchone()
    if not row:
        raise ContextError('Prepared director plan required')
    viewer,arc,revision,event_ids,actual,state=row
    if state!='draft' or revision!=actual or not event_ids:
        raise ContextError('Stale director plan')
    all_events=scalar(conn,'SELECT engine.scene_packet(%s,%s,%s)',(world,viewer,min(event_ids)-1))['events']
    events=[e for e in all_events if e['id'] in event_ids]
    if {e['id'] for e in events}!=set(event_ids):
        raise ContextError('Scene event audience mismatch')
    rows=conn.execute('''
      SELECT a.actor,array_agg(DISTINCT a.event_seq ORDER BY a.event_seq)
      FROM engine.event_audience a
      WHERE a.world=%s AND a.event_seq=ANY(%s) AND a.actor<>%s
      GROUP BY a.actor ORDER BY a.actor
    ''',(world,event_ids,viewer)).fetchall()
    witnesses=[]
    for actor,known in rows:
        presence=scalar(conn,'SELECT engine.director_presence_context(%s,%s)',(world,actor))
        emotional=scalar(conn,'SELECT engine.narrative_emotional_context(%s,%s)',(world,actor))
        history=scalar(conn,'SELECT engine.npc_scene_memory(%s,%s,%s,%s)',(world,actor,[viewer],4))
        witnesses.append({'actor':actor,'known_events':list(known),
                          'presence_memory':presence['memories'],'emotional_state':emotional,
                          'personal_scenes':history})
    pressure=conn.execute('SELECT engine.director_previous_pressure(%s,%s,%s)',(world,viewer,min(event_ids))).fetchone()[0]
    motifs=scalar(conn,'SELECT engine.director_motif_packet(%s,%s,%s,%s)',(world,arc,viewer,event_ids))
    # SQL motif packet only contains motifs whose setup is archived. Fail
    # closed if a required earned motif has no reconstructable prior scene.
    expected=conn.execute("SELECT id FROM engine.director_motifs WHERE world=%s AND arc=%s AND viewer=%s AND state='earned' AND payoff_event=ANY(%s)",(world,arc,viewer,event_ids)).fetchall()
    if {r[0] for r in expected}!={m['id'] for m in motifs}:
        raise ContextError('Earned motif missing archived setup')
    return continuity_brief(scene_id,revision,viewer,events,witnesses,pressure,motifs)


def memory_audit(conn,world):
    """Aggregate only; don't emit private character memory to a console."""
    row=conn.execute('''
      SELECT (SELECT count(*) FROM engine.canon_agent_grounding WHERE world=%s),
             (SELECT count(*) FROM engine.director_presence_memory WHERE world=%s),
             (SELECT count(DISTINCT actor) FROM engine.director_presence_memory WHERE world=%s),
             (SELECT count(*) FROM engine.scene_actor_memory WHERE world=%s),
             (SELECT count(*) FROM engine.psych_profiles WHERE world=%s)
    ''',(world,)*5).fetchone()
    return dict(zip(('grounded_npcs','presence_memories','presence_actors',
                     'captured_personal_scenes','psych_profiles'),row))
