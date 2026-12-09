-- EXPERIMENT ONLY: explicit discovery, receipt, and adult duty acceptance. Rollback always; not deployment.
-- Baseline: two false direct witnesses at city granularity. Candidate: zero; governing actor NULL.
-- Deliberately incomplete: discovery, notification, and lawful activation still require positive-path integration.
-- Uses the verified 0.25 checkpoint and hypothetical diagnostic actors only.
-- Rollback-only rehearsal. Never run as an actual story turn.
-- Deliberately hypothetical species clock and diagnostic actors.
BEGIN;
CREATE OR REPLACE FUNCTION engine.generation_tick(p_world text, p_now bigint)
 RETURNS integer
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare r record;s engine.generation_species%rowtype;a engine.actors%rowtype;b engine.actors%rowtype;e bigint;aud text[];child_v text;coins_v int;held_v int;heirs text[];x text;share_v int;remain_v int;count_v int:=0;status_v text;loc text;
begin
 perform engine.assert_sandbox(p_world);
 if p_now<>(select minute from engine.worlds where id=p_world) then raise exception 'invalid_generation_time';end if;
 -- Each milestone has its own date; children are not automatically assigned adult social or work roles.
 for r in select g.*,sp.year_minutes,sp.elder_years,sp.lifespan_years,ac.location,ac.alive,ac.controller
 from engine.generation_people g join engine.generation_species sp on (sp.world,sp.id)=(g.world,g.species)
 join engine.actors ac on (ac.world,ac.id)=(g.world,g.actor)
 where g.world=p_world and g.stage<>'dead' and g.next_due<=p_now order by g.next_due,g.actor loop
 if r.controller<>'world' then raise exception 'player_lifecycle_protected';end if;
 if not r.alive then update engine.generation_people set next_due=null where world=p_world and actor=r.actor;continue;end if;
 select coalesce(array_agg(z.id order by z.id),'{}'::text[]) into aud from engine.actors z where z.world=p_world and z.alive and z.location=r.location and (engine.canon_graph_world(p_world) is distinct from 'chronicles' or z.id=r.actor or (r.location not like '%unconfirmed%' and r.location not like 'transit:%' and exists(select 1 from engine.places p where p.world=p_world and p.id=r.location))) and (z.id=r.actor or exists(select 1 from engine.generation_kin k where k.world=p_world and ((k.parent=r.actor and k.child=z.id) or (k.child=r.actor and k.parent=z.id))) or exists(select 1 from engine.social_bonds sb where sb.world=p_world and sb.status='active' and ((sb.a=r.actor and sb.b=z.id) or (sb.b=r.actor and sb.a=z.id))) or exists(select 1 from engine.relationships rel where rel.world=p_world and rel.actor=z.id and rel.other=r.actor));
 if r.stage in ('child','adult') then
 status_v:=case when r.stage='child' then 'adult' else 'elder' end;
 e:=engine.add_event(p_world,p_now,'generation_'||status_v,jsonb_build_object('actor',r.actor,'report',case when status_v='adult' then 'Достиг совершеннолетия' else 'Вступил в пожилой возраст' end),aud);
 update engine.generation_people set stage=status_v,next_due=r.born_minute+r.year_minutes*case when status_v='adult' then r.elder_years else r.lifespan_years end where world=p_world and actor=r.actor;
 if r.birth_event is not null then insert into engine.event_causes values(p_world,e,r.birth_event,'life_milestone');end if;
 if status_v='adult' then perform engine.dynasty_end_regency(p_world,r.actor,e);end if;
 else
 -- Do not silently invalidate ongoing military or political commands: leave such cases for explicit resolution.
 if exists(select 1 from engine.civic_councils c where c.world=p_world and c.leader=r.actor) or exists(select 1 from engine.affiliations f where f.world=p_world and f.actor=r.actor and f.status='active' and f.role='leader' and not exists(select 1 from engine.monarchies m join engine.dynastic_laws l using(world,faction) where m.world=f.world and m.faction=f.faction and m.holder=f.actor)) or exists(select 1 from engine.campaign_commands cc join engine.campaigns cp on (cp.world,cp.id)=(cc.world,cc.campaign) where cc.world=p_world and cc.commander=r.actor and cp.status='active') then
 update engine.generation_people set next_due=p_now+1440 where world=p_world and actor=r.actor;continue;end if;
 e:=engine.add_event(p_world,p_now,'generation_death',jsonb_build_object('actor',r.actor,'report','Умер от старости','location',r.location),case when engine.canon_graph_world(p_world)='chronicles' then '{}'::text[] else array_remove(aud,r.actor) end);
 perform engine.artifact_release_on_death(p_world,r.actor,e);
 if r.birth_event is not null then insert into engine.event_causes values(p_world,e,r.birth_event,'life_milestone');end if;
 select coalesce((select coins from engine.npc_runtime where world=p_world and actor=r.actor),0) into coins_v;
 select coalesce(array_agg(k.child order by k.child),'{}'::text[]) into heirs from engine.generation_kin k join engine.actors z on (z.world,z.id)=(k.world,k.child) where k.world=p_world and k.parent=r.actor and z.alive and z.controller='world';
 held_v:=coins_v;
 if cardinality(heirs)>0 then held_v:=0;end if;
 insert into engine.generation_estates values(p_world,r.actor,e,coins_v,held_v);
 if cardinality(heirs)>0 then
 share_v:=coins_v/cardinality(heirs);remain_v:=coins_v%cardinality(heirs);
 foreach x in array heirs loop
 insert into engine.generation_inheritance(world,deceased,heir,coins) values(p_world,r.actor,x,share_v+case when remain_v>0 then 1 else 0 end);
 remain_v:=greatest(0,remain_v-1);
 end loop;end if;
 update engine.npc_runtime set coins=0 where world=p_world and actor=r.actor;
 update engine.actors set alive=false where world=p_world and id=r.actor;
 update engine.generation_people set stage='dead',next_due=null,death_event=e where world=p_world and actor=r.actor;
 update engine.affiliations set status='left' where world=p_world and actor=r.actor and status='active';
 perform engine.dynasty_on_death(p_world,r.actor,e);
 perform engine.noble_house_on_death(p_world,r.actor,e);
 update engine.dynastic_regencies set status='ended',end_event=e where world=p_world and regent=r.actor and status='active';
 end if;
 count_v:=count_v+1;
 end loop;
 for r in select * from engine.generation_family_plans where world=p_world and status in ('considering','expected') and next_due<=p_now order by next_due,id loop
 select * into strict a from engine.actors where world=p_world and id=r.parent_a;
 select * into strict b from engine.actors where world=p_world and id=r.parent_b;
 select * into strict s from engine.generation_species where world=p_world and id=r.species;
 if a.controller<>'world' or b.controller<>'world' then raise exception 'player_family_choice_protected';end if;
 if r.status='considering' then
 if not a.alive or not b.alive or a.location<>b.location or not exists(select 1 from engine.social_bonds z where z.world=p_world and z.id=r.bond and z.a=r.parent_a and z.b=r.parent_b and z.kind='romance' and z.status='active') or (select count(*) from engine.generation_people g where g.world=p_world and g.actor in(r.parent_a,r.parent_b) and g.stage='adult')<>2 then
 update engine.generation_family_plans set status='cancelled' where world=p_world and id=r.id;continue;end if;
 status_v:=case when r.willingness_a>=70 and r.willingness_b>=70 then 'expected' else 'declined' end;
 e:=engine.add_event(p_world,p_now,'generation_family_decision',jsonb_build_object('actor',r.parent_a,'target',r.parent_b,'report',case when status_v='expected' then 'Оба самостоятельно согласились завести ребёнка' else 'Совместного согласия на ребёнка нет' end),array[r.parent_a,r.parent_b]);
 insert into engine.event_causes select p_world,e,z.established_event,'existing_bond' from engine.social_bonds z where z.world=p_world and z.id=r.bond;
 update engine.generation_family_plans set status=status_v,decision_event=e,next_due=p_now+s.birth_delay where world=p_world and id=r.id;
 else
 if not a.alive and not b.alive then update engine.generation_family_plans set status='cancelled' where world=p_world and id=r.id;continue;end if;
 loc:=case when a.alive then a.location else b.location end;
 child_v:='child:'||r.id;
 insert into engine.actors(world,id,name,controller,location) values(p_world,child_v,r.child_name,'world',loc);
 perform engine.generation_register(p_world,child_v,r.species,p_now);
 select array_agg(z.id order by z.id) into aud from engine.actors z where z.world=p_world and z.alive and z.location=loc and z.id in(r.parent_a,r.parent_b);
 e:=engine.add_event(p_world,p_now,'generation_birth',jsonb_build_object('actor',child_v,'report','Родился ребёнок: '||r.child_name),aud);
 insert into engine.event_causes values(p_world,e,r.decision_event,'family_decision');
 update engine.generation_people set birth_event=e where world=p_world and actor=child_v;
 insert into engine.generation_kin values(p_world,r.parent_a,child_v,e),(p_world,r.parent_b,child_v,e);
 update engine.generation_family_plans set status='born',birth_event=e,child=child_v where world=p_world and id=r.id;
 end if;
 count_v:=count_v+1;
 end loop;
 if count_v>0 then update engine.worlds set revision=revision+1 where id=p_world;end if;
 perform engine.family_loss_tick(p_world,p_now);return count_v;
end $function$
;
CREATE OR REPLACE FUNCTION engine.dynasty_governing_actor(p_world text, p_faction text)
 RETURNS text
 LANGUAGE sql
 STABLE
 SET search_path TO ''
AS $function$
 select case when engine.canon_graph_world(p_world)='chronicles' and exists(select 1 from engine.dynastic_transitions dt where dt.world=m.world and dt.faction=m.faction and dt.result_event=m.last_event and dt.new_holder=m.holder and dt.prior_holder is distinct from dt.new_holder) and not exists(select 1 from engine.events e join engine.event_audience v on (v.world,v.event_seq)=(e.world,e.seq) where e.world=m.world and e.kind='dynasty_accession_accepted' and e.payload->>'subject'=m.faction and e.payload->>'accession'=m.last_event::text and e.payload->>'actor'=m.holder and v.actor=m.holder and engine.is_causal_ancestor(m.world,m.last_event,e.seq)) then null when exists(select 1 from engine.regency_handovers h join engine.actors b on (b.world,b.id)=(h.world,h.regent) where h.world=m.world and h.faction=m.faction and h.accession=m.last_event and h.status in ('awaiting_notice','awaiting_profile','contested') and b.alive) then null when a.alive and coalesce(g.stage,'adult') in ('adult','elder') then m.holder
 when a.alive and g.stage='child' then (select r.regent from engine.dynastic_regencies r join engine.actors b on (b.world,b.id)=(r.world,r.regent) join engine.generation_people p on (p.world,p.actor)=(r.world,r.regent) join engine.affiliations f on (f.world,f.actor,f.faction)=(r.world,r.regent,r.faction) where r.world=m.world and r.faction=m.faction and r.accession=m.last_event and r.status='active' and b.alive and p.stage in ('adult','elder') and f.status='active') end
 from engine.monarchies m left join engine.actors a on (a.world,a.id)=(m.world,m.holder) left join engine.generation_people g on (g.world,g.actor)=(m.world,m.holder)
 where m.world=p_world and m.faction=p_faction
$function$
;

-- Explicit director-observed discovery, communicated receipt and adult accession.
-- Generic add_event is trusted internal infrastructure, not an NPC capability.
CREATE FUNCTION engine.dynasty_accession_step(p_world text,p_faction text,p_actor text,p_source bigint)
RETURNS bigint LANGUAGE plpgsql SET search_path TO '' AS $step$
DECLARE m engine.monarchies%rowtype; d engine.dynastic_transitions%rowtype; s engine.events%rowtype;
 a engine.actors%rowtype; dead engine.events%rowtype; t bigint; e bigint; kind_v text; prior bigint;
BEGIN
 PERFORM engine.assert_sandbox(p_world);
 SELECT * INTO STRICT m FROM engine.monarchies WHERE world=p_world AND faction=p_faction;
 SELECT * INTO STRICT d FROM engine.dynastic_transitions WHERE world=p_world AND faction=p_faction AND result_event=m.last_event;
 SELECT * INTO STRICT s FROM engine.events WHERE world=p_world AND seq=p_source;
 SELECT * INTO STRICT dead FROM engine.events WHERE world=p_world AND seq=d.death_event;
 SELECT * INTO STRICT a FROM engine.actors WHERE world=p_world AND id=p_actor;
 SELECT minute INTO t FROM engine.worlds WHERE id=p_world;
 IF d.heir IS NULL OR d.heir IS DISTINCT FROM m.holder OR m.holder IS DISTINCT FROM m.lawful_holder OR d.prior_holder IS NOT DISTINCT FROM d.new_holder OR NOT a.alive OR a.controller<>'world' OR s.minute<>t OR s.payload->>'actor' IS DISTINCT FROM p_actor OR NOT EXISTS(SELECT 1 FROM engine.event_audience WHERE world=p_world AND event_seq=p_source AND actor=p_actor AND channel='direct') THEN RAISE EXCEPTION 'accession_step_requires_grounded_actor'; END IF;
 IF s.kind='dynasty_body_inspection' THEN
  IF s.payload->>'target' IS DISTINCT FROM d.deceased OR s.payload->>'location' IS DISTINCT FROM a.location OR a.location IS DISTINCT FROM dead.payload->>'location' OR NOT EXISTS(SELECT 1 FROM engine.places WHERE world=p_world AND id=a.location) THEN RAISE EXCEPTION 'body_inspection_required';END IF;
  kind_v:='dynasty_accession_discovered';prior:=d.death_event;
 ELSIF s.kind='dynasty_notice_meeting' THEN
  IF p_actor IS DISTINCT FROM m.holder OR s.payload->>'location' IS DISTINCT FROM a.location THEN RAISE EXCEPTION 'heir_meeting_required';END IF;
  SELECT e0.seq INTO prior FROM engine.events e0 JOIN engine.actors b ON b.world=e0.world AND b.id=e0.payload->>'actor' WHERE e0.world=p_world AND e0.kind='dynasty_accession_discovered' AND e0.payload->>'subject'=p_faction AND e0.payload->>'accession'=m.last_event::text AND e0.payload->>'actor'=s.payload->>'sender' AND b.alive AND b.id<>a.id AND b.location=a.location AND e0.seq<p_source AND EXISTS(SELECT 1 FROM engine.event_audience v WHERE v.world=p_world AND v.event_seq=p_source AND v.actor=b.id AND v.channel='direct') ORDER BY e0.seq LIMIT 1;
  IF prior IS NULL THEN RAISE EXCEPTION 'informed_sender_required';END IF;
  kind_v:='dynasty_accession_received';
 ELSIF s.kind='dynasty_accept_duty' THEN
  IF p_actor IS DISTINCT FROM m.holder OR a.location IS DISTINCT FROM m.venue OR s.payload->>'location' IS DISTINCT FROM a.location OR NOT EXISTS(SELECT 1 FROM engine.generation_people WHERE world=p_world AND actor=p_actor AND stage IN ('adult','elder')) THEN RAISE EXCEPTION 'adult_heir_at_court_required';END IF;
  SELECT e0.seq INTO prior FROM engine.events e0 JOIN engine.event_audience v ON (v.world,v.event_seq)=(e0.world,e0.seq) WHERE e0.world=p_world AND e0.kind IN ('dynasty_accession_received','dynasty_accession_discovered') AND e0.payload->>'subject'=p_faction AND e0.payload->>'accession'=m.last_event::text AND v.actor=p_actor AND e0.seq<p_source ORDER BY e0.seq LIMIT 1;
  IF prior IS NULL THEN RAISE EXCEPTION 'accession_knowledge_required';END IF;
  kind_v:='dynasty_accession_accepted';
 ELSE RAISE EXCEPTION 'unsupported_accession_step';END IF;
 SELECT e0.seq INTO e FROM engine.events e0 WHERE e0.world=p_world AND e0.kind=kind_v AND e0.payload->>'actor'=p_actor AND e0.payload->>'subject'=p_faction AND e0.payload->>'accession'=m.last_event::text;
 IF FOUND THEN RETURN e;END IF;
 e:=engine.add_event(p_world,t,kind_v,jsonb_build_object('actor',p_actor,'subject',p_faction,'accession',m.last_event,'person',d.deceased,'location',a.location),ARRAY[p_actor]);
 INSERT INTO engine.event_causes VALUES(p_world,e,p_source,'explicit_action'),(p_world,e,prior,'known_evidence'),(p_world,e,m.last_event,'dynastic_entitlement') ON CONFLICT DO NOTHING;
 UPDATE engine.worlds SET revision=revision+1 WHERE id=p_world;
 RETURN e;
END $step$;
REVOKE ALL ON FUNCTION engine.dynasty_accession_step(text,text,text,bigint) FROM PUBLIC;

CREATE OR REPLACE FUNCTION engine.crown_receive_notice(p_world text, p_faction text, p_actor text, p_event bigint, p_delay integer)
 RETURNS boolean
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare m engine.monarchies%rowtype;e engine.events%rowtype;t bigint;sender text;
begin
 perform engine.assert_sandbox(p_world);
 select * into strict m from engine.monarchies where world=p_world and faction=p_faction;
 select * into strict e from engine.events where world=p_world and seq=p_event;
 select minute into t from engine.worlds where id=p_world;sender:=e.payload->>'actor';
 if m.holder is null or m.lawful_holder is null or p_delay not between 1 and 1440 or e.kind<>'crown_accession_notice' or e.minute<>t or e.payload->>'subject' is distinct from p_faction or e.payload->>'holder' is distinct from m.holder or e.payload->>'lawful_holder' is distinct from m.lawful_holder or e.payload->>'target' is distinct from p_actor
 or not exists(select 1 from engine.event_causes where world=p_world and event_seq=p_event and cause_seq=m.last_event)
 or not (exists(select 1 from engine.event_audience where world=p_world and event_seq=m.last_event and actor=sender) or exists(select 1 from engine.events acc join engine.event_audience v on (v.world,v.event_seq)=(acc.world,acc.seq) join engine.event_causes c on c.world=acc.world and c.cause_seq=acc.seq where acc.world=p_world and acc.kind='dynasty_accession_accepted' and acc.payload->>'subject'=p_faction and acc.payload->>'accession'=m.last_event::text and acc.payload->>'actor'=sender and v.actor=sender and c.event_seq=p_event and engine.is_causal_ancestor(p_world,m.last_event,acc.seq)))
 or (select count(distinct actor) from engine.event_audience where world=p_world and event_seq=p_event and actor in(sender,p_actor) and channel='direct')<>2
 or not exists(select 1 from engine.actors a join engine.actors b on b.world=a.world and b.id=sender where a.world=p_world and a.id=p_actor and a.alive and b.alive and a.controller='world' and a.location=b.location and a.location not like 'transit:%' and a.location not like '%unconfirmed%') then raise exception 'witnessed_accession_notice_required';end if;
 insert into engine.crown_recognition(world,faction,actor,accession,holder,lawful_holder,notice_event,due_minute,status)
 values(p_world,p_faction,p_actor,m.last_event,m.holder,m.lawful_holder,p_event,t+p_delay,'pending') on conflict do nothing;
 if not found then return false;end if;
 update engine.worlds set revision=revision+1 where id=p_world;
 return true;
end $function$
;
DO $$
DECLARE w text:='rehearsal_live294'; req text:='dynasty-026-diag'; k text:='diag026-king'; son text:='diag026-son'; daughter text:='diag026-daughter'; a text; ev bigint; kin bigint; death_v bigint; result_v bigint; result jsonb; inspection bigint; discovery bigint; meeting bigint; receipt bigint; duty bigint; accepted bigint; skeptic text:='diag026-skeptic'; officer text:='diag026-officer'; silent_v text:='diag026-silent'; notice bigint;
BEGIN
IF (SELECT revision FROM engine.worlds WHERE id=w)<>112 OR engine.live_story_status(w)->'runtime'->>'status'<>'await_player' THEN RAISE EXCEPTION 'checkpoint changed'; END IF;
IF EXISTS(SELECT 1 FROM engine.monarchies WHERE world=w AND faction='valden') THEN RAISE EXCEPTION 'existing monarchy'; END IF;
IF engine.live_story_open_turn(w,req,112,'Technical hypothetical succession test; not a canonical action.')->>'status'<>'turn_open' THEN RAISE EXCEPTION 'open failed'; END IF;
FOREACH a IN ARRAY ARRAY[k,son,daughter,skeptic,officer,silent_v] LOOP
PERFORM engine.generate_npc(w,a,'Hypothetical diagnostic '||a,'aster');
INSERT INTO engine.affiliations VALUES(w,a,'valden',CASE WHEN a=k THEN 'leader' ELSE 'member' END,70,'active');
END LOOP;
INSERT INTO engine.generation_species(world,id,year_minutes,adult_years,elder_years,lifespan_years,birth_delay)
VALUES(w,'diag026-species',1440,18,60,80,400);
PERFORM engine.generation_register(w,k,'diag026-species',-115199);
PERFORM engine.generation_register(w,son,'diag026-species',-50400);
PERFORM engine.generation_register(w,daughter,'diag026-species',-43200);
ev:=engine.add_event(w,0,'monarchy_established',jsonb_build_object('actor',k,'subject','valden','title','Technical crown','duel_recognized',false),ARRAY[k]);
IF NOT engine.monarchy_register(w,'valden',k,'Technical crown',false,ev) THEN RAISE EXCEPTION 'register failed';END IF;

PERFORM engine.finalize_npc(w,skeptic,'{"apparent_name":"Diagnostic skeptic","appearance":"A thin elderly clerk with ink stains on his cuffs","voice":"Drawn-out dry sentences ending with a question","manner":"Squares loose papers before answering","visible_role":"Estate noble"}'::jsonb,jsonb_set('{"history":"Hypothetical fixture, never a canonical individual.","motivation":"Preserve the dead ruler''s written promises","fear":"Public invalidation of the old oath","moral_boundary":"Will not falsify a recorded promise.","contradiction":"Values law but mistrusts its living interpreters","skills_and_limits":"Cannot muster troops; delay costs him patrons","relationships":"Temporary court membership for testing only.","secret_context":"No canonical secret.","distinctiveness":{"core_drive":"Preserve the dead ruler''s written promises","conflict_method":"Delays decisions by asking for sealed records","speech_rhythm":"Drawn-out dry sentences ending in a question","visual_signature":"Ink-stained cuffs and carefully squared papers","contradiction":"Values law but mistrusts its living interpreters","offstage_life":"Repairs broken book bindings after office hours","limits_and_cost":"Cannot muster troops; delay costs him patrons"}}'::jsonb,'{distinctiveness,contrasts}',(SELECT jsonb_build_array(jsonb_build_object('peer',actor,'differences',jsonb_build_array(jsonb_build_object('dimension','speech_rhythm','own_pattern','Drawn-out dry sentences ending in a question','peer_pattern',voice),jsonb_build_object('dimension','conflict_method','own_pattern','Delays decisions by asking for sealed records','peer_pattern',voice)))) FROM engine.canon_agent_grounding WHERE world=w AND actor='dalen_khar')));
PERFORM engine.seal_identity(w,skeptic,'{"inner_need":"Continuity of promises","fear_loss":"Public invalidation of the old oath","contradiction":"Values law but mistrusts its living interpreters","signature":"Ink-stained cuffs and carefully squared papers","calm_cue":"Squares loose papers before answering","pressure_cue":"Counts dates under his breath","warm_cue":"Offers repaired books","aftermath_cue":"Closes the ledger and sits alone","redline":"keep_oath"}'::jsonb);
PERFORM engine.finalize_npc(w,officer,'{"apparent_name":"Diagnostic officer","appearance":"Broad-shouldered middle-aged estate steward with a bright sash","voice":"Short emphatic statements, repeats the requested action","manner":"Uses fingers to count commitments","visible_role":"Estate noble"}'::jsonb,jsonb_set('{"history":"Hypothetical fixture, never a canonical individual.","motivation":"Keep tenants fed by securing stable contracts","fear":"Families losing their winter provisions","moral_boundary":"Will not falsify a recorded promise.","contradiction":"Dislikes ceremony but depends on royal protection","skills_and_limits":"Own authority limited to household contracts","relationships":"Temporary court membership for testing only.","secret_context":"No canonical secret.","distinctiveness":{"core_drive":"Keep tenants fed by securing stable contracts","conflict_method":"Offers specific concessions and insists on deadlines","speech_rhythm":"Short emphatic statements with repeated action","visual_signature":"Bright sash and fingers counting commitments","contradiction":"Dislikes ceremony but depends on royal protection","offstage_life":"Organizes seasonal seed exchanges for tenants","limits_and_cost":"Own authority limited to household contracts"}}'::jsonb,'{distinctiveness,contrasts}',(SELECT jsonb_build_array(jsonb_build_object('peer',actor,'differences',jsonb_build_array(jsonb_build_object('dimension','speech_rhythm','own_pattern','Short emphatic statements with repeated action','peer_pattern',voice),jsonb_build_object('dimension','conflict_method','own_pattern','Offers specific concessions and insists on deadlines','peer_pattern',voice)))) FROM engine.canon_agent_grounding WHERE world=w AND actor='dalen_khar')));
PERFORM engine.seal_identity(w,officer,'{"inner_need":"Reliable public responsibility","fear_loss":"Families losing their winter provisions","contradiction":"Dislikes ceremony but depends on royal protection","signature":"Bright sash and fingers counting commitments","calm_cue":"Uses fingers to count commitments","pressure_cue":"Asks for the exact deadline","warm_cue":"Remembers a tenant''s meal","aftermath_cue":"Recounts promised deliveries","redline":"keep_oath"}'::jsonb);
PERFORM engine.finalize_npc(w,silent_v,'{"apparent_name":"Diagnostic silent_v","appearance":"Young aristocrat in travel-worn boots with a brass compass","voice":"Soft speech punctuated by long silences and corrections","manner":"Checks the direction of wind through a window","visible_role":"Estate noble"}'::jsonb,jsonb_set('{"history":"Hypothetical fixture, never a canonical individual.","motivation":"Protect an inherited route used by traveling relatives","fear":"Being cut off from the distant family estate","moral_boundary":"Will not falsify a recorded promise.","contradiction":"Craves solitude while depending on family alliances","skills_and_limits":"Lacks current news and has limited local influence","relationships":"Temporary court membership for testing only.","secret_context":"No canonical secret.","distinctiveness":{"core_drive":"Protect an inherited route used by traveling relatives","conflict_method":"Leaves hostile conversations rather than giving assent","speech_rhythm":"Soft clauses divided by long reflective pauses","visual_signature":"Travel-worn boots and a worn brass compass","contradiction":"Craves solitude while depending on family alliances","offstage_life":"Maps river crossings in the early morning","limits_and_cost":"Lacks current news and has limited local influence"}}'::jsonb,'{distinctiveness,contrasts}',(SELECT jsonb_build_array(jsonb_build_object('peer',actor,'differences',jsonb_build_array(jsonb_build_object('dimension','speech_rhythm','own_pattern','Soft clauses divided by long reflective pauses','peer_pattern',voice),jsonb_build_object('dimension','conflict_method','own_pattern','Leaves hostile conversations rather than giving assent','peer_pattern',voice)))) FROM engine.canon_agent_grounding WHERE world=w AND actor='dalen_khar')));
PERFORM engine.seal_identity(w,silent_v,'{"inner_need":"Freedom of movement","fear_loss":"Being cut off from the distant family estate","contradiction":"Craves solitude while depending on family alliances","signature":"Travel-worn boots and a worn brass compass","calm_cue":"Checks the direction of wind through a window","pressure_cue":"Steps away from the table","warm_cue":"Shares spare travel supplies","aftermath_cue":"Draws a route on scrap paper","redline":"keep_oath"}'::jsonb);
FOREACH a IN ARRAY ARRAY[skeptic,officer,silent_v] LOOP
 ev:=engine.add_event(w,0,'crown_service_record',jsonb_build_object('actor',a,'target',k,'subject','valden','role','noble','troops',0),ARRAY[a]);
 IF NOT engine.crown_register_post(w,'valden',a,'noble',k,0,ev) THEN RAISE EXCEPTION 'service registration failed';END IF;
 UPDATE engine.identity_core SET duty=CASE WHEN a=officer THEN 100 ELSE 0 END,prudence=0 WHERE world=w AND actor=a;
 UPDATE engine.npc_runtime SET ambition=0 WHERE world=w AND actor=a;
 INSERT INTO engine.relationships(world,actor,other,state) VALUES(w,a,k,jsonb_build_object('trust',CASE WHEN a=officer THEN 0 ELSE 100 END)),(w,a,son,jsonb_build_object('trust',CASE WHEN a=officer THEN 100 ELSE 0 END)) ON CONFLICT(world,actor,other) DO UPDATE SET state=excluded.state;
END LOOP;
ev:=engine.add_event(w,0,'dynasty_law_record',jsonb_build_object('actor',k,'subject','valden','rule','male_preference_recognized','regent',NULL),ARRAY[k]);
IF NOT engine.dynasty_register_law(w,'valden','male_preference_recognized',NULL,ev) THEN RAISE EXCEPTION 'law failed';END IF;
FOREACH a IN ARRAY ARRAY[son,daughter] LOOP
kin:=engine.add_event(w,0,'technical_kinship_record',jsonb_build_object('actor',k,'target',a,'scope','hypothetical_only'),ARRAY[k,a]);
INSERT INTO engine.generation_kin VALUES(w,k,a,kin);
ev:=engine.add_event(w,0,'dynasty_descent_record',jsonb_build_object('actor',k,'target',a,'subject','valden','status','recognized','succession_class',CASE WHEN a=son THEN 'son' ELSE 'daughter' END),ARRAY[k,a]);
INSERT INTO engine.event_causes VALUES(w,ev,kin,'documented_kinship');
IF NOT engine.dynasty_register_descent(w,'valden',k,a,'recognized',ev) THEN RAISE EXCEPTION 'descent failed';END IF;
END LOOP;
IF NOT EXISTS(SELECT 1 FROM engine.dynasty_heir_choice(w,'valden',k,'male_preference_recognized') x WHERE x.heir=son AND x.ties=1 AND NOT x.unresolved) THEN RAISE EXCEPTION 'heir failed';END IF;
-- Known kin without a documented dynastic classification must block automatic selection.
BEGIN
DELETE FROM engine.dynastic_descent WHERE world=w AND faction='valden' AND parent=k AND child=daughter;
IF NOT EXISTS(SELECT 1 FROM engine.dynasty_heir_choice(w,'valden',k,'male_preference_recognized') x WHERE x.unresolved) THEN RAISE EXCEPTION 'incomplete descent treated as certain';END IF;
RAISE EXCEPTION 'diagnostic_subtransaction_rollback';
EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'diagnostic_subtransaction_rollback' THEN RAISE;END IF;
END;
-- The canonical succession law must not be changed to a generic eldest rule.
BEGIN
UPDATE engine.dynastic_laws SET rule='eldest_recognized' WHERE world=w AND faction='valden';
RAISE EXCEPTION 'incompatible law accepted';
EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'valden_male_preference_required' THEN RAISE;END IF;
END;
result:=engine.live_story_advance(w,req,1);
IF (result->>'minute')::bigint<>1 THEN RAISE EXCEPTION 'clock failed';END IF;
SELECT death_event INTO STRICT death_v FROM engine.generation_people WHERE world=w AND actor=k AND stage='dead';
SELECT last_event INTO STRICT result_v FROM engine.monarchies WHERE world=w AND faction='valden' AND holder=son AND lawful_holder=son;
IF EXISTS(SELECT 1 FROM engine.event_audience WHERE world=w AND event_seq IN(death_v,result_v) AND actor IN(son,daughter)) THEN RAISE EXCEPTION 'city-level presence leaked death or succession';END IF;
IF engine.dynasty_governing_actor(w,'valden') IS NOT NULL THEN RAISE EXCEPTION 'unnotified heir gained command';END IF;
IF NOT engine.is_causal_ancestor(w,death_v,result_v) THEN RAISE EXCEPTION 'causality missing';END IF;
IF NOT EXISTS(SELECT 1 FROM engine.actors WHERE world=w AND id=daughter AND alive) THEN RAISE EXCEPTION 'daughter invalidated';END IF;
IF EXISTS(SELECT 1 FROM engine.event_audience WHERE world=w AND event_seq IN(death_v,result_v) AND actor='ed') THEN RAISE EXCEPTION 'knowledge leaked';END IF;
IF engine.dynasty_on_death(w,k,death_v)<>0 THEN RAISE EXCEPTION 'duplicate succession';END IF;
-- A decision without prior knowledge must fail.
duty:=engine.add_event(w,1,'dynasty_accept_duty',jsonb_build_object('actor',son,'location','aster'),ARRAY[son]);
BEGIN
 PERFORM engine.dynasty_accession_step(w,'valden',son,duty);
 RAISE EXCEPTION 'uninformed acceptance allowed';
EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'accession_knowledge_required' THEN RAISE;END IF;END;
inspection:=engine.add_event(w,1,'dynasty_body_inspection',jsonb_build_object('actor',daughter,'target',k,'location','aster'),ARRAY[daughter]);
discovery:=engine.dynasty_accession_step(w,'valden',daughter,inspection);
IF engine.dynasty_governing_actor(w,'valden') IS NOT NULL THEN RAISE EXCEPTION 'discovery activated heir';END IF;
meeting:=engine.add_event(w,1,'dynasty_notice_meeting',jsonb_build_object('actor',son,'sender',daughter,'location','aster'),ARRAY[son,daughter]);
receipt:=engine.dynasty_accession_step(w,'valden',son,meeting);
IF engine.dynasty_governing_actor(w,'valden') IS NOT NULL THEN RAISE EXCEPTION 'receipt activated heir';END IF;
duty:=engine.add_event(w,1,'dynasty_accept_duty',jsonb_build_object('actor',son,'location','aster'),ARRAY[son]);
accepted:=engine.dynasty_accession_step(w,'valden',son,duty);
IF engine.dynasty_governing_actor(w,'valden') IS DISTINCT FROM son OR engine.diplomatic_ruler(w,'valden') IS DISTINCT FROM son THEN RAISE EXCEPTION 'valid adult activation failed';END IF;
IF NOT engine.is_causal_ancestor(w,death_v,accepted) OR NOT engine.is_causal_ancestor(w,receipt,accepted) OR NOT engine.is_causal_ancestor(w,discovery,accepted) THEN RAISE EXCEPTION 'accession chain missing';END IF;
IF engine.dynasty_accession_step(w,'valden',son,duty)<>accepted THEN RAISE EXCEPTION 'activation replay duplicated';END IF;
IF EXISTS(SELECT 1 FROM engine.event_audience WHERE world=w AND event_seq IN(discovery,receipt,accepted) AND actor='ed') THEN RAISE EXCEPTION 'player knowledge leak';END IF;
FOREACH a IN ARRAY ARRAY[skeptic,officer] LOOP
 notice:=engine.add_event(w,1,'crown_accession_notice',jsonb_build_object('actor',son,'target',a,'subject','valden','holder',son,'lawful_holder',son),ARRAY[son,a]);
 INSERT INTO engine.event_causes VALUES(w,notice,result_v,'accession_record'),(w,notice,accepted,'accepted_duty');
 IF NOT engine.crown_receive_notice(w,'valden',a,notice,1) THEN RAISE EXCEPTION 'receipt rejected';END IF;
END LOOP;
IF EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=w AND faction='valden' AND actor=silent_v) THEN RAISE EXCEPTION 'unnotified official recognized';END IF;
IF EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=w AND faction='valden' AND status<>'pending') THEN RAISE EXCEPTION 'instant recognition';END IF;
result:=engine.step_world(w,'diag026-court-second',1);
IF (result->>'minute')::bigint<>2 THEN RAISE EXCEPTION 'second tick failed: %',result;END IF;
IF NOT EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=w AND faction='valden' AND actor=officer AND status='recognized') OR NOT EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=w AND faction='valden' AND actor=skeptic AND status='loyal_to_previous') THEN RAISE EXCEPTION 'independent recognition response failed: %',(SELECT jsonb_agg(to_jsonb(r)) FROM engine.crown_recognition r WHERE world=w AND faction='valden');END IF;
IF EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=w AND faction='valden' AND actor=silent_v) THEN RAISE EXCEPTION 'unnotified official gained response';END IF;
END $$;
SELECT m.holder,m.lawful_holder,engine.dynasty_governing_actor(m.world,m.faction) AS governing_actor,e.kind AS outcome, (SELECT count(*) FROM engine.event_causes WHERE world=m.world AND event_seq=m.last_event) AS causes FROM engine.monarchies m JOIN engine.events e ON (e.world,e.seq)=(m.world,m.last_event) WHERE m.world='rehearsal_live294' AND m.faction='valden';
SELECT actor,status,score FROM engine.crown_recognition WHERE world='rehearsal_live294' AND faction='valden' ORDER BY actor;
ROLLBACK;
