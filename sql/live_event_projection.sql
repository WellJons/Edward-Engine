-- Edward Engine: bounded live event projection and request ownership.
-- Intended for an existing engine schema. No world data changes.
begin;

create or replace function engine.live_story_advance(p_world text,p_request text,p_minutes integer)
returns jsonb language plpgsql set search_path to '' as $fn$
begin
 perform engine.assert_sandbox(p_world);
 perform 1 from engine.live_story_runtime
 where world=p_world and status='turn_open' and active_request=p_request for update;
 if not found then raise exception 'live_request_mismatch'; end if;
 if p_minutes is null or p_minutes<0 or p_minutes>43200 then raise exception 'invalid_story_duration'; end if;
 return engine.step_world(p_world,'live:'||p_request,p_minutes);
end $fn$;

create or replace function engine.live_story_record_observed_event(
 p_world text,p_request text,p_event_id text,p_actor text,p_kind text,p_report text,
 p_observations jsonb,p_cause bigint default null
) returns bigint language plpgsql set search_path to '' as $fn$
declare e bigint; old jsonb; old_kind text; members text[];
begin
 perform engine.assert_sandbox(p_world);
 perform 1 from engine.live_story_runtime
 where world=p_world and status='turn_open' and active_request=p_request for update;
 if not found then raise exception 'live_request_mismatch'; end if;
 if p_event_id is null or p_event_id !~ '^[A-Za-z0-9_-]{1,80}$' then raise exception 'invalid_event_id'; end if;
 if jsonb_typeof(p_observations) is distinct from 'object' then raise exception 'explicit_observation_map_required'; end if;
 if (select count(*) from jsonb_object_keys(p_observations))>30 or exists(
  select 1 from jsonb_each(p_observations) x(k,v)
  where k=p_actor or nullif(btrim(k),'') is null or jsonb_typeof(v) is distinct from 'string'
  or nullif(btrim(v#>>'{}'),'') is null or length(v#>>'{}')>4000
 ) then raise exception 'invalid_observation_map'; end if;
 select seq,payload,kind into e,old,old_kind from engine.events
 where world=p_world and payload->>'request'=p_request and payload->>'external_event_id'=p_event_id;
 if found then
  if old->>'actor' is distinct from p_actor or old_kind is distinct from p_kind
   or old->>'report' is distinct from p_report or old->'observations' is distinct from p_observations
   or old->'resolution_cause' is distinct from coalesce(to_jsonb(p_cause),'null'::jsonb)
  then raise exception 'live_event_request_conflict';end if;
  return e;
 end if;
 if exists(select 1 from engine.story_sessions where world=p_world and pending_scene is not null)
 then raise exception 'scene_already_prepared'; end if;
 members:=array(select jsonb_object_keys(p_observations));
 -- Caller must certify actual onstage presence, language/perception and semantics.
 -- Base resolver checks actor, exact player input, same engine location and causal knowledge.
 e:=engine.live_story_record_event(p_world,p_actor,p_kind,p_report,members,p_cause);
 update engine.events set payload=payload||jsonb_build_object(
  'external_event_id',p_event_id,'observations',p_observations,'resolution_cause',p_cause
 ) where world=p_world and seq=e;
 return e;
end $fn$;

revoke all on function engine.live_story_record_observed_event(text,text,text,text,text,text,jsonb,bigint) from public,anon,authenticated;

-- Preserve all pre-existing projections. Only extend the report CASE for live events.
-- Fail rather than replace an unknown future version of the function.
do $patch$
declare def text; anchor text:='case when e.kind like ''encounter_%'' then'; replacement text;
begin
 select pg_get_functiondef('engine.scene_packet(text,text,bigint)'::regprocedure) into strict def;
 if strpos(def,'/* live_viewer_projection_v1 */')>0 then return;end if;
 if length(def)-length(replace(def,anchor,''))<>length(anchor) then raise exception 'scene_packet_projection_anchor_changed';end if;
 replacement:='case /* live_viewer_projection_v1 */ when e.kind in (''live_player_action'',''live_npc_action'',''live_dialogue'',''live_aftermath'') then case when e.payload->>''actor''=p_viewer then e.payload->''report'' else e.payload->''observations''->p_viewer end when e.kind like ''encounter_%'' then';
 execute replace(def,anchor,replacement);
end $patch$;
commit;
