"""Regression cases for prior saga failures; invented fixture only."""
import copy
import unittest
from core.turns import digest
from integrations.adventure_scene_quality import prepare,review,CRITERIA

def sealed(p):
    return {"packet":p,"hash":digest(p)}

class SagaQualityTests(unittest.TestCase):
    def setUp(self):
        def event(i,kind,actor,text):
            return {"id":i,"kind":kind,"actor":actor,"location_id":"hall",
                    "clock":"Day 1","tick":i,"text":text}
        first=sealed({"scope":"synthetic","run_id":"integration-test-quality","viewer":"Traveler",
            "minute":10,"revision":1,"action":event(1,"player_action","Traveler","I leave."),
            "consequences":[event(2,"scene_resolution","GM","A bell rang before the departure."),
                            event(3,"npc_resolution","Healer","The healer waited by the door.")]})
        current=sealed({"scope":"synthetic","run_id":"integration-test-quality","viewer":"Traveler",
            "minute":20,"revision":2,"action":event(4,"player_action","Traveler","I return."),
            "consequences":[event(5,"scene_resolution","GM","The bell rings again. The healer drops her cup."),
                event(6,"npc_resolution","Companion","The companion lowers a wing."),
                event(7,"npc_resolution","Healer","The healer calls for the physician.")]})
        self.context=sealed({"scope":"synthetic","turn":current,"prior":[first]})
        def witness(actor,event,mode):
            return {"actor":actor,"known_events":[event],"communication":mode,
                "voice":"Distinct behavior grounded in established identity.",
                "presence_memory":[{"actor":actor,"source_id":"3","phenomenon":"Separation",
                    "channel":"reviewed prior contact","lasting_change":"The absence changed trust.",
                    "visible_cue":"Individual behavior","boundary":"No knowledge of unseen events."}],
                "emotional_state":{"pressure":"high"},"personal_scenes":["3"]}
        self.witnesses=[witness("Healer",7,"speech"),witness("Companion",6,"nonverbal")]
        self.motifs=[{"id":"bell","setup_event":2,"payoff_event":5}]
        self.brief=prepare(self.context,witnesses=self.witnesses,motifs=self.motifs,
            previous_pressure="high",recent_modes=["travel","conflict"])
        p=current["packet"];b=self.brief["packet"]
        self.draft={"scope":"synthetic","run_id":p["run_id"],"revision":2,
            "context_hash":current["hash"],"player_action":p["action"]["text"],
            "blocks":[{"id":e["id"],"kind":e["kind"],"text":e["text"],
                "verbatim":e["kind"]=="npc_resolution"} for e in p["consequences"]],
            "status":"needs_review","world_changed":False,"history_committed":False,
            "history_hash":digest([first])}
        self.direction={"brief_hash":b["direction"]["hash"],"mode":"relationship",
            "beats":[{"event_ids":[5,6,7],"emphasis":"Return before debrief."}],"stop_reason":"natural_pause"}
        self.continuity={"brief_hash":b["continuity"]["hash"],"entry_pressure":"high","exit_pressure":"echo",
            "presence_beats":[{"actor":w["actor"],"known_events":w["known_events"],
                "excerpt":next(x["text"] for x in self.draft["blocks"] if x["id"]==w["known_events"][0]),
                "lasting_change":"Prior separation changes the present relationship.",
                "knowledge_boundary":"Only established personal observations."} for w in self.witnesses],
            "motif_beats":[{"id":"bell","excerpt":"The bell rings again.",
                "new_meaning":"Departure becomes a sign of returning alive.","payoff_event":5}],
            "hook":{"mode":"relationship","event_ids":[5,6,7],
                "stake":"The relationship cannot simply reset.",
                "open_question":"Will they be able to talk about the absence?",
                "next_pressure":"The healer has independently called for help."}}
        self.assessment={k:{"verdict":"pass","reason":"Trusted fixture evaluation of the exact source.",
            "evidence":[{"id":5,"excerpt":"The healer drops her cup."}]} for k in CRITERIA}
        self.performances=[{"actor":w["actor"],"channel":w["communication"],
            "evidence":{"id":w["known_events"][0],
                "excerpt":next(x["text"] for x in self.draft["blocks"] if x["id"]==w["known_events"][0])},
            "lasting_effect":"The prior absence still affects this person's actions."} for w in self.witnesses]

    def run_review(self,**changes):
        args=dict(direction=self.direction,continuity=self.continuity,
            assessment=self.assessment,witness_performance=self.performances,reviewer="fixture:trusted reviewer")
        args.update(changes)
        return review(self.context,self.brief,self.draft,**args)

    def battle_inputs(self):
        self.direction["mode"]="battle"
        self.continuity["hook"]["mode"]="battle"
        self.assessment["battle_choreography"]={
            "verdict":"pass","reason":"Every exchange has a distinct cause, response and spatial consequence.",
            "evidence":[{"id":5,"excerpt":"The healer drops her cup."}]}
        performance={"exchanges":[
            {"excerpt":"The bell rings again. The healer drops her cup.",
             "cause":"A sudden impact interrupts the healer while she is moving toward the door.",
             "response":"She abandons the previous task and calls for immediate assistance.",
             "spatial_change":"The healer changes position from the doorway to the physician's station."},
            {"excerpt":"The companion lowers a wing.",
             "cause":"The nearby movement changes the companion's available space.",
             "response":"The companion lowers the wing instead of advancing.",
             "spatial_change":"The lowered wing closes the passage beside the bed."}],
            "combat_boundary":"The healer calls for the physician."}
        return performance

    def test_battle_requires_ordered_exchange_map_and_exact_boundary(self):
        performance=self.battle_inputs()
        with self.assertRaisesRegex(ValueError,"requires exact exchange choreography"):
            self.run_review()
        result=self.run_review(combat_performance=performance)
        self.assertEqual(result["packet"]["status"],"quality_approved")
        self.assertEqual(result["packet"]["combat_performance"],performance)

    def test_battle_rejects_invented_or_reordered_exchange_excerpt(self):
        performance=self.battle_inputs()
        performance["exchanges"][0]["excerpt"]="An invented strike lands."
        with self.assertRaisesRegex(ValueError,"exact draft excerpt"):
            self.run_review(combat_performance=performance)
        performance=self.battle_inputs()
        performance["exchanges"].reverse()
        with self.assertRaisesRegex(ValueError,"draft order"):
            self.run_review(combat_performance=performance)

    def test_battle_rejects_boundary_not_at_the_end(self):
        performance=self.battle_inputs()
        performance["combat_boundary"]="The companion lowers a wing."
        with self.assertRaisesRegex(ValueError,"exact end"):
            self.run_review(combat_performance=performance)

    def test_battle_choreography_is_a_distinct_semantic_criterion(self):
        performance=self.battle_inputs()
        self.assessment["battle_choreography"]["verdict"]="fail"
        result=self.run_review(combat_performance=performance)
        self.assertEqual(result["status"],"rejected")
        self.assertEqual(result["failed"],["battle_choreography"])
        self.assertFalse(result["world_changed"])

    def test_combat_performance_is_not_added_to_quiet_scenes(self):
        performance={"exchanges":[],"combat_boundary":"not a battle"}
        with self.assertRaisesRegex(ValueError,"only valid for a battle"):
            self.run_review(combat_performance=performance)

    def test_exact_good_review(self):
        self.assertEqual(self.run_review()["packet"]["status"],"quality_approved")

    def test_nonverbal_companion_cannot_be_approved_as_speaking(self):
        self.performances[1]["channel"]="speech"
        self.assertEqual(self.run_review()["failed"],["identity"])

    def test_omitted_witness(self):
        self.performances.pop()
        with self.assertRaisesRegex(ValueError,"Omitted witness"):
            self.run_review()

    def test_generic_duplicate_reactions(self):
        self.performances[1]["evidence"]=copy.deepcopy(self.performances[0]["evidence"])
        with self.assertRaisesRegex(ValueError,"Generic reused"):
            self.run_review()

    def test_missing_emotional_payoff(self):
        self.continuity["motif_beats"]=[]
        with self.assertRaisesRegex(ValueError,"motif omitted"):
            self.run_review()

    def test_unearned_pressure_reset(self):
        self.continuity["exit_pressure"]="low"
        with self.assertRaisesRegex(ValueError,"Unearned pressure"):
            self.run_review()

    def test_invented_earlier_source(self):
        self.witnesses[0]["presence_memory"][0]["source_id"]="99"
        with self.assertRaisesRegex(ValueError,"actual retained sources"):
            prepare(self.context,witnesses=self.witnesses,motifs=self.motifs,
                previous_pressure="high",recent_modes=[])

    def test_future_or_missing_motif_setup(self):
        self.motifs[0]["setup_event"]=7
        with self.assertRaisesRegex(ValueError,"Motif setup absent"):
            prepare(self.context,witnesses=self.witnesses,motifs=self.motifs,
                previous_pressure="high",recent_modes=[])

    def test_no_flattened_revelation_or_obedient_chorus(self):
        for k in ("event_weight","initiative","variety","immersion","endpoint"):
            self.assessment[k]["verdict"]="fail"
        result=self.run_review()
        self.assertEqual(result["status"],"rejected")
        self.assertEqual(set(result["failed"]),{"event_weight","initiative","variety","immersion","endpoint"})
        self.assertFalse(result["world_changed"])

    def test_blanket_approval_not_sufficient(self):
        self.assessment.pop("identity")
        with self.assertRaisesRegex(ValueError,"Every saga quality"):
            self.run_review()

    def test_fake_evidence_not_sufficient(self):
        self.assessment["identity"]["evidence"][0]["excerpt"]="Invented dialogue."
        with self.assertRaisesRegex(ValueError,"exact draft evidence"):
            self.run_review()

    def test_cannot_rewrite_already_resolved_npc(self):
        self.draft["blocks"][1]["text"]="The companion speaks."
        with self.assertRaisesRegex(ValueError,"changed native action"):
            self.run_review()


    def test_native_speaker_cannot_disappear_from_brief(self):
        with self.assertRaisesRegex(ValueError,"speaker omitted"):
            prepare(self.context,witnesses=self.witnesses[:1],motifs=self.motifs,
                previous_pressure="high",recent_modes=[])

    def test_fresh_request_carries_pressure_and_mode_from_prior_exact_approval(self):
        from integrations.adventure_scene_quality import prepare_next
        receipt=self.run_review()
        old=self.context["packet"]
        future=copy.deepcopy(old["turn"]["packet"])
        future["revision"]=3
        future["minute"]=25
        future["action"]["id"]=8
        future["consequences"]=future["consequences"][:1]
        future["consequences"][0]["id"]=9
        context=sealed({"scope":"synthetic","turn":sealed(future),"prior":[*old["prior"],old["turn"]]})
        kw=dict(previous_context=self.context,previous_brief=self.brief,previous_receipt=receipt,
            witnesses=[],motifs=[])
        next_brief=prepare_next(context,**kw)
        self.assertEqual(next_brief["packet"]["previous_pressure"],"echo")
        self.assertEqual(next_brief["packet"]["recent_modes"],["travel","conflict","relationship"])
        altered=copy.deepcopy(receipt)
        altered["packet"]["continuity"]["exit_pressure"]="low"
        altered["hash"]=digest(altered["packet"])
        with self.assertRaises(ValueError):
            prepare_next(context,**(kw|{"previous_receipt":altered}))


    def test_confirmed_turning_point_cannot_omit_actual_witness(self):
        source=self.context["packet"]["turn"]["packet"]["consequences"][0]
        point={"viewer":"Healer","source_id":5,"source_hash":digest(source),"kind":"extraordinary",
            "receipt_id":8,"receipt_hash":"a"*64}
        kw=dict(witnesses=self.witnesses,motifs=self.motifs,
            previous_pressure="high",recent_modes=[],turning_points=[point])
        with self.assertRaisesRegex(ValueError,"turning-point witness omitted"):
            prepare(self.context,**kw)  # her knowledge currently lists only event 7
        self.witnesses[0]["known_events"].append(5)
        result=prepare(self.context,**kw)
        self.assertEqual(result["packet"]["turning_points"],[point])
        point["source_hash"]="wrong"
        with self.assertRaisesRegex(ValueError,"turning-point witness omitted"):
            prepare(self.context,**kw)

    def test_dossier_and_empty_danger_rejected(self):
        for k in ("character_discovery","felt_danger"):
            self.assessment[k]["verdict"]="fail"
        result=self.run_review()
        self.assertEqual(result["failed"],["character_discovery","felt_danger"])


    def test_battle_critic_receives_the_exact_v5_exchange_contract(self):
        import json
        from integrations.adventure_scene_quality import propose_model_assessment
        performance=self.battle_inputs()
        response={"brief_hash":self.brief["hash"],"draft_hash":digest(self.draft),
            "assessment":copy.deepcopy(self.assessment),"witness_performance":self.performances}
        class Critic:
            def __init__(self):self.prompts=[]
            def sample_text(self,prompt,**kwargs):
                self.prompts.append(prompt)
                return json.dumps(response)
        critic=Critic()
        result=propose_model_assessment(self.context,self.brief,self.draft,model=critic,
            direction=self.direction,continuity=self.continuity,scope="synthetic",
            combat_performance=performance)["packet"]
        self.assertEqual(result["status"],"model_pass_proposal")
        self.assertEqual(result["combat_performance"],performance)
        self.assertIn("spatial_change",critic.prompts[0])
        self.assertIn("battle_choreography",critic.prompts[0])
        self.assertFalse(result["publication_allowed"])

    def test_separate_model_critic_can_reject_but_not_approve_publication(self):
        import json
        from integrations.adventure_scene_quality import propose_model_assessment
        result={"brief_hash":self.brief["hash"],"draft_hash":digest(self.draft),
            "assessment":copy.deepcopy(self.assessment),"witness_performance":self.performances}
        class Critic:
            def __init__(self): self.prompts=[]
            def sample_text(self,prompt,**kwargs):
                self.prompts.append(prompt)
                return json.dumps(result)
        model=Critic()
        args=dict(model=model,direction=self.direction,continuity=self.continuity,scope="synthetic")
        p=propose_model_assessment(self.context,self.brief,self.draft,**args)["packet"]
        self.assertEqual(p["status"],"model_pass_proposal")
        self.assertFalse(p["publication_allowed"])
        self.assertNotIn("native_review",p)
        self.assertIn("A bell rang before the departure.",model.prompts[0])
        self.assertIn("Attempt to disprove",model.prompts[0])
        result["assessment"]["felt_danger"]["verdict"]="fail"
        p=propose_model_assessment(self.context,self.brief,self.draft,**args)["packet"]
        self.assertEqual(p["status"],"model_rejected")
        self.assertEqual(p["failed"],["felt_danger"])
        self.assertFalse(p["world_changed"])
        result["draft_hash"]="wrong"
        with self.assertRaisesRegex(ValueError,"another draft"):
            propose_model_assessment(self.context,self.brief,self.draft,**args)
