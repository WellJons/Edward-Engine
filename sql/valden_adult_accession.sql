-- Valden adult hereditary succession: entitlement, discovery, notice, acceptance.
-- Other constitutional forms and child regencies retain their existing handling.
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
 e:=engine.add_event(p_world,p_now,'generation_death',jsonb_build_object('actor',r.actor,'report','Умер от старости','location',r.location),case when engine.canon_graph_world(p_world)='chronicles' and exists(
 select 1 from engine.monarchies m join engine.dynastic_laws l using(world,faction)
 cross join lateral engine.dynasty_heir_choice(p_world,m.faction,r.actor,l.rule) c
 join engine.generation_people g on (g.world,g.actor)=(m.world,c.heir)
 where m.world=p_world and engine.canon_polity_expected_rule(p_world,m.faction)='valden_polity'
 and m.lawful_holder=r.actor and (m.holder=r.actor or m.holder is null)
 and c.ties=1 and not c.unresolved and g.stage in ('adult','elder')
 ) then '{}'::text[] else array_remove(aud,r.actor) end);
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
end $function$;

CREATE OR REPLACE FUNCTION engine.dynasty_on_death(p_world text, p_actor text, p_event bigint)
 RETURNS integer
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare m record;heir_v text;new_v text;lawful_v text;regent_v text;outcome_v text;e bigint;t bigint;oldest bigint;ties int;missing boolean;aud text[];stage_v text;n int:=0;
begin
 perform engine.assert_sandbox(p_world);
 select minute into t from engine.worlds where id=p_world;
 if not exists(select 1 from engine.generation_people g join engine.actors a on (a.world,a.id)=(g.world,g.actor) join engine.events e on (e.world,e.seq)=(g.world,g.death_event) where g.world=p_world and g.actor=p_actor and g.stage='dead' and not a.alive and g.death_event=p_event and e.kind='generation_death' and e.minute=t) then raise exception 'actual_death_required';end if;
 for m in select m0.*,l.rule,l.regent_nominee,l.source_event law_event from engine.monarchies m0 join engine.dynastic_laws l using(world,faction) where m0.world=p_world and p_actor in(m0.holder,m0.lawful_holder) order by m0.faction loop
 if exists(select 1 from engine.dynastic_transitions where world=p_world and faction=m.faction and death_event=p_event) then continue;end if;
 heir_v:=null;regent_v:=null;new_v:=m.holder;lawful_v:=m.lawful_holder;stage_v:=null;
 if m.lawful_holder=p_actor then
 select c.heir,c.ties,c.unresolved into heir_v,ties,missing from engine.dynasty_heir_choice(p_world,m.faction,p_actor,m.rule) c;
 if missing or ties<>1 then heir_v:=null;end if;
 lawful_v:=heir_v;
 else
 -- Death of an unlawful holder does not extinguish the still living legal monarch.
 select g.actor into heir_v from engine.generation_people g join engine.actors a on (a.world,a.id)=(g.world,g.actor) where g.world=p_world and g.actor=m.lawful_holder and a.alive and g.stage<>'dead';
 missing:=false;ties:=case when heir_v is null then 0 else 1 end;
 end if;
 if m.holder=p_actor then
 new_v:=heir_v;
 if heir_v is null then outcome_v:=case when missing or ties>1 then 'disputed' else 'vacant' end;
 else
 select stage into strict stage_v from engine.generation_people where world=p_world and actor=heir_v;
 if stage_v='child' then
 select g.actor into regent_v from engine.generation_people g join engine.actors a on (a.world,a.id)=(g.world,g.actor) join engine.affiliations f on (f.world,f.actor)=(g.world,g.actor)
 where g.world=p_world and g.actor=m.regent_nominee and g.stage in ('adult','elder') and a.alive and f.faction=m.faction and f.status='active'
 and exists(select 1 from engine.event_audience where world=p_world and event_seq=p_event and actor=g.actor and channel='direct');
 outcome_v:=case when regent_v is null then 'minor_without_regent' else 'regency' end;
 else
 if engine.canon_graph_world(p_world)='chronicles' and engine.canon_polity_expected_rule(p_world,m.faction)='valden_polity' and m.lawful_holder=p_actor then new_v:=null;outcome_v:='lawful_claim_only';
 else outcome_v:='inherited';end if;
 end if;
 end if;
 else outcome_v:=case when heir_v is not null then 'lawful_claim_only' else 'incumbent_survives' end;
 end if;
 select coalesce(array_agg(v.actor order by v.actor),'{}') into aud from engine.event_audience v join engine.actors a on (a.world,a.id)=(v.world,v.actor) where v.world=p_world and v.event_seq=p_event and a.alive;
 e:=engine.add_event(p_world,t,'dynasty_'||outcome_v,jsonb_strip_nulls(jsonb_build_object('actor',p_actor,'target',heir_v,'subject',m.faction,'holder',new_v,'lawful_holder',lawful_v,'regent',regent_v,'report',case outcome_v when 'inherited' then 'Власть переходит к законному наследнику.' when 'regency' then 'Несовершеннолетний наследует титул; управление временно поручено регенту.' when 'minor_without_regent' then 'Несовершеннолетний наследует титул, но регент пока не назначен.' when 'vacant' then 'Трон остаётся вакантным: подходящий наследник не установлен.' when 'disputed' then 'Порядок наследования не позволяет однозначно определить наследника.' when 'lawful_claim_only' then case when new_v is null then 'Установлено право наследования; фактический правитель пока отсутствует.' else 'Право на престол переходит наследнику; фактический правитель остаётся у власти.' end else 'Фактический правитель сохраняет власть, законный наследник не установлен.' end)),aud);
 insert into engine.event_causes values(p_world,e,p_event,'monarch_death'),(p_world,e,m.law_event,'dynastic_law') on conflict do nothing;
 if heir_v is not null then insert into engine.event_causes select p_world,e,d.source_event,'documented_descent' from engine.dynastic_descent d where d.world=p_world and d.faction=m.faction and d.parent=p_actor and d.child=heir_v on conflict do nothing;end if;
 update engine.dynastic_regencies set status='ended',end_event=e where world=p_world and faction=m.faction and status='active' and heir=p_actor;
 if m.holder=p_actor then
 update engine.affiliations set role='member' where world=p_world and faction=m.faction and role='leader';
 if new_v is not null then insert into engine.affiliations values(p_world,new_v,m.faction,'leader',50,'active') on conflict(world,actor,faction) do update set role='leader',status='active';end if;
 end if;
 update engine.monarchies set holder=new_v,lawful_holder=lawful_v,last_event=e where world=p_world and faction=m.faction;
 if regent_v is not null then insert into engine.dynastic_regencies values(p_world,m.faction,e,heir_v,regent_v,'active',null);end if;
 insert into engine.dynastic_transitions values(p_world,m.faction,p_event,p_actor,heir_v,m.holder,new_v,e,outcome_v);
 n:=n+1;
 end loop;
 if n>0 then update engine.worlds set revision=revision+1 where id=p_world;end if;
 return n;
end $function$;

CREATE OR REPLACE FUNCTION engine.family_loss_learn(p_world text, p_actor text, p_deceased text, p_death bigint, p_learned bigint)
 RETURNS boolean
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare d engine.events%rowtype;e engine.events%rowtype;rel text;sender_v text;strength_v int;affinity_v int;reaction_event bigint;magnitude_v int;
begin
 perform engine.assert_sandbox(p_world);
 if exists(select 1 from engine.family_loss_memory where world=p_world and actor=p_actor and deceased=p_deceased) then return false;end if;
 select * into strict d from engine.events where world=p_world and seq=p_death;
 select * into strict e from engine.events where world=p_world and seq=p_learned;
 if engine.canon_graph_world(p_world) is distinct from 'chronicles' or engine.canon_world_rule('war_family_aftermath') is null
 or d.kind not in ('generation_death','military_person_death_confirmed') or d.payload->>'actor' is distinct from p_deceased
 or not exists(select 1 from engine.actors where world=p_world and id=p_deceased and not alive)
 or not exists(select 1 from engine.actors where world=p_world and id=p_actor and alive and controller='world')
 or e.minute<>(select minute from engine.worlds where id=p_world) or e.seq<d.seq
 or not exists(select 1 from engine.event_audience where world=p_world and event_seq=p_learned and actor=p_actor and channel='direct')
 then raise exception 'actual_confirmed_family_death_required';end if;
 rel:=engine.family_loss_relation(p_world,p_actor,p_deceased,d.seq);
 if rel is null then raise exception 'documented_family_or_partner_relation_required';end if;
 if e.seq<>d.seq and e.kind in ('dynasty_accession_discovered','dynasty_accession_received') then
 if e.payload->>'actor' is distinct from p_actor or e.payload->>'person' is distinct from p_deceased
 or not engine.is_causal_ancestor(p_world,d.seq,e.seq) or not exists(select 1 from engine.dynastic_transitions dt where dt.world=p_world and dt.death_event=d.seq and dt.result_event::text=e.payload->>'accession' and dt.faction=e.payload->>'subject')
 then raise exception 'actual_dynastic_death_knowledge_required';end if;
 elsif e.seq<>d.seq then
 sender_v:=e.payload->>'actor';
 if e.kind not in ('family_death_report','generation_death_report') or e.payload->>'target' is distinct from p_actor or e.payload->>'person' is distinct from p_deceased
 or sender_v is null or sender_v=p_actor
 or not exists(select 1 from engine.event_causes where world=p_world and event_seq=e.seq and cause_seq=d.seq)
 or not exists(select 1 from engine.event_audience where world=p_world and event_seq=d.seq and actor=sender_v and channel='direct')
 or not exists(select 1 from engine.event_audience where world=p_world and event_seq=e.seq and actor=sender_v and channel='direct')
 or not exists(select 1 from engine.actors a join engine.actors b on b.world=a.world and b.id=p_actor where a.world=p_world and a.id=sender_v and a.alive and b.alive and a.location=b.location and a.location not like 'transit:%' and a.location not like '%unconfirmed%' and exists(select 1 from engine.places p where p.world=a.world and p.id=a.location))
 then raise exception 'actual_witnessed_family_death_report_required';end if;
 end if;
 insert into engine.family_loss_memory values(p_world,p_actor,p_deceased,rel,p_death,p_learned);
 select coalesce((select attachment from engine.identity_core where world=p_world and actor=p_actor),50) into strength_v;
 
 select coalesce((select affection from engine.personal_regard where world=p_world and actor=p_actor and other=p_deceased),
 (select engine.bound((state->>'trust')::int-(state->>'resentment')::int/2) from engine.relationships where world=p_world and actor=p_actor and other=p_deceased and state->>'trust'~'^[0-9]{1,3}$' and state->>'resentment'~'^[0-9]{1,3}$')) into affinity_v;
 magnitude_v:=case when affinity_v is null then 20 else least(90,15+affinity_v*(50+strength_v/2)/100) end;
 if exists(select 1 from engine.psych_profiles p join engine.psych_themes t using(world,actor) where p.world=p_world and p.actor=p_actor and t.theme='loss') then
 reaction_event:=engine.add_event(p_world,e.minute,'family_loss_processed',jsonb_build_object('actor',p_actor,'subject',p_deceased,'psych_target',p_actor,'psych_theme','loss','psych_kind','adversity','psych_magnitude',magnitude_v,'report','Лично узнал о смерти близкого по установленной связи; эмоциональная реакция зависит от их отношений.'),array[p_actor]);
 insert into engine.event_causes values(p_world,reaction_event,p_learned,'personally_learned_loss');
 end if;
 insert into engine.emotional_echo(world,actor,event_seq,emotion,intensity,start_minute,half_life_minutes,visible_cue)
 values(p_world,p_actor,p_learned,case when affinity_v>=50 then 'grief' else 'loss' end,magnitude_v,e.minute,43200,'Реакция на известие о потере зависит от отношений и характера; не обязательны слёзы или публичное признание.') on conflict do nothing;
 update engine.worlds set revision=revision+1 where id=p_world;return true;
end $function$;

CREATE OR REPLACE FUNCTION engine.generation_claim_inheritance(p_world text, p_deceased text, p_heir text)
 RETURNS bigint
 LANGUAGE plpgsql
 SET search_path TO ''
AS $function$
declare r engine.generation_inheritance%rowtype;d engine.generation_estates%rowtype;e bigint;t bigint;
begin
 perform engine.assert_sandbox(p_world);
 select * into strict r from engine.generation_inheritance where world=p_world and deceased=p_deceased and heir=p_heir;
 if r.status='claimed' then return r.claim_event;end if;
 select * into strict d from engine.generation_estates where world=p_world and deceased=p_deceased;
 if not exists(select 1 from engine.event_audience where world=p_world and event_seq=d.death_event and actor=p_heir) and not exists(select 1 from engine.event_audience va join engine.events ev on (ev.world,ev.seq)=(va.world,va.event_seq) join engine.event_causes k on (k.world,k.event_seq)=(ev.world,ev.seq) where va.world=p_world and va.actor=p_heir and ev.kind='generation_death_report' and ev.payload->>'target'=p_heir and k.cause_seq=d.death_event and k.relation='witness_report') and not exists(select 1 from engine.events ev join engine.event_audience va on (va.world,va.event_seq)=(ev.world,ev.seq) where ev.world=p_world and va.actor=p_heir and ev.kind in ('dynasty_accession_discovered','dynasty_accession_received') and ev.payload->>'actor'=p_heir and ev.payload->>'person'=p_deceased and engine.is_causal_ancestor(p_world,d.death_event,ev.seq)) then raise exception 'heir_death_not_known';end if;
 if not exists(select 1 from engine.generation_people g join engine.actors a on (a.world,a.id)=(g.world,g.actor) join engine.npc_runtime n on (n.world,n.actor)=(g.world,g.actor) where g.world=p_world and g.actor=p_heir and g.stage in ('adult','elder') and a.alive and a.controller='world') then raise exception 'heir_not_ready';end if;
 select minute into t from engine.worlds where id=p_world;
 e:=engine.add_event(p_world,t,'generation_inheritance',jsonb_build_object('actor',p_heir,'target',p_deceased,'report','Получает причитающуюся долю наследства'),array[p_heir]);
 insert into engine.event_causes values(p_world,e,d.death_event,'estate_succession');
 update engine.npc_runtime set coins=coins+r.coins where world=p_world and actor=p_heir;
 update engine.generation_inheritance set status='claimed',claim_event=e where world=p_world and deceased=p_deceased and heir=p_heir;
 update engine.worlds set revision=revision+1 where id=p_world;
 return e;
end $function$;

CREATE OR REPLACE FUNCTION engine.dynasty_accession_step(p_world text,p_faction text,p_actor text,p_source bigint)
RETURNS bigint LANGUAGE plpgsql SET search_path TO '' AS $step$
DECLARE m engine.monarchies%rowtype; d engine.dynastic_transitions%rowtype; s engine.events%rowtype;
 a engine.actors%rowtype; dead engine.events%rowtype; t bigint; e bigint; kind_v text; prior bigint;
BEGIN
 PERFORM engine.assert_sandbox(p_world);
 SELECT * INTO STRICT m FROM engine.monarchies WHERE world=p_world AND faction=p_faction;
 -- Idempotent exact replay, including after the acceptance becomes the new accession anchor.
 SELECT e0.seq INTO e FROM engine.events e0 JOIN engine.event_causes c ON (c.world,c.event_seq)=(e0.world,e0.seq)
 WHERE e0.world=p_world AND e0.kind IN ('dynasty_accession_discovered','dynasty_accession_received','dynasty_accession_accepted') AND e0.payload->>'actor'=p_actor AND e0.payload->>'subject'=p_faction AND c.cause_seq=p_source AND c.relation='explicit_action';
 IF FOUND THEN RETURN e;END IF;
 SELECT * INTO STRICT d FROM engine.dynastic_transitions WHERE world=p_world AND faction=p_faction AND result_event=m.last_event;
 SELECT * INTO STRICT s FROM engine.events WHERE world=p_world AND seq=p_source;
 SELECT * INTO STRICT dead FROM engine.events WHERE world=p_world AND seq=d.death_event;
 SELECT * INTO STRICT a FROM engine.actors WHERE world=p_world AND id=p_actor;
 SELECT minute INTO t FROM engine.worlds WHERE id=p_world;
 IF engine.canon_graph_world(p_world) IS DISTINCT FROM 'chronicles' OR engine.canon_polity_expected_rule(p_world,p_faction) IS DISTINCT FROM 'valden_polity' OR d.outcome<>'lawful_claim_only' OR d.heir IS NULL OR d.heir IS DISTINCT FROM m.lawful_holder OR m.holder IS NOT NULL OR d.new_holder IS NOT NULL OR NOT a.alive OR a.controller<>'world' OR s.minute<>t OR s.payload->>'actor' IS DISTINCT FROM p_actor OR NOT EXISTS(SELECT 1 FROM engine.event_audience WHERE world=p_world AND event_seq=p_source AND actor=p_actor AND channel='direct') THEN RAISE EXCEPTION 'accession_step_requires_grounded_actor'; END IF;
 IF s.kind='dynasty_body_inspection' THEN
  IF s.seq<=d.death_event OR s.payload->>'target' IS DISTINCT FROM d.deceased OR s.payload->>'location' IS DISTINCT FROM a.location OR a.location IS DISTINCT FROM dead.payload->>'location' OR NOT EXISTS(SELECT 1 FROM engine.places WHERE world=p_world AND id=a.location) THEN RAISE EXCEPTION 'body_inspection_required';END IF;
  kind_v:='dynasty_accession_discovered';prior:=d.death_event;
 ELSIF s.kind='dynasty_notice_meeting' THEN
  IF p_actor IS DISTINCT FROM m.lawful_holder OR s.payload->>'location' IS DISTINCT FROM a.location THEN RAISE EXCEPTION 'heir_meeting_required';END IF;
  SELECT e0.seq INTO prior FROM engine.events e0 JOIN engine.actors b ON b.world=e0.world AND b.id=e0.payload->>'actor' WHERE e0.world=p_world AND e0.kind='dynasty_accession_discovered' AND e0.payload->>'subject'=p_faction AND e0.payload->>'accession'=m.last_event::text AND e0.payload->>'actor'=s.payload->>'sender' AND EXISTS(SELECT 1 FROM engine.event_audience v WHERE v.world=e0.world AND v.event_seq=e0.seq AND v.actor=b.id) AND b.alive AND b.id<>a.id AND b.location=a.location AND e0.seq<p_source AND EXISTS(SELECT 1 FROM engine.event_audience v WHERE v.world=p_world AND v.event_seq=p_source AND v.actor=b.id AND v.channel='direct') ORDER BY e0.seq LIMIT 1;
  IF prior IS NULL THEN RAISE EXCEPTION 'informed_sender_required';END IF;
  kind_v:='dynasty_accession_received';
 ELSIF s.kind='dynasty_accept_duty' THEN
  IF p_actor IS DISTINCT FROM m.lawful_holder OR a.location IS DISTINCT FROM m.venue OR s.payload->>'location' IS DISTINCT FROM a.location OR NOT EXISTS(SELECT 1 FROM engine.generation_people WHERE world=p_world AND actor=p_actor AND stage IN ('adult','elder')) THEN RAISE EXCEPTION 'adult_heir_at_court_required';END IF;
  SELECT e0.seq INTO prior FROM engine.events e0 JOIN engine.event_audience v ON (v.world,v.event_seq)=(e0.world,e0.seq) WHERE e0.world=p_world AND e0.kind IN ('dynasty_accession_received','dynasty_accession_discovered') AND e0.payload->>'subject'=p_faction AND e0.payload->>'accession'=m.last_event::text AND v.actor=p_actor AND e0.seq<p_source ORDER BY e0.seq LIMIT 1;
  IF prior IS NULL THEN RAISE EXCEPTION 'accession_knowledge_required';END IF;
  kind_v:='dynasty_accession_accepted';
 ELSE RAISE EXCEPTION 'unsupported_accession_step';END IF;
 SELECT e0.seq INTO e FROM engine.events e0 WHERE e0.world=p_world AND e0.kind=kind_v AND e0.payload->>'actor'=p_actor AND e0.payload->>'subject'=p_faction AND e0.payload->>'accession'=m.last_event::text;
 IF FOUND THEN RETURN e;END IF;
 e:=engine.add_event(p_world,t,kind_v,jsonb_strip_nulls(jsonb_build_object('actor',p_actor,'subject',p_faction,'accession',m.last_event,'person',d.deceased,'location',a.location,'sender',case when kind_v='dynasty_accession_received' then s.payload->>'sender' end,'holder',case when kind_v='dynasty_accession_accepted' then p_actor end,'lawful_holder',case when kind_v='dynasty_accession_accepted' then p_actor end,'report',case kind_v when 'dynasty_accession_discovered' then 'Лично обнаружил смерть.' when 'dynasty_accession_received' then 'Получил известие от очевидца обнаружения.' else 'Принял обязанности законного правителя.' end)),ARRAY[p_actor]);
 INSERT INTO engine.event_causes VALUES(p_world,e,p_source,'explicit_action'),(p_world,e,prior,'known_evidence'),(p_world,e,m.last_event,'dynastic_entitlement') ON CONFLICT DO NOTHING;
 IF kind_v='dynasty_accession_accepted' THEN
  UPDATE engine.affiliations SET role='member' WHERE world=p_world AND faction=p_faction AND role='leader';
  INSERT INTO engine.affiliations VALUES(p_world,p_actor,p_faction,'leader',50,'active') ON CONFLICT(world,actor,faction) DO UPDATE SET role='leader',status='active';
  UPDATE engine.monarchies SET holder=p_actor,last_event=e WHERE world=p_world AND faction=p_faction;
 ELSIF engine.canon_world_rule('war_family_aftermath') IS NOT NULL AND engine.family_loss_relation(p_world,p_actor,d.deceased,d.death_event) IS NOT NULL THEN
  PERFORM engine.family_loss_learn(p_world,p_actor,d.deceased,d.death_event,e);
 END IF;
 UPDATE engine.worlds SET revision=revision+1 WHERE id=p_world;
 RETURN e;
END $step$;
REVOKE ALL ON FUNCTION engine.dynasty_accession_step(text,text,text,bigint) FROM PUBLIC, anon, authenticated;
