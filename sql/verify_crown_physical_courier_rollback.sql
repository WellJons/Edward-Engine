-- Verify installed autonomous local court routines; rollback-only diagnostic.
BEGIN;
DO $$
DECLARE w text:='rehearsal_live294'; req text:='dynasty-026-diag'; k text:='diag026-king'; son text:='diag026-son'; daughter text:='diag026-daughter'; a text; ev bigint; kin bigint; death_v bigint; result_v bigint; result jsonb; inspection bigint; discovery bigint; meeting bigint; receipt bigint; duty bigint; accepted bigint; skeptic text:='diag026-skeptic'; officer text:='diag026-officer'; silent_v text:='diag026-silent'; notice bigint; reception bigint; briefing bigint; survey bigint; delivery bigint;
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
PERFORM engine.finalize_npc(w,son,'{"apparent_name":"Diagnostic heir","appearance":"A tired young man with a folded riding cloak and a chipped ring","voice":"Starts carefully then ends abruptly with a precise commitment","manner":"Folds his riding cloak before sitting down","visible_role":"Royal heir"}'::jsonb,jsonb_set('{"history":"Hypothetical integration fixture, not a canonical individual.","motivation":"Wants his household to remain intact despite competing duties","fear":"Abandoning those who depend on him.","moral_boundary":"Will not knowingly abandon a sworn dependent.","contradiction":"Dislikes ceremonial obligations yet hates abandoning dependents","skills_and_limits":"Cannot command a household without accepting its obligations","relationships":"Temporary diagnostic royal family.","secret_context":"No canonical secret.","distinctiveness":{"core_drive":"Wants his household to remain intact despite competing duties","conflict_method":"Offers a concrete promise rather than a sweeping declaration","speech_rhythm":"Careful openings followed by abrupt precise commitments","visual_signature":"Folded riding cloak and an old chipped ring","contradiction":"Dislikes ceremonial obligations yet hates abandoning dependents","offstage_life":"Repairs worn riding tack while talking to stable hands","limits_and_cost":"Cannot command a household without accepting its obligations"}}'::jsonb,'{distinctiveness,contrasts}',(SELECT jsonb_build_array(jsonb_build_object('peer',actor,'differences',jsonb_build_array(jsonb_build_object('dimension','speech_rhythm','own_pattern','Careful openings followed by abrupt precise commitments','peer_pattern',voice),jsonb_build_object('dimension','conflict_method','own_pattern','Offers a concrete promise rather than a sweeping declaration','peer_pattern',voice)))) FROM engine.canon_agent_grounding WHERE world=w AND actor='dalen_khar')));
PERFORM engine.seal_identity(w,son,'{"inner_need":"Keep obligations to dependents","fear_loss":"Loss of family and household","contradiction":"Dislikes ceremonial obligations yet hates abandoning dependents","signature":"Folded riding cloak and an old chipped ring","calm_cue":"Folds his riding cloak before sitting down","pressure_cue":"Grips the chipped ring","warm_cue":"Mends worn tack for someone","aftermath_cue":"Returns to a task in silence","redline":"keep_oath"}'::jsonb);
UPDATE engine.identity_core SET duty=100,independence=0 WHERE world=w AND actor=son;
UPDATE engine.npc_runtime SET ambition=40,courage=60,fatigue=0 WHERE world=w AND actor=son;
ev:=engine.add_event(w,0,'court_routine_recorded',jsonb_build_object('actor',daughter,'target',k,'subject','valden','routine','visit','period',2,'location','aster'),ARRAY[daughter,k]);
IF NOT engine.valden_court_routine_register(w,'diag-routine-0','valden',daughter,k,'visit',2,2,ev) THEN RAISE EXCEPTION 'routine registration failed';END IF;
ev:=engine.add_event(w,0,'court_routine_recorded',jsonb_build_object('actor',daughter,'target',son,'subject','valden','routine','report','period',3,'location','aster'),ARRAY[daughter,son]);
IF NOT engine.valden_court_routine_register(w,'diag-routine-1','valden',daughter,son,'report',3,3,ev) THEN RAISE EXCEPTION 'routine registration failed';END IF;
ev:=engine.add_event(w,0,'court_routine_recorded',jsonb_build_object('actor',son,'target',son,'subject','valden','routine','deliberate','period',4,'location','aster'),ARRAY[son,son]);
IF NOT engine.valden_court_routine_register(w,'diag-routine-2','valden',son,son,'deliberate',4,4,ev) THEN RAISE EXCEPTION 'routine registration failed';END IF;
ev:=engine.add_event(w,0,'court_routine_recorded',jsonb_build_object('actor',son,'target',officer,'subject','valden','routine','announce','period',5,'location','aster'),ARRAY[son,officer]);
IF NOT engine.valden_court_routine_register(w,'diag-routine-3','valden',son,officer,'announce',5,5,ev) THEN RAISE EXCEPTION 'routine registration failed';END IF;
ev:=engine.add_event(w,0,'court_routine_recorded',jsonb_build_object('actor',son,'target',skeptic,'subject','valden','routine','announce','period',5,'location','aster'),ARRAY[son,skeptic]);
IF NOT engine.valden_court_routine_register(w,'diag-routine-4','valden',son,skeptic,'announce',5,5,ev) THEN RAISE EXCEPTION 'routine registration failed';END IF;

-- Diagnostic route and receiving agreement, not canonical geography or distances.
INSERT INTO engine.travel_routes(world,id,origin,destination,distance_m,mode,terrain_factor,weather_factor,open,rest_possible)
VALUES(w,'diag-courier-route','aster','holmgaard',8000,'foot',100,100,true,true);
INSERT INTO engine.abilities VALUES(w,daughter,'diag-courier-walk','established','Diagnostic walking ability only');
INSERT INTO engine.mobility VALUES(w,daughter,'foot','diag-courier-walk',4000,480);
INSERT INTO engine.travel_resources VALUES(w,daughter,20,20,0);
survey:=engine.add_event(w,0,'route_surveyed',jsonb_build_object('actor',daughter,'subject','diag-courier-route','origin','aster','destination','holmgaard','mode','foot'),ARRAY[daughter]);
PERFORM engine.route_record_observation(w,daughter,'diag-courier-route',survey);
reception:=engine.add_event(w,0,'crown_courier_reception_agreed',jsonb_build_object('actor',silent_v,'destination','holmgaard','subject','valden','report','Hypothetical agreement for a receiving appointment'),ARRAY[son,daughter,silent_v]);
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
-- All appointments were registered before the death, and no new actions are manually injected.
IF EXISTS(SELECT 1 FROM engine.events WHERE world=w AND kind='dynasty_accession_discovered' AND payload->>'accession'=result_v::text) THEN RAISE EXCEPTION 'early discovery';END IF;
result:=engine.step_world(w,'diag026-auto-visit',1);
SELECT seq INTO STRICT discovery FROM engine.events WHERE world=w AND kind='dynasty_accession_discovered' AND payload->>'actor'=daughter AND payload->>'accession'=result_v::text;
IF (result->>'minute')::bigint<>2 OR engine.dynasty_governing_actor(w,'valden') IS NOT NULL THEN RAISE EXCEPTION 'visit stage failed';END IF;
result:=engine.step_world(w,'diag026-auto-report',1);
SELECT seq INTO STRICT receipt FROM engine.events WHERE world=w AND kind='dynasty_accession_received' AND payload->>'actor'=son AND payload->>'accession'=result_v::text;
IF (result->>'minute')::bigint<>3 OR engine.dynasty_governing_actor(w,'valden') IS NOT NULL THEN RAISE EXCEPTION 'report stage failed';END IF;
result:=engine.step_world(w,'diag026-auto-decision',1);
SELECT seq INTO STRICT accepted FROM engine.events WHERE world=w AND kind='dynasty_accession_accepted' AND payload->>'actor'=son AND payload->>'accession'=result_v::text;
IF (result->>'minute')::bigint<>4 OR engine.dynasty_governing_actor(w,'valden') IS DISTINCT FROM son THEN RAISE EXCEPTION 'decision stage failed';END IF;
IF NOT engine.is_causal_ancestor(w,death_v,accepted) OR NOT engine.is_causal_ancestor(w,receipt,accepted) OR NOT engine.is_causal_ancestor(w,discovery,accepted) THEN RAISE EXCEPTION 'causal chain lost';END IF;
IF (SELECT count(*) FROM engine.family_loss_memory WHERE world=w AND deceased=k AND actor IN(son,daughter))<>2 THEN RAISE EXCEPTION 'family memory missing';END IF;
result:=engine.step_world(w,'diag026-auto-announce',1);
IF (result->>'minute')::bigint<>5 OR (SELECT count(*) FROM engine.crown_recognition WHERE world=w AND faction='valden' AND status='pending')<>2 THEN RAISE EXCEPTION 'announcement stage failed';END IF;
result:=engine.step_world(w,'diag026-auto-recognition',5);
IF (result->>'minute')::bigint<>10 THEN RAISE EXCEPTION 'recognition time failed';END IF;
IF NOT EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=w AND faction='valden' AND actor=officer AND status='recognized') OR NOT EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=w AND faction='valden' AND actor=skeptic AND status='loyal_to_previous') THEN RAISE EXCEPTION 'divergent reaction failed';END IF;
IF EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=w AND faction='valden' AND actor=silent_v) THEN RAISE EXCEPTION 'unregistered official learned';END IF;
IF EXISTS(SELECT 1 FROM engine.event_audience v JOIN engine.events e ON (e.world,e.seq)=(v.world,v.event_seq) WHERE v.world=w AND v.actor='ed' AND e.seq>=death_v AND (e.kind LIKE 'dynasty_%' OR e.kind LIKE 'crown_%')) THEN RAISE EXCEPTION 'player leak';END IF;
IF (SELECT count(*) FROM engine.events WHERE world=w AND kind='dynasty_accession_accepted' AND payload->>'actor'=son AND payload->>'accession'=result_v::text)<>1 THEN RAISE EXCEPTION 'duplicate acceptance';END IF;

-- Fixture puts the recipient at the agreed reception station; only courier travel is under test.
UPDATE engine.actors SET location='holmgaard' WHERE world=w AND id=silent_v;
briefing:=engine.add_event(w,10,'crown_courier_briefing',jsonb_build_object('actor',son,'target',daughter,'recipient',silent_v,'subject','valden','route','diag-courier-route','destination','holmgaard','accession',accepted),ARRAY[son,daughter]);
INSERT INTO engine.event_causes VALUES(w,briefing,accepted,'known_accession'),(w,briefing,reception,'agreed_reception');
IF NOT engine.crown_courier_dispatch(w,'diag-courier','valden',son,daughter,silent_v,'diag-courier-route',briefing,reception,600) THEN RAISE EXCEPTION 'dispatch failed';END IF;
IF engine.crown_courier_dispatch(w,'diag-courier','valden',son,daughter,silent_v,'diag-courier-route',briefing,reception,600) THEN RAISE EXCEPTION 'dispatch replay duplicated';END IF;
IF EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=w AND actor=silent_v) THEN RAISE EXCEPTION 'prearrival leak';END IF;
result:=engine.step_world(w,'diag-courier-leg1',60);
IF (result->>'minute')::bigint<>70 OR NOT EXISTS(SELECT 1 FROM engine.journeys WHERE world=w AND id='crown-courier:diag-courier' AND distance_done=4000 AND status='moving') THEN RAISE EXCEPTION 'first leg failed: %',result;END IF;
IF EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=w AND actor=silent_v) THEN RAISE EXCEPTION 'midroute leak';END IF;
UPDATE engine.travel_routes SET open=false WHERE world=w AND id='diag-courier-route';
result:=engine.step_world(w,'diag-courier-blocked',60);
IF (result->>'minute')::bigint<>130 OR NOT EXISTS(SELECT 1 FROM engine.journeys WHERE world=w AND id='crown-courier:diag-courier' AND status='blocked') OR NOT EXISTS(SELECT 1 FROM engine.crown_courier_dispatches WHERE world=w AND id='diag-courier' AND status='waiting') THEN RAISE EXCEPTION 'blocked route ignored';END IF;
IF EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=w AND actor=silent_v) THEN RAISE EXCEPTION 'blocked route leaked news';END IF;
UPDATE engine.travel_routes SET open=true WHERE world=w AND id='diag-courier-route';
PERFORM engine.resume_journey(w,'crown-courier:diag-courier','world');
result:=engine.step_world(w,'diag-courier-arrival',60);
SELECT receipt_event INTO STRICT delivery FROM engine.crown_courier_dispatches WHERE world=w AND id='diag-courier' AND status='delivered';
IF (result->>'minute')::bigint<>190 OR NOT EXISTS(SELECT 1 FROM engine.crown_recognition WHERE world=w AND actor=silent_v AND status='pending' AND notice_event=delivery) THEN RAISE EXCEPTION 'arrival recognition failed';END IF;
IF NOT engine.is_causal_ancestor(w,accepted,delivery) OR NOT engine.is_causal_ancestor(w,briefing,delivery) OR EXISTS(SELECT 1 FROM engine.event_audience WHERE world=w AND event_seq=delivery AND actor='ed') THEN RAISE EXCEPTION 'delivery causality/knowledge failed';END IF;
IF NOT EXISTS(SELECT 1 FROM engine.travel_resources WHERE world=w AND actor=daughter AND food=18 AND water=18) THEN RAISE EXCEPTION 'travel resources not consumed';END IF;
END $$;
SELECT m.holder,m.lawful_holder,engine.dynasty_governing_actor(m.world,m.faction) AS governing_actor,e.kind AS outcome, (SELECT count(*) FROM engine.event_causes WHERE world=m.world AND event_seq=m.last_event) AS causes FROM engine.monarchies m JOIN engine.events e ON (e.world,e.seq)=(m.world,m.last_event) WHERE m.world='rehearsal_live294' AND m.faction='valden';
SELECT actor,status,score FROM engine.crown_recognition WHERE world='rehearsal_live294' AND faction='valden' ORDER BY actor;
SELECT id,status,receipt_event FROM engine.crown_courier_dispatches WHERE world='rehearsal_live294';
ROLLBACK;
