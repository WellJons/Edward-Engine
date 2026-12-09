-- Verify installed migration, no temporary function replacements.
BEGIN;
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
SELECT last_event INTO STRICT result_v FROM engine.monarchies WHERE world=w AND faction='valden' AND holder IS NULL AND lawful_holder=son;
IF EXISTS(SELECT 1 FROM engine.event_audience WHERE world=w AND event_seq IN(death_v,result_v) AND actor IN(son,daughter)) THEN RAISE EXCEPTION 'city-level presence leaked death or succession';END IF;
IF engine.dynasty_governing_actor(w,'valden') IS NOT NULL OR EXISTS(SELECT 1 FROM engine.affiliations WHERE world=w AND faction='valden' AND role='leader' AND status='active') THEN RAISE EXCEPTION 'unnotified heir gained command';END IF;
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
IF engine.dynasty_governing_actor(w,'valden') IS DISTINCT FROM son OR engine.diplomatic_ruler(w,'valden') IS DISTINCT FROM son OR NOT EXISTS(SELECT 1 FROM engine.monarchies WHERE world=w AND faction='valden' AND holder=son AND last_event=accepted) THEN RAISE EXCEPTION 'valid adult activation failed';END IF;
IF NOT engine.is_causal_ancestor(w,death_v,accepted) OR NOT engine.is_causal_ancestor(w,receipt,accepted) OR NOT engine.is_causal_ancestor(w,discovery,accepted) THEN RAISE EXCEPTION 'accession chain missing';END IF;
IF engine.dynasty_accession_step(w,'valden',son,duty)<>accepted THEN RAISE EXCEPTION 'activation replay duplicated';END IF;
IF (SELECT count(*) FROM engine.family_loss_memory WHERE world=w AND deceased=k AND actor IN(son,daughter))<>2 THEN RAISE EXCEPTION 'family loss memory missing';END IF;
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
