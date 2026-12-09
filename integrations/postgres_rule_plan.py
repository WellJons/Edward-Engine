"""Run a director-authored, source-pinned autonomy plan through existing SQL.

Only a rollback rehearsal is exposed. Resources supplied by the file are
explicitly hypothetical; a task output is not a new canonical fact.
"""
import uuid
from core.context import ContextError
from core.opportunity_rules import discover,ident,integer,string,rebind_after_own_registration
from core.turns import digest
from core.autonomy import verify_tick
from integrations.postgres_context import scalar
from integrations.postgres_canon_opportunities import load_opportunity_brief,register_reviewed_candidate


def resource_map(config):
    if not isinstance(config,dict) or set(config)!={'mode','rules','resources'} or config['mode']!='rollback_only':
        raise ContextError('Explicit rollback-only plan required')
    rows=config['resources']
    if not isinstance(rows,list) or len(rows)>32:
        raise ContextError('Invalid hypothetical resource list')
    resources={}
    for r in rows:
        if not isinstance(r,dict) or set(r)!={'id','zone','capacity'} or not ident(r['id']) or not string(r['zone'],1,160) or not integer(r['capacity'],1,100000) or r['id'] in resources:
            raise ContextError('Invalid hypothetical resource')
        resources[r['id']]=r
    return resources


def rehearse_rules(conn,world,config,minutes):
    if not integer(minutes,1,1440):
        raise ContextError('Invalid technical duration')
    before=None
    handoff=None
    try:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
        conn.execute("SET LOCAL statement_timeout = '120s'")
        conn.execute("SET LOCAL lock_timeout = '5s'")
        before=scalar(conn,'SELECT engine.live_story_status(%s)',(world,))
        if before['world']['mode']!='sandbox' or before['runtime']['status']!='await_player':
            raise ContextError('Unsafe rehearsal checkpoint')
        if isinstance(config,dict) and config.get('mode')=='director_rollback_only':
            from integrations.postgres_director_intake import load_matrix
            from core.director_handoff import approved_config
            # Rebuild the entire scene matrix in this exact transaction.
            handoff=approved_config(load_matrix(conn,world),config)
            config=handoff['config']
        resources=resource_map(config)
        # Never replace or delete an existing agenda. The diagnostic uses
        # an empty ledger and rolls back all inserts, clock ticks and outputs.
        counts=conn.execute('''
          SELECT (SELECT count(*) FROM engine.agenda_opportunities WHERE world=%s),
                 (SELECT count(*) FROM engine.agenda_resources WHERE world=%s),
                 (SELECT count(*) FROM engine.agenda_work WHERE world=%s),
                 (SELECT count(*) FROM engine.agenda_followup_origins WHERE world=%s)
        ''',(world,)*4).fetchone()
        if any(counts):
            raise ContextError('Rehearsal requires empty task/resource ledger')
        if not isinstance(config['rules'],list):
            raise ContextError('Invalid rule list')
        from core.opportunity_rules import validate_rule
        for rule in config['rules']:
            validate_rule(rule)
        actors={r['actor'] for r in config['rules']}
        locations=dict(conn.execute('''
           SELECT a.id,a.location FROM engine.actors a
           JOIN engine.rehearsal_presence p ON (p.world,p.actor,p.zone)=(a.world,a.id,a.location)
           JOIN engine.canon_agent_grounding g ON (g.world,g.actor)=(a.world,a.id)
           WHERE a.world=%s AND a.controller='world' AND a.alive
        ''',(world,)).fetchall())
        briefs={a:load_opportunity_brief(conn,world,a) for a in actors if a in locations}
        bundle=discover(briefs,config['rules'],resources)
        plan=bundle['plan']
        if not plan['matches'] or plan['deferred']:
            # No partial execution of a stale plan.
            return {'accepted':False,'mode':'ROLLBACK_ONLY','matched':len(plan['matches']),
                    'deferred':plan['deferred'],'canonical_write':False,'provider_called':False}
        rules={r['id']:r for r in config['rules']}
        for m in plan['matches']:
            need=m['work']['resource']
            a=m['candidate']['candidate']['spec']['actor']
            if need is not None and resources[need['id']]['zone']!=locations[a]:
                raise ContextError('Resource outside confirmed actor zone')
        rev=before['world']['revision']
        if plan['revision']!=rev:
            raise ContextError('Stale plan')
        request='rule-diag-'+uuid.uuid4().hex
        baseline=scalar(conn,'SELECT coalesce(max(seq),0) FROM engine.events WHERE world=%s',(world,))
        opened=scalar(conn,'SELECT engine.live_story_open_turn(%s,%s,%s,%s)',
            (world,request,rev,'Technical rule-plan rehearsal only; not a canonical action.'))
        if opened.get('status')!='turn_open':
            raise ContextError('Could not open rehearsal')
        locked=conn.execute('SELECT revision FROM engine.worlds WHERE id=%s FOR UPDATE',(world,)).fetchone()
        if not locked or locked[0]!=rev:
            raise ContextError('World changed during rehearsal')
        resource_ids={key:request+'-'+key for key in resources}
        for key,r in resources.items():
            conn.execute('''INSERT INTO engine.agenda_resources(world,id,zone,name,capacity)
                VALUES (%s,%s,%s,%s,%s)''',(world,resource_ids[key],r['zone'],'Hypothetical rehearsal resource',r['capacity']))
        from psycopg.types.json import Jsonb
        registered=[]
        for m in plan['matches']:
            rule=rules[m['rule']]
            actor=rule['actor']
            current=scalar(conn,'SELECT revision FROM engine.worlds WHERE id=%s',(world,))
            if current!=rev+len(registered):
                raise ContextError('Unexpected revision during registration')
            fresh=load_opportunity_brief(conn,world,actor)
            compiled=rebind_after_own_registration(briefs[actor],fresh,m['candidate'])
            # Explicit director attestation from input. Not independent semantic review.
            review={'candidate_hash':compiled['hash'],'accepted':True,'rationale':rule['review_rationale']}
            receipt=register_reviewed_candidate(conn,world,request,compiled,review)
            op=receipt['opportunity']
            work=m['work']
            conn.execute('''INSERT INTO engine.agenda_work_specs(world,opportunity,duration_minutes,output_label)
              VALUES (%s,%s,%s,%s)''',(world,op,work['duration'],'Technical rehearsal: '+work['output']))
            need=work['resource']
            if need is not None:
                conn.execute('''INSERT INTO engine.agenda_resource_needs(world,opportunity,resource,units,wait_cost,max_wait)
                   VALUES (%s,%s,%s,%s,%s,%s)''',(world,op,resource_ids[need['id']],need['units'],need['wait_cost'],need['max_wait']))
            f=work['followup']
            if f is not None:
                conn.execute('''INSERT INTO engine.agenda_followup_templates
                   (world,source_opportunity,id,title,benefits,burden,duration_minutes,output_label)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)''',
                   (world,op,f['id'],f['title'],Jsonb(f['benefits']),Jsonb(f['burden']),f['duration'],'Technical rehearsal: '+f['output']))
            registered.append(op)
        tick=scalar(conn,'SELECT engine.live_story_advance(%s,%s,%s)',(world,request,minutes))
        during=scalar(conn,'SELECT engine.live_story_status(%s)',(world,))
        timing=verify_tick(before['world'],during['world'],minutes,tick)
        rows=conn.execute('''
          SELECT e.kind,count(*),count(*) FILTER(WHERE a.actor IS NOT NULL)
          FROM engine.events e LEFT JOIN engine.event_audience a
            ON (a.world,a.event_seq)=(e.world,e.seq) AND a.actor IN
                (SELECT id FROM engine.actors WHERE world=e.world AND controller='player')
          WHERE e.world=%s AND e.seq>%s AND left(e.kind,7)='agenda_'
          GROUP BY e.kind ORDER BY e.kind
        ''',(world,baseline)).fetchall()
        # Verify the actual causal chain, not just numbers of events.
        missing=scalar(conn,'''SELECT count(*) FROM engine.events e
           WHERE e.world=%s AND e.seq>%s AND left(e.kind,7)='agenda_'
             AND e.kind<>'agenda_observation' AND NOT EXISTS
                (SELECT 1 FROM engine.event_causes c WHERE (c.world,c.event_seq)=(e.world,e.seq))
        ''',(world,baseline))
        missing_followups=scalar(conn,'''SELECT count(*) FROM engine.agenda_followup_origins f
          WHERE f.world=%s AND NOT EXISTS (SELECT 1 FROM engine.event_causes c
            WHERE (c.world,c.event_seq)=(f.world,f.observation_event))''',(world,))
        if missing or missing_followups or any(r[2] for r in rows):
            raise ContextError('Causality or private audience verification failed')
        result={'accepted':True,'mode':'ROLLBACK_CANON_RULE_PLAN','plan_hash':bundle['hash'],
                'registered_tasks':len(registered),'potential_contention':len(plan['potential_contention']),
                'hypothetical_resources':len(resources),'events':{k:n for k,n,_ in rows},
                'no_player_visible_agenda_events':True,'causal_links_verified':True,
                'provider_called':False,'canonical_write':False,'independent_review':False,**timing}
    finally:
        conn.rollback()
    conn.execute('SET TRANSACTION READ ONLY')
    try:
        after=scalar(conn,'SELECT engine.live_story_status(%s)',(world,))
        restored=conn.execute('''
          SELECT (SELECT count(*) FROM engine.agenda_opportunities WHERE world=%s),
                 (SELECT count(*) FROM engine.agenda_resources WHERE world=%s),
                 (SELECT count(*) FROM engine.agenda_work WHERE world=%s),
                 (SELECT count(*) FROM engine.agenda_followup_origins WHERE world=%s)
        ''',(world,)*4).fetchone()
    finally:
        conn.rollback()
    if before!=after or restored!=counts:
        raise ContextError('Checkpoint differs after rollback')
    if handoff is not None:
        result.update({k:v for k,v in handoff.items() if k!='config'})
    return result|{'checkpoint_unchanged':True}
