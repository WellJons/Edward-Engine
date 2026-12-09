-- Rollback-only rehearsal. Never run as an actual story turn.
-- Deliberately hypothetical species clock and diagnostic actors.
BEGIN;
DO $$
DECLARE w text:='rehearsal_live294'; req text:='dynasty-026-diag'; k text:='diag026-king'; son text:='diag026-son'; daughter text:='diag026-daughter'; a text; ev bigint; kin bigint; death_v bigint; result_v bigint; result jsonb;
BEGIN
IF (SELECT revision FROM engine.worlds WHERE id=w)<>112 OR engine.live_story_status(w)->'runtime'->>'status'<>'await_player' THEN RAISE EXCEPTION 'checkpoint changed'; END IF;
IF EXISTS(SELECT 1 FROM engine.monarchies WHERE world=w AND faction='valden') THEN RAISE EXCEPTION 'existing monarchy'; END IF;
IF engine.live_story_open_turn(w,req,112,'Technical hypothetical succession test; not a canonical action.')->>'status'<>'turn_open' THEN RAISE EXCEPTION 'open failed'; END IF;
FOREACH a IN ARRAY ARRAY[k,son,daughter] LOOP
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
IF NOT engine.is_causal_ancestor(w,death_v,result_v) THEN RAISE EXCEPTION 'causality missing';END IF;
IF NOT EXISTS(SELECT 1 FROM engine.actors WHERE world=w AND id=daughter AND alive) THEN RAISE EXCEPTION 'daughter invalidated';END IF;
IF EXISTS(SELECT 1 FROM engine.event_audience WHERE world=w AND event_seq IN(death_v,result_v) AND actor='ed') THEN RAISE EXCEPTION 'knowledge leaked';END IF;
IF engine.dynasty_on_death(w,k,death_v)<>0 THEN RAISE EXCEPTION 'duplicate succession';END IF;
END $$;
SELECT m.holder,m.lawful_holder,e.kind AS outcome, (SELECT count(*) FROM engine.event_causes WHERE world=m.world AND event_seq=m.last_event) AS causes FROM engine.monarchies m JOIN engine.events e ON (e.world,e.seq)=(m.world,m.last_event) WHERE m.world='rehearsal_live294' AND m.faction='valden';
ROLLBACK;
