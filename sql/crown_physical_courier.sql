-- Physical crown courier. Only a named NPC on an actual journey can deliver.
CREATE TABLE engine.crown_courier_dispatches (
 world text NOT NULL,id text NOT NULL,faction text NOT NULL,accession bigint NOT NULL,
 sender text NOT NULL,courier text NOT NULL,recipient text NOT NULL,route text NOT NULL,destination text NOT NULL,journey text NOT NULL,
 briefing_event bigint NOT NULL,reception_event bigint NOT NULL,departure_event bigint NOT NULL,dispatch_event bigint NOT NULL,
 next_due bigint,expires_minute bigint NOT NULL,status text NOT NULL CHECK(status IN ('traveling','waiting','delivered','failed','superseded')),
 receipt_event bigint,failure_reason text,
 PRIMARY KEY(world,id),UNIQUE(world,journey),
 FOREIGN KEY(world,faction) REFERENCES engine.monarchies(world,faction),
 FOREIGN KEY(world,sender) REFERENCES engine.actors(world,id),
 FOREIGN KEY(world,courier) REFERENCES engine.actors(world,id),
 FOREIGN KEY(world,recipient) REFERENCES engine.actors(world,id),
 FOREIGN KEY(world,route) REFERENCES engine.travel_routes(world,id),
 FOREIGN KEY(world,destination) REFERENCES engine.places(world,id),
 FOREIGN KEY(world,journey) REFERENCES engine.journeys(world,id),
 FOREIGN KEY(world,accession) REFERENCES engine.events(world,seq),
 FOREIGN KEY(world,briefing_event) REFERENCES engine.events(world,seq),
 FOREIGN KEY(world,reception_event) REFERENCES engine.events(world,seq),
 FOREIGN KEY(world,departure_event) REFERENCES engine.events(world,seq),
 FOREIGN KEY(world,dispatch_event) REFERENCES engine.events(world,seq),
 FOREIGN KEY(world,receipt_event) REFERENCES engine.events(world,seq),
 CHECK(sender<>courier AND courier<>recipient AND sender<>recipient),
 CHECK((status IN ('traveling','waiting'))=(next_due IS NOT NULL)),
 CHECK((status='delivered')=(receipt_event IS NOT NULL))
);
ALTER TABLE engine.crown_courier_dispatches ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON engine.crown_courier_dispatches FROM PUBLIC,anon,authenticated;
CREATE INDEX crown_courier_due ON engine.crown_courier_dispatches(world,next_due) WHERE next_due IS NOT NULL;
CREATE UNIQUE INDEX crown_courier_one_active ON engine.crown_courier_dispatches(world,faction,accession,recipient) WHERE status IN ('traveling','waiting','delivered');
CREATE FUNCTION engine.crown_courier_dispatch(p_world text,p_id text,p_faction text,p_sender text,p_courier text,p_recipient text,p_route text,p_brief bigint,p_reception bigint,p_lifetime integer)
RETURNS boolean LANGUAGE plpgsql SET search_path TO '' AS $send$
DECLARE m engine.monarchies%rowtype;a engine.actors%rowtype;b engine.actors%rowtype;r engine.travel_routes%rowtype;e engine.events%rowtype;ap engine.events%rowtype;t bigint;j text;result jsonb;dep bigint;sent bigint;old engine.crown_courier_dispatches%rowtype;
BEGIN
 PERFORM engine.assert_sandbox(p_world);
 SELECT * INTO old FROM engine.crown_courier_dispatches WHERE world=p_world AND id=p_id;
 IF FOUND THEN
  IF (old.faction,old.sender,old.courier,old.recipient,old.route,old.briefing_event,old.reception_event,old.expires_minute) IS DISTINCT FROM (p_faction,p_sender,p_courier,p_recipient,p_route,p_brief,p_reception,(SELECT minute FROM engine.events WHERE world=p_world AND seq=p_brief)+p_lifetime) THEN RAISE EXCEPTION 'courier_request_conflict';END IF;
  RETURN false;
 END IF;
 SELECT * INTO STRICT m FROM engine.monarchies WHERE world=p_world AND faction=p_faction;
 SELECT * INTO STRICT a FROM engine.actors WHERE world=p_world AND id=p_sender;
 SELECT * INTO STRICT b FROM engine.actors WHERE world=p_world AND id=p_courier;
 SELECT * INTO STRICT r FROM engine.travel_routes WHERE world=p_world AND id=p_route;
 SELECT * INTO STRICT e FROM engine.events WHERE world=p_world AND seq=p_brief;
 SELECT * INTO STRICT ap FROM engine.events WHERE world=p_world AND seq=p_reception;
 SELECT minute INTO t FROM engine.worlds WHERE id=p_world;
 IF engine.canon_graph_world(p_world) IS DISTINCT FROM 'chronicles' OR engine.simulation_pause(p_world) IS NOT NULL OR p_lifetime IS NULL OR p_lifetime NOT BETWEEN 60 AND 43200
 OR p_sender=p_courier OR p_courier=p_recipient OR p_sender=p_recipient
 OR m.holder IS DISTINCT FROM p_sender OR engine.dynasty_governing_actor(p_world,p_faction) IS DISTINCT FROM p_sender OR m.lawful_holder IS NULL
 OR NOT a.alive OR NOT b.alive OR a.controller<>'world' OR b.controller<>'world' OR a.location IS DISTINCT FROM r.origin OR b.location IS DISTINCT FROM r.origin
 OR engine.in_active_battle(p_world,p_courier)
 OR NOT EXISTS(SELECT 1 FROM engine.event_audience WHERE world=p_world AND event_seq=m.last_event AND actor=p_sender)
 OR NOT EXISTS(SELECT 1 FROM engine.crown_service_posts WHERE world=p_world AND faction=p_faction AND actor=p_recipient)
 OR NOT EXISTS(SELECT 1 FROM engine.actors x JOIN engine.affiliations f ON (f.world,f.actor)=(x.world,x.id) WHERE x.world=p_world AND x.id=p_recipient AND x.alive AND x.controller='world' AND f.faction=p_faction AND f.status='active')
 OR EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=p_world AND faction=p_faction AND actor=p_recipient AND accession=m.last_event)
 OR EXISTS(SELECT 1 FROM engine.crown_courier_dispatches WHERE world=p_world AND faction=p_faction AND accession=m.last_event AND recipient=p_recipient AND status IN ('traveling','waiting','delivered'))
 OR EXISTS(SELECT 1 FROM engine.journeys WHERE world=p_world AND actor=p_courier AND status IN ('moving','resting','blocked'))
 OR e.kind<>'crown_courier_briefing' OR e.minute<>t OR e.payload->>'actor' IS DISTINCT FROM p_sender OR e.payload->>'target' IS DISTINCT FROM p_courier OR e.payload->>'recipient' IS DISTINCT FROM p_recipient OR e.payload->>'subject' IS DISTINCT FROM p_faction OR e.payload->>'route' IS DISTINCT FROM p_route OR e.payload->>'destination' IS DISTINCT FROM r.destination OR e.payload->>'accession' IS DISTINCT FROM m.last_event::text
 OR NOT EXISTS(SELECT 1 FROM engine.event_causes WHERE world=p_world AND event_seq=p_brief AND cause_seq=m.last_event)
 OR (SELECT count(*) FROM engine.event_audience WHERE world=p_world AND event_seq=p_brief AND actor IN(p_sender,p_courier) AND channel='direct')<>2
 OR ap.kind<>'crown_courier_reception_agreed' OR ap.seq>=e.seq OR ap.payload->>'actor' IS DISTINCT FROM p_recipient OR ap.payload->>'destination' IS DISTINCT FROM r.destination OR ap.payload->>'subject' IS DISTINCT FROM p_faction
 OR (SELECT count(*) FROM engine.event_audience WHERE world=p_world AND event_seq=p_reception AND actor IN(p_sender,p_courier,p_recipient) AND channel='direct')<>3
 OR NOT EXISTS(SELECT 1 FROM engine.event_causes WHERE world=p_world AND event_seq=p_brief AND cause_seq=p_reception)
 THEN RAISE EXCEPTION 'grounded_courier_briefing_required';END IF;
 j:='crown-courier:'||p_id;
 result:=engine.start_journey(p_world,j,p_courier,p_route,'world');
 IF result->>'status'<>'moving' THEN RAISE EXCEPTION 'courier_departure_required';END IF;
 dep:=(result->>'event')::bigint;
 sent:=engine.add_event(p_world,t,'crown_courier_dispatched',jsonb_build_object('actor',p_sender,'target',p_courier,'recipient',p_recipient,'subject',p_faction,'accession',m.last_event,'destination',r.destination,'report','Передаёт гонцу известие о вступлении во власть.'),ARRAY[p_sender,p_courier]);
 INSERT INTO engine.event_causes VALUES(p_world,sent,p_brief,'witnessed_briefing'),(p_world,sent,dep,'actual_departure'),(p_world,sent,m.last_event,'accession_record'),(p_world,sent,p_reception,'agreed_reception') ON CONFLICT DO NOTHING;
 INSERT INTO engine.crown_courier_dispatches(world,id,faction,accession,sender,courier,recipient,route,destination,journey,briefing_event,reception_event,departure_event,dispatch_event,next_due,expires_minute,status)
 VALUES(p_world,p_id,p_faction,m.last_event,p_sender,p_courier,p_recipient,p_route,r.destination,j,p_brief,p_reception,dep,sent,t+60,t+p_lifetime,'traveling');
 UPDATE engine.worlds SET revision=revision+1 WHERE id=p_world;RETURN true;
END $send$;
CREATE FUNCTION engine.crown_courier_tick(p_world text,p_now bigint)
RETURNS integer LANGUAGE plpgsql SET search_path TO '' AS $tick$
DECLARE r engine.crown_courier_dispatches%rowtype;m engine.monarchies%rowtype;j engine.journeys%rowtype;a engine.actors%rowtype;b engine.actors%rowtype;e bigint;st text;why text;n integer:=0;
BEGIN
 PERFORM engine.assert_sandbox(p_world);
 IF p_now<>(SELECT minute FROM engine.worlds WHERE id=p_world) THEN RAISE EXCEPTION 'courier_tick_time';END IF;
 IF engine.simulation_pause(p_world) IS NOT NULL OR engine.canon_graph_world(p_world) IS DISTINCT FROM 'chronicles' THEN RETURN 0;END IF;
 FOR r IN SELECT * FROM engine.crown_courier_dispatches WHERE world=p_world AND status IN ('traveling','waiting') AND next_due<=p_now ORDER BY next_due,id LOOP
  SELECT * INTO STRICT m FROM engine.monarchies WHERE world=p_world AND faction=r.faction;
  SELECT * INTO STRICT j FROM engine.journeys WHERE world=p_world AND id=r.journey;
  SELECT * INTO STRICT a FROM engine.actors WHERE world=p_world AND id=r.courier;
  SELECT * INTO STRICT b FROM engine.actors WHERE world=p_world AND id=r.recipient;
  st:=null;why:=null;e:=null;
  IF m.last_event<>r.accession OR m.holder IS DISTINCT FROM r.sender OR EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=p_world AND faction=r.faction AND actor=r.recipient AND accession=r.accession) THEN st:='superseded';why:='accession_changed_or_already_known';
  ELSIF NOT a.alive OR NOT b.alive OR j.status='abandoned' THEN st:='failed';why:='participant_dead_or_journey_abandoned';
  ELSIF p_now>=r.expires_minute THEN st:='failed';why:='delivery_expired';
  ELSIF j.status='arrived' AND a.location IS DISTINCT FROM r.destination THEN st:='failed';why:='courier_left_destination';
  ELSIF j.status='arrived' AND a.location=r.destination AND b.location=r.destination AND NOT engine.in_active_battle(p_world,a.id) AND NOT engine.in_active_battle(p_world,b.id)
   AND EXISTS(SELECT 1 FROM engine.affiliations WHERE world=p_world AND faction=r.faction AND actor=b.id AND status='active')
   AND EXISTS(SELECT 1 FROM engine.events ev JOIN engine.event_audience v ON (v.world,v.event_seq)=(ev.world,ev.seq) WHERE ev.world=p_world AND ev.seq=j.last_event AND ev.kind='journey_arrived' AND ev.payload->>'actor'=a.id AND ev.payload->>'subject'=r.journey AND v.actor=a.id)
   AND engine.is_causal_ancestor(p_world,r.departure_event,j.last_event) THEN
   e:=engine.add_event(p_world,p_now,'crown_accession_notice',jsonb_build_object('actor',a.id,'target',b.id,'subject',r.faction,'holder',m.holder,'lawful_holder',m.lawful_holder,'dispatch',r.id,'report','Гонец лично доставляет известие в согласованном месте приёма.'),ARRAY[a.id,b.id]);
   INSERT INTO engine.event_causes VALUES(p_world,e,r.accession,'accession_record'),(p_world,e,r.dispatch_event,'carried_notice'),(p_world,e,j.last_event,'actual_arrival'),(p_world,e,r.reception_event,'agreed_reception') ON CONFLICT DO NOTHING;
   UPDATE engine.crown_courier_dispatches SET status='delivered',next_due=null,receipt_event=e WHERE world=p_world AND id=r.id;
   IF NOT engine.crown_receive_notice(p_world,r.faction,b.id,e,60) THEN RAISE EXCEPTION 'courier_recognition_registration_failed';END IF;
   n:=n+1;CONTINUE;
  END IF;
  IF st IS NOT NULL THEN
   UPDATE engine.crown_courier_dispatches SET status=st,next_due=null,failure_reason=why WHERE world=p_world AND id=r.id;
  ELSE
   UPDATE engine.crown_courier_dispatches SET status=CASE WHEN j.status IN ('arrived','blocked') THEN 'waiting' ELSE 'traveling' END,next_due=least(r.expires_minute,p_now+60) WHERE world=p_world AND id=r.id;
  END IF;
  n:=n+1;
 END LOOP;
 IF n>0 THEN UPDATE engine.worlds SET revision=revision+1 WHERE id=p_world;END IF;RETURN n;
END $tick$;
REVOKE ALL ON FUNCTION engine.crown_courier_dispatch(text,text,text,text,text,text,text,bigint,bigint,integer) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION engine.crown_courier_tick(text,bigint) FROM PUBLIC,anon,authenticated;
DO $install$
DECLARE d text;needle text;
BEGIN
 d:=pg_get_functiondef('engine.crown_receive_notice(text,text,text,bigint,integer)'::regprocedure);
 needle:='or not exists(select 1 from engine.event_audience where world=p_world and event_seq=m.last_event and actor=sender)';
 IF strpos(d,needle)=0 THEN RAISE EXCEPTION 'crown_notice_anchor_changed';END IF;
 d:=replace(d,needle,'or not (exists(select 1 from engine.event_audience where world=p_world and event_seq=m.last_event and actor=sender) or exists(select 1 from engine.crown_courier_dispatches cd where cd.world=p_world and cd.faction=p_faction and cd.accession=m.last_event and cd.courier=(e.payload->>''actor'') and cd.recipient=p_actor and cd.status=''delivered'' and cd.receipt_event=p_event and engine.is_causal_ancestor(p_world,cd.dispatch_event,p_event)))');
 EXECUTE d;
 d:=pg_get_functiondef('engine.world_due_items(text,bigint)'::regprocedure);
 needle:='select ''valden_court_routines''';
 IF strpos(d,needle)=0 THEN RAISE EXCEPTION 'world_due_anchor_changed';END IF;
 d:=replace(d,needle,'select ''crown_courier_dispatches''::text,next_due from engine.crown_courier_dispatches where world=p_world and next_due is not null'||chr(10)||'union all'||chr(10)||needle);
 EXECUTE d;
 d:=pg_get_functiondef('engine.step_world(text,text,integer)'::regprocedure);
 needle:='perform engine.valden_court_routine_tick(p_world,w.minute);';
 IF strpos(d,needle)=0 THEN RAISE EXCEPTION 'step_world_anchor_changed';END IF;
 d:=replace(d,needle,needle||' perform engine.crown_courier_tick(p_world,w.minute);');
 EXECUTE d;
END $install$;
