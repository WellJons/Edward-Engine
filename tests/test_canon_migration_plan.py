"""Combined migration contracts using entirely fictional source material."""
import copy
import unittest
from core.turns import digest
from test_canon_migration_geography import geography_fixture
from test_canon_migration_physical import physical_fixture,selections
from test_canon_migration_mapping import pack
from integrations.canon_migration_mapping import prepare_mapping,material_candidates
from integrations.canon_migration_geography import prepare_geography,review_route_durations
from integrations.canon_migration_physical import prepare_physical,review_profile,review_condition
from integrations.canon_migration_plan import prepare_plan,plan_summary

def fixture_inputs(*,include_economy=False,include_perception=False):
    data=physical_fixture()
    geography=geography_fixture()
    for k in ("places","factions","canon_place_bindings","canon_polity_bindings","canon_world_calibrations",
              "live_polity_models","affiliations","canon_polity_constituents","travel_routes","journeys","canon_travel_memories"):
        data[k]=geography[k]
    if include_economy:
        from test_canon_migration_economy import inputs
        economy_capture,_,_,_=inputs()
        by_table={s["table"]:s["rows"] for s in economy_capture["packet"]["sections"]}
        for k in ("factions","canon_polity_bindings","live_polity_models"):
            data[k]=by_table[k]
    data["canon_world_records"]+=geography["canon_world_records"]
    data["travel_routes"]=[]
    data["actors"][2]["location"]="unconfirmed:clerk"
    if include_perception:
        data["actors"][1].setdefault("condition",{}).update(name_disclosed_to_ed=False,location_detail="fixture room")
        data["canon_agent_grounding"][0]["speech_mode"]="ancient_language"
    for card in data["canon_character_state"]:
        card.update(identity={"Роль":"Fixture role "+card["actor"]},
                    drives={"Личная цель / желание":"Fixture goal "+card["actor"]},
                    expression={"Характер / речь":"Fixture traits "+card["actor"]})
    capture=pack(data)
    identities=prepare_mapping(capture,identities={"human":"Путник","n1":"Моряк","n2":"Писарь"},reviewer="fixture")
    geo=prepare_geography(capture,reviewer="fixture")
    routes=review_route_durations(capture,geo,locations={"harbor":"harbor","hill":"hill"},reviews=[],reviewer="fixture")
    physical=prepare_physical(capture,identities,reviewer="fixture")
    a=next(x for x in identities["packet"]["actors"] if x["actor"]=="n1")
    material=material_candidates(capture,identities,actor="n1")
    profile=review_profile(capture,identities,physical,actor="n1",holder="body:sailor",reviews=selections(physical),reviewer="fixture")
    condition=next(x for x in physical["packet"]["conditions"] if x["actor"]=="n1")
    h=digest({"actor":"n1","field":"physical_condition","value":condition["physical_fields"]["physical_condition"],"actor_hash":condition["actor_hash"]})
    prior=review_condition(capture,identities,physical,actor="n1",field="physical_condition",source_hash=h,
        blocks=["spark"],prevents_movement=False,min_recovery_minutes=None,evidence="fixture current limitation",reviewer="fixture")
    placements=[{"actor":"n1","card_hash":a["card_hash"],"location":"harbor",
        "claim_hashes":[digest(c) for c in a["known_claim_candidates"]],
        "material_hashes":[digest(c) for c in material["packet"]["candidates"]],
        "profile":profile,"conditions":[prior],"evidence":"fixture source placement"}]
    return (capture,identities,geo,routes,physical),placements

class IntegratedPlanTests(unittest.TestCase):
    def test_exact_combined_plan_retains_every_actor(self):
        args,placements=fixture_inputs()
        plan=prepare_plan(*args,placements=placements,reviewer="fixture")
        p=plan["packet"]
        summary=plan_summary(plan)
        self.assertEqual(summary["actors"],3)
        self.assertEqual(summary["dispositions"],{"human_boundary":1,"reviewed_detached_npc":1,"unresolved_location":1})
        self.assertEqual(p["player"],"Путник")
        seed=p["seeds"][0]
        self.assertEqual(seed["native_name"],"Моряк")
        self.assertEqual(seed["goal"],"Fixture goal n1")
        self.assertIn("ONLY_A_FLASH",str(seed["memories"]))
        self.assertNotIn("FULL_HIDDEN_CAUSE",str(seed))
        self.assertNotIn("OTHER_ACTOR_SECRET",str(seed))
        self.assertEqual(seed["profile"]["packet"]["profile"]["abilities"]["revive"]["status"],"forbidden")
        self.assertFalse(summary["canonical_activation_allowed"])
        self.assertEqual(summary["unmapped_capabilities"],0)
        self.assertEqual(summary["unmapped_physical_fields"],2)
        self.assertEqual(summary["unselected_claim_candidates"],1)
        self.assertIn("actual_native_simulation",p["pending_world_layers"])
        self.assertIn("player_inventory_and_physical_state",p["pending_world_layers"])
    def test_mixed_source_duplicate_or_unconfirmed_placement_rejected(self):
        args,placements=fixture_inputs()
        a=placements[0]
        for rows in ([a,a],[a|{"location":"hill"}],[a|{"card_hash":"wrong"}],[a|{"actor":"n2"}],[a|{"actor":"human"}]):
            with self.assertRaises(ValueError):
                prepare_plan(*args,placements=rows,reviewer="fixture")
        changed=copy.deepcopy(args[4])
        changed["packet"]["boundary"]["source_scene"]=99
        changed["hash"]=digest(changed["packet"])
        with self.assertRaises(ValueError):
            prepare_plan(*args[:4],changed,placements=placements,reviewer="fixture")


    def test_resume_requires_exact_explicit_inventory_status_and_observation(self):
        from integrations.adventure_migration_session import review_resume
        args,placements=fixture_inputs()
        plan=prepare_plan(*args,placements=placements,reviewer="fixture")
        kw=dict(observation="Fixture boundary; no new event.",inventory=[],status="Fixture unknown recovery",
            evidence="fixture review",reviewer="fixture",scope="synthetic")
        receipt=review_resume(plan,**kw)["packet"]
        self.assertEqual(receipt["inventory"],[])
        self.assertEqual(receipt["player_status"],kw["status"])
        self.assertEqual(receipt["boundary"],plan["packet"]["boundary"])
        self.assertFalse(receipt["canonical_activation_allowed"])
        for bad in ({"inventory":None},{"status":""},{"observation":""},{"scope":"canonical"},
                    {"inventory":["  invented whitespace  "]}):
            with self.assertRaises(ValueError):
                review_resume(plan,**(kw|bad))
        changed=copy.deepcopy(plan)
        changed["packet"]["player"]="Someone else"
        with self.assertRaises(ValueError):
            review_resume(changed,**kw)


    def test_native_traits_preserve_reviewed_personality_without_creating_memories(self):
        from integrations.canon_migration_plan import native_traits
        args,placements=fixture_inputs()
        plan=prepare_plan(*args,placements=placements,reviewer="fixture")
        seed=plan["packet"]["seeds"][0]
        self.assertIn("Fixture traits n1",native_traits(seed))
        self.assertIn("n1_OWN_GOAL",native_traits(seed))
        self.assertNotIn("n1_PERSONAL_PROMISE",native_traits(seed))
        self.assertNotIn("n1_OWN_GOAL",str(seed["memories"]))
        extra=seed|{"characterization":seed["characterization"]+[
            {"key":"fear","text":"Fear losing a sibling"},
            {"key":"boundary","text":"Will not betray a friend"},
            {"key":"voice","text":"Speaks in clipped phrases"},
            {"key":"current_concern","text":"Worried about food"}]}
        traits=native_traits(extra)
        for value in ("Fear losing a sibling","Will not betray a friend","Speaks in clipped phrases","Worried about food"):
            self.assertIn(value,traits)
