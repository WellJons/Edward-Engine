-- Recurring, explicitly grounded local court appointments. No canonical rows seeded.
CREATE TABLE engine.valden_court_routines (
 world text NOT NULL, faction text NOT NULL, id text NOT NULL,
 actor text NOT NULL, target text NOT NULL, venue text NOT NULL,
 kind text NOT NULL CHECK(kind IN ('visit','report','deliberate','announce')),
 period_minutes integer NOT NULL CHECK(period_minutes BETWEEN 1 AND 10080),
 next_due bigint NOT NULL CHECK(next_due>=0), source_event bigint NOT NULL,
 enabled boolean NOT NULL DEFAULT true,
 PRIMARY KEY(world,id),
 UNIQUE(world,faction,actor,target,kind),
 FOREIGN KEY(world,faction) REFERENCES engine.monarchies(world,faction),
 FOREIGN KEY(world,actor) REFERENCES engine.actors(world,id),
 FOREIGN KEY(world,target) REFERENCES engine.actors(world,id),
 FOREIGN KEY(world,venue) REFERENCES engine.places(world,id),
 FOREIGN KEY(world,source_event) REFERENCES engine.events(world,seq),
 CHECK((kind='deliberate')=(actor=target))
);
ALTER TABLE engine.valden_court_routines ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON engine.valden_court_routines FROM PUBLIC, anon, authenticated;
CREATE INDEX valden_court_routines_due ON engine.valden_court_routines(world,next_due) WHERE enabled;
CREATE FUNCTION engine.valden_court_routine_register(p_world text,p_id text,p_faction text,p_actor text,p_target text,p_kind text,p_period integer,p_delay integer,p_source bigint)
RETURNS boolean LANGUAGE plpgsql SET search_path TO '' AS $register$
DECLARE e engine.events%rowtype; m engine.monarchies%rowtype; t bigint; loc text;
BEGIN
 PERFORM engine.assert_sandbox(p_world);
 IF engine.canon_graph_world(p_world) IS DISTINCT FROM 'chronicles' OR engine.canon_polity_expected_rule(p_world,p_faction) IS DISTINCT FROM 'valden_polity' THEN RAISE EXCEPTION 'valden_routine_scope'; END IF;
 SELECT * INTO STRICT m FROM engine.monarchies WHERE world=p_world AND faction=p_faction;
 SELECT * INTO STRICT e FROM engine.events WHERE world=p_world AND seq=p_source;
 SELECT minute INTO t FROM engine.worlds WHERE id=p_world;
 loc:=e.payload->>'location';
 IF p_kind IS NULL OR p_kind NOT IN ('visit','report','deliberate','announce') OR p_period IS NULL OR p_period NOT BETWEEN 1 AND 10080 OR p_delay IS NULL OR p_delay NOT BETWEEN 1 AND p_period OR e.kind<>'court_routine_recorded' OR e.minute<>t OR e.payload->>'actor' IS DISTINCT FROM p_actor OR e.payload->>'target' IS DISTINCT FROM p_target OR e.payload->>'subject' IS DISTINCT FROM p_faction OR e.payload->>'routine' IS DISTINCT FROM p_kind OR e.payload->>'period' IS DISTINCT FROM p_period::text OR loc IS DISTINCT FROM m.venue
 OR (p_kind='deliberate') IS DISTINCT FROM (p_actor=p_target)
 OR (p_kind='visit' AND p_target IS DISTINCT FROM m.holder)
 OR (p_kind='announce' AND NOT EXISTS(SELECT 1 FROM engine.crown_service_posts WHERE world=p_world AND faction=p_faction AND actor=p_target))
 OR NOT EXISTS(SELECT 1 FROM engine.actors a JOIN engine.actors b ON b.world=a.world AND b.id=p_target WHERE a.world=p_world AND a.id=p_actor AND a.alive AND b.alive AND a.controller='world' AND b.controller='world' AND a.location=loc AND b.location=loc)
 OR NOT EXISTS(SELECT 1 FROM engine.event_audience WHERE world=p_world AND event_seq=p_source AND actor=p_actor AND channel='direct')
 OR NOT EXISTS(SELECT 1 FROM engine.event_audience WHERE world=p_world AND event_seq=p_source AND actor=p_target AND channel='direct')
 OR NOT EXISTS(SELECT 1 FROM engine.affiliations WHERE world=p_world AND faction=p_faction AND actor=p_actor AND status='active')
 THEN RAISE EXCEPTION 'grounded_court_routine_required';END IF;
 INSERT INTO engine.valden_court_routines(world,faction,id,actor,target,venue,kind,period_minutes,next_due,source_event)
 VALUES(p_world,p_faction,p_id,p_actor,p_target,loc,p_kind,p_period,t+p_delay,p_source) ON CONFLICT DO NOTHING;
 IF NOT FOUND THEN RETURN false;END IF;
 UPDATE engine.worlds SET revision=revision+1 WHERE id=p_world;RETURN true;
END $register$;
CREATE FUNCTION engine.valden_court_routine_tick(p_world text,p_now bigint)
RETURNS integer LANGUAGE plpgsql SET search_path TO '' AS $tick$
DECLARE r record; a engine.actors%rowtype; b engine.actors%rowtype; m engine.monarchies%rowtype; d engine.dynastic_transitions%rowtype; prior bigint; ev bigint; learned bigint; score_v integer; n integer:=0;
BEGIN
 PERFORM engine.assert_sandbox(p_world);
 IF p_now<>(SELECT minute FROM engine.worlds WHERE id=p_world) THEN RAISE EXCEPTION 'court_routine_time';END IF;
 IF engine.simulation_pause(p_world) IS NOT NULL OR engine.canon_graph_world(p_world) IS DISTINCT FROM 'chronicles' THEN RETURN 0;END IF;
 FOR r IN SELECT * FROM engine.valden_court_routines WHERE world=p_world AND enabled AND next_due<=p_now ORDER BY next_due,id LOOP
  UPDATE engine.valden_court_routines SET next_due=p_now+r.period_minutes WHERE world=p_world AND id=r.id;
  SELECT * INTO STRICT a FROM engine.actors WHERE world=p_world AND id=r.actor;
  SELECT * INTO STRICT b FROM engine.actors WHERE world=p_world AND id=r.target;
  SELECT * INTO STRICT m FROM engine.monarchies WHERE world=p_world AND faction=r.faction;
  IF NOT a.alive OR a.controller<>'world' OR b.controller<>'world' OR NOT EXISTS(SELECT 1 FROM engine.affiliations WHERE world=p_world AND faction=r.faction AND actor=a.id AND status='active') THEN
   UPDATE engine.valden_court_routines SET enabled=false WHERE world=p_world AND id=r.id;CONTINUE;END IF;
  IF a.location IS DISTINCT FROM r.venue OR b.location IS DISTINCT FROM r.venue OR m.venue IS DISTINCT FROM r.venue OR (r.kind<>'visit' AND NOT b.alive) THEN CONTINUE;END IF;
  -- Registration is the evidence of a recurring local appointment; mere co-location is insufficient.
  IF r.kind='announce' THEN
   IF m.holder IS DISTINCT FROM a.id OR engine.dynasty_governing_actor(p_world,r.faction) IS DISTINCT FROM a.id
   OR NOT EXISTS(SELECT 1 FROM engine.events WHERE world=p_world AND seq=m.last_event AND kind='dynasty_accession_accepted' AND minute<p_now)
   OR NOT EXISTS(SELECT 1 FROM engine.crown_service_posts WHERE world=p_world AND faction=r.faction AND actor=b.id)
   OR NOT EXISTS(SELECT 1 FROM engine.affiliations WHERE world=p_world AND faction=r.faction AND actor=b.id AND status='active')
   OR EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=p_world AND faction=r.faction AND actor=b.id AND accession=m.last_event) THEN CONTINUE;END IF;
   ev:=engine.add_event(p_world,p_now,'crown_accession_notice',jsonb_build_object('actor',a.id,'target',b.id,'subject',r.faction,'holder',m.holder,'lawful_holder',m.lawful_holder,'report','Сообщает о вступлении в должность на установленном приёме.'),ARRAY[a.id,b.id]);
   INSERT INTO engine.event_causes VALUES(p_world,ev,m.last_event,'accession_record'),(p_world,ev,r.source_event,'scheduled_audience') ON CONFLICT DO NOTHING;
   PERFORM engine.crown_receive_notice(p_world,r.faction,b.id,ev,least(1440,greatest(1,r.period_minutes)));
   n:=n+1;CONTINUE;
  END IF;
  SELECT * INTO d FROM engine.dynastic_transitions WHERE world=p_world AND faction=r.faction AND result_event=m.last_event;
  IF NOT FOUND OR m.holder IS NOT NULL OR d.outcome<>'lawful_claim_only' OR d.heir IS NULL OR d.heir IS DISTINCT FROM m.lawful_holder THEN CONTINUE;END IF;
  IF r.kind='visit' THEN
   IF b.alive OR b.id IS DISTINCT FROM d.deceased OR NOT EXISTS(SELECT 1 FROM engine.events WHERE world=p_world AND seq=d.death_event AND payload->>'location'=r.venue)
   OR EXISTS(SELECT 1 FROM engine.events WHERE world=p_world AND kind='dynasty_accession_discovered' AND payload->>'actor'=a.id AND payload->>'accession'=m.last_event::text) THEN CONTINUE;END IF;
   ev:=engine.add_event(p_world,p_now,'dynasty_body_inspection',jsonb_build_object('actor',a.id,'target',b.id,'location',r.venue,'report','Приходит по установленному распорядку и обнаруживает тело.'),ARRAY[a.id]);
   INSERT INTO engine.event_causes VALUES(p_world,ev,r.source_event,'scheduled_visit');
   PERFORM engine.dynasty_accession_step(p_world,r.faction,a.id,ev);n:=n+1;
  ELSIF r.kind='report' THEN
   IF b.id IS DISTINCT FROM m.lawful_holder OR EXISTS(SELECT 1 FROM engine.events WHERE world=p_world AND kind IN ('dynasty_accession_received','dynasty_accession_discovered') AND payload->>'actor'=b.id AND payload->>'accession'=m.last_event::text) THEN CONTINUE;END IF;
   SELECT e.seq INTO prior FROM engine.events e JOIN engine.event_audience v ON (v.world,v.event_seq)=(e.world,e.seq) WHERE e.world=p_world AND e.kind='dynasty_accession_discovered' AND e.payload->>'accession'=m.last_event::text AND e.payload->>'actor'=a.id AND v.actor=a.id AND e.minute<p_now ORDER BY e.seq LIMIT 1;
   IF prior IS NULL THEN CONTINUE;END IF;
   ev:=engine.add_event(p_world,p_now,'dynasty_notice_meeting',jsonb_build_object('actor',b.id,'sender',a.id,'location',r.venue,'report','В установленной встрече сообщает лично обнаруженную смерть.'),ARRAY[a.id,b.id]);
   INSERT INTO engine.event_causes VALUES(p_world,ev,prior,'known_discovery'),(p_world,ev,r.source_event,'scheduled_meeting') ON CONFLICT DO NOTHING;
   PERFORM engine.dynasty_accession_step(p_world,r.faction,b.id,ev);n:=n+1;
  ELSE
   IF a.id IS DISTINCT FROM m.lawful_holder OR NOT EXISTS(SELECT 1 FROM engine.generation_people WHERE world=p_world AND actor=a.id AND stage IN ('adult','elder'))
   OR EXISTS(SELECT 1 FROM engine.events WHERE world=p_world AND kind='dynasty_accession_deferred' AND payload->>'actor'=a.id AND payload->>'accession'=m.last_event::text) THEN CONTINUE;END IF;
   SELECT e.seq INTO learned FROM engine.events e JOIN engine.event_audience v ON (v.world,v.event_seq)=(e.world,e.seq) WHERE e.world=p_world AND e.kind IN ('dynasty_accession_discovered','dynasty_accession_received') AND e.payload->>'accession'=m.last_event::text AND e.payload->>'actor'=a.id AND v.actor=a.id AND e.minute<p_now ORDER BY e.seq LIMIT 1;
   IF learned IS NULL THEN CONTINUE;END IF;
   SELECT i.duty+n0.ambition/2+n0.courage/4-i.independence/2-n0.fatigue/3-35 INTO score_v FROM engine.identity_core i JOIN engine.npc_runtime n0 USING(world,actor) WHERE i.world=p_world AND i.actor=a.id;
   IF score_v IS NULL THEN CONTINUE;END IF; -- incomplete character does not invent a decision
   IF score_v<0 THEN
    ev:=engine.add_event(p_world,p_now,'dynasty_accession_deferred',jsonb_build_object('actor',a.id,'subject',r.faction,'accession',m.last_event,'report','После обдумывания не принимает полномочия; вопрос остаётся открытым.'),ARRAY[a.id]);
    INSERT INTO engine.event_causes VALUES(p_world,ev,learned,'known_loss'),(p_world,ev,r.source_event,'scheduled_deliberation') ON CONFLICT DO NOTHING;
   ELSE
    ev:=engine.add_event(p_world,p_now,'dynasty_accept_duty',jsonb_build_object('actor',a.id,'location',r.venue,'report','После обдумывания принимает обязанности.'),ARRAY[a.id]);
    INSERT INTO engine.event_causes VALUES(p_world,ev,learned,'known_loss'),(p_world,ev,r.source_event,'scheduled_deliberation') ON CONFLICT DO NOTHING;
    PERFORM engine.dynasty_accession_step(p_world,r.faction,a.id,ev);
   END IF;
   n:=n+1;
  END IF;
 END LOOP;
 IF n>0 THEN UPDATE engine.worlds SET revision=revision+1 WHERE id=p_world;END IF;
 RETURN n;
END $tick$;
REVOKE ALL ON FUNCTION engine.valden_court_routine_register(text,text,text,text,text,text,integer,integer,bigint) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION engine.valden_court_routine_tick(text,bigint) FROM PUBLIC,anon,authenticated;
-- Preserve the existing scheduler; attach the new due list and tick at explicit anchors.
DO $install$
DECLARE d text; needle text;
BEGIN
 d:=pg_get_functiondef('engine.world_due_items(text,bigint)'::regprocedure);
 needle:='union all' || chr(10) || 'select ''metaphysical_conditions''';
 IF strpos(d,needle)=0 THEN RAISE EXCEPTION 'world_due_anchor_changed';END IF;
 d:=replace(d,needle,'union all'||chr(10)||'select ''valden_court_routines''::text,next_due from engine.valden_court_routines where world=p_world and enabled'||chr(10)||needle);
 EXECUTE d;
 d:=pg_get_functiondef('engine.step_world(text,text,integer)'::regprocedure);
 needle:='perform engine.crown_recognition_tick(p_world,w.minute);';
 IF strpos(d,needle)=0 THEN RAISE EXCEPTION 'step_world_anchor_changed';END IF;
 d:=replace(d,needle,'perform engine.valden_court_routine_tick(p_world,w.minute); '||needle);
 EXECUTE d;
END $install$;
