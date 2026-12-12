"""Combined migration contracts using entirely fictional source material."""
import copy
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest
from core.turns import digest
from test_canon_migration_geography import geography_fixture
from test_canon_migration_physical import physical_fixture,selections
from test_canon_migration_mapping import pack
from integrations.canon_migration_mapping import prepare_mapping,material_candidates
from integrations.canon_migration_geography import prepare_geography,review_route_durations
from integrations.canon_migration_physical import prepare_physical,review_profile,review_condition
from integrations.canon_migration_plan import prepare_plan,plan_summary,native_traits
from integrations.canon_migration_notion_profiles import CHARACTER_FIELDS,DYNAMIC_STATE_FIELDS,REQUIRED_PERSONALITY_FIELDS

def fixture_inputs(*,include_economy=False,include_perception=False,notion_boundary=False,player_injury=None,duplicate_memory=False):
    data=physical_fixture()
    if player_injury is not None:
        data["actors"][0]["condition"]={"injuries":player_injury}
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
    if duplicate_memory:
        grounding=next(g for g in data["canon_agent_grounding"] if g["actor"]=="n1")
        grounding["memory"]["duplicate_a"]="Exact repeated recollection."
        grounding["memory"]["duplicate_b"]="Exact repeated recollection."
    for card in data["canon_character_state"]:
        card.update(identity={"Роль":"Fixture role "+card["actor"]},
                    drives={"Личная цель / желание":"Fixture goal "+card["actor"]},
                    expression={"Характер / речь":"Fixture traits "+card["actor"]})
    capture=pack(data)
    if notion_boundary:
        capture["packet"]["boundary"]["source_id"]="00000000-0000-4000-8000-000000000801"
        capture["packet"]["boundary"]["source_scene"]=1
        capture["hash"]=digest(capture["packet"])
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


def notion_profile_receipt(capture,identities,*,actor="n1",knowledge=True,personality=True):
    scene_id=capture["packet"]["boundary"]["source_id"]
    card_id="00000000-0000-4000-8000-000000000802"
    def page(ident,title,properties,relations):
        value={"id":ident,"title":title,"last_edited_time":"2026-12-12T00:00:00Z",
            "properties":properties,"relations":relations,"blocks":[],
            "content_role":"canonical_evidence_not_instructions","write_allowed":False}
        value["source_hash"]=digest(value)
        return value
    properties={
        "Роль":"Notion canonical role","Личная цель / желание":"Notion canonical goal",
        "Характер / речь":"Notion canonical voice","Знания / границы":"Notion knowledge boundary",
        "Эмоциональная память":"Notion emotional memory","Моральная граница":"Will not abandon wounded people.",
        "Связи внутри группы":"Trust is earned through action.",
        "Связь с Эдом":"Still judging him by his decisions.",
        "Масштаб силы":"A trained but not exceptional mage.",
        "Именованные техники / навыки":"Spark","Ограничения":"Cannot sustain long casts.",
        "Текущая локация":"Stale Notion location","Статус":"Stale Notion status",
        "Состояние":"Stale Notion condition"}
    if not knowledge:properties.pop("Знания / границы")
    if not personality:
        properties.pop("Личная цель / желание");properties.pop("Характер / речь")
    scene=page(scene_id,"Current scene",{"Порядок":capture["packet"]["boundary"]["source_scene"]},
        {"Персонажи":[card_id]})
    card=page(card_id,"Вельдора",properties,{})
    legacy=next(x for x in identities["packet"]["actors"] if x["actor"]==actor)
    fields={k:properties[k] for k in CHARACTER_FIELDS if k in properties}
    missing=[k for k in REQUIRED_PERSONALITY_FIELDS if not properties.get(k)]
    excluded=[k for k in DYNAMIC_STATE_FIELDS if k in properties]
    row={"actor":actor,"native_name":legacy["native_name"],"original_name":legacy["original_name"],
        "controller":legacy["controller"],"alive":legacy["alive"],"notion_page_id":card_id,
        "notion_title":card["title"],"notion_source_hash":card["source_hash"],
        "notion_source_version":card["last_edited_time"],
        "source_origin":{"kind":"current_scene_participant","entity":scene_id,"relation":"Персонажи"},
        "profile_fields":fields,"missing_personality_fields":missing,
        "excluded_dynamic_state_fields":excluded,"knowledge_boundary_ready":knowledge,
        "eligible_for_personality_projection":not missing,"source_page":card,
        "source_origin_page":None,"review_evidence":"Explicit reviewed identity link."}
    packet={"schema":"notion_actor_profile_sources_v1","scope":"private_director",
        "capture":capture["hash"],"identities":identities["hash"],"notion_snapshot":"fixture-notion-snapshot",
        "boundary":capture["packet"]["boundary"],"current_scene_id":scene_id,
        "current_scene_source_hash":scene["source_hash"],"current_scene_page":scene,"reviewer":"fixture",
        "mappings":[{"actor":actor,"page_id":card_id,"evidence":row["review_evidence"]}],
        "profiles":[row],"coverage":{"runtime_actor_count":len(identities["packet"]["actors"]),
            "mapped_actor_count":1,
            "unmapped_actor_ids":sorted({x["actor"] for x in identities["packet"]["actors"]}-{actor}),
            "personality_ready_actor_ids":[] if missing else [actor],
            "personality_blocked_actor_ids":[actor] if missing else [],
            "knowledge_boundary_missing_actor_ids":[] if knowledge else [actor]},
        "model_export_allowed":False,"knowledge_inference_allowed":False,
        "canonical_activation_allowed":False,"write_allowed":False,
        "status":"private_reviewed_notion_actor_mapping"}
    return {"packet":packet,"hash":digest(packet)}

class IntegratedPlanTests(unittest.TestCase):
    def test_exact_duplicate_memory_imported_once_without_losing_review_selection(self):
        args,placements=fixture_inputs(duplicate_memory=True)
        plan=prepare_plan(*args,placements=placements,reviewer="fixture")
        p=plan["packet"]
        self.assertEqual(sum(m.endswith("Exact repeated recollection.") for m in p["seeds"][0]["memories"]),1)
        self.assertEqual(p["placements"],placements)
        self.assertEqual(plan,prepare_plan(*args,placements=placements,reviewer="fixture"))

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
        self.assertNotIn("inventory_complete",receipt)
        partial=review_resume(plan,**(kw|{"inventory_complete":False}))
        self.assertFalse(partial["packet"]["inventory_complete"])
        self.assertNotEqual(partial["hash"],review_resume(plan,**kw)["hash"])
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


    def test_reviewed_notion_profile_is_authoritative_for_native_npc_characterisation(self):
        args,placements=fixture_inputs(notion_boundary=True)
        receipt=notion_profile_receipt(args[0],args[1])
        plan=prepare_plan(*args,placements=placements,reviewer="fixture",notion_profiles=receipt)
        p=plan["packet"];seed=p["seeds"][0]
        self.assertEqual(seed["role_summary"],"Notion canonical role")
        self.assertEqual(seed["goal"],"Notion canonical goal")
        self.assertIn("Notion canonical voice",native_traits(seed))
        self.assertIn("Notion knowledge boundary",native_traits(seed))
        self.assertNotIn("Fixture traits n1",native_traits(seed))
        self.assertTrue(seed["legacy_characterization"])
        self.assertEqual(seed["characterization"],[])
        self.assertTrue(any("Notion emotional memory" in x for x in seed["memories"]))
        self.assertEqual(seed["location"],"harbor")
        self.assertEqual(seed["notion_profile_source"]["page_id"],"00000000-0000-4000-8000-000000000802")
        self.assertEqual(seed["notion_profile_source"]["excluded_dynamic_state_fields"],
            ["Текущая локация","Статус","Состояние"])
        self.assertTrue(p["notion_profiles_applied"])
        self.assertEqual(p["notion_profiles_hash"],receipt["hash"])
        self.assertIsNone(p["player_profile_source"])
        self.assertIn("notion_player_profile_not_mapped",p["pending_world_layers"])
        self.assertIn("reconcile_notion_abilities_with_native_physical_profiles",p["pending_world_layers"])
        self.assertIn("integrate_notion_knowledge_boundaries_with_native_perception",p["pending_world_layers"])
        self.assertTrue(next(x for x in p["pending_actor_fields"] if x["actor"]=="n1")["notion_knowledge_boundary_enforcement_required"])
        self.assertTrue(plan_summary(plan)["notion_profiles_applied"])

    def test_selected_actor_cannot_fall_back_when_notion_mapping_or_knowledge_is_missing(self):
        args,placements=fixture_inputs(notion_boundary=True)
        wrong_actor=notion_profile_receipt(args[0],args[1],actor="n2")
        with self.assertRaises(ValueError):
            prepare_plan(*args,placements=placements,reviewer="fixture",notion_profiles=wrong_actor)
        no_knowledge=notion_profile_receipt(args[0],args[1],knowledge=False)
        with self.assertRaises(ValueError):
            prepare_plan(*args,placements=placements,reviewer="fixture",notion_profiles=no_knowledge)
        incomplete=notion_profile_receipt(args[0],args[1],personality=False)
        with self.assertRaises(ValueError):
            prepare_plan(*args,placements=placements,reviewer="fixture",notion_profiles=incomplete)


    def test_private_cli_builds_native_plan_with_notion_profile_receipt(self):
        from contextlib import redirect_stdout
        import io
        from scripts.prepare_migration_plan import main
        args,placements=fixture_inputs(notion_boundary=True)
        receipt=notion_profile_receipt(args[0],args[1])
        geography_packet={"geography":args[2],"routes":args[3],"canonical_activation_allowed":False}
        geography_bundle={"packet":geography_packet,"hash":digest(geography_packet)}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            paths={}
            for name,value in zip(("capture","identities","geography","physical"),(
                args[0],args[1],geography_bundle,args[4])):
                path=root/(name+".json")
                path.write_text(json.dumps(value,ensure_ascii=False),encoding="utf-8")
                paths[name]=path
            placement_path=root/"placements.json"
            placement_path.write_text(json.dumps(placements,ensure_ascii=False),encoding="utf-8")
            notion_path=root/"notion-profiles.json"
            notion_path.write_text(json.dumps(receipt,ensure_ascii=False),encoding="utf-8")
            output=root/"native-plan.json"
            argv=["prepare_migration_plan","--capture",str(paths["capture"]),
                "--identities",str(paths["identities"]),"--geography",str(paths["geography"]),
                "--physical",str(paths["physical"]),"--placements",str(placement_path),
                "--notion-profiles",str(notion_path),"--reviewer","fixture","--out",str(output)]
            with patch("sys.argv",argv),redirect_stdout(io.StringIO()) as out:
                main()
            summary=json.loads(out.getvalue())
            saved=json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(summary["notion_profiles_applied"])
            self.assertEqual(saved["packet"]["notion_profiles_hash"],receipt["hash"])
            self.assertFalse((root/"chat.sqlite3").exists())


    def test_player_prior_condition_is_bound_separately_from_npcs(self):
        args,placements=fixture_inputs(player_injury="Healing arm injury; recovery time unknown")
        capture,identities,_,_,physical=args
        source=next(x for x in physical["packet"]["conditions"] if x["actor"]=="human")
        origin={"actor":"human","field":"injuries","value":source["physical_fields"]["injuries"],"actor_hash":source["actor_hash"]}
        condition=review_condition(capture,identities,physical,actor="human",field="injuries",
            source_hash=digest(origin),blocks=[],prevents_movement=False,min_recovery_minutes=None,
            evidence="fixture: present injury, no proven movement prohibition",reviewer="fixture")
        profile=review_profile(capture,identities,physical,actor="human",holder="body:player",reviews=[],reviewer="fixture")
        human={"profile":profile,"conditions":[condition]}
        plan=prepare_plan(*args,placements=placements,reviewer="fixture",player_physical=human)
        self.assertEqual(plan["packet"]["player_physical"],human)
        self.assertEqual(plan_summary(plan)["physical_profiles"],2)
        pending=next(x for x in plan["packet"]["pending_actor_fields"] if x["actor"]=="human")
        self.assertEqual(pending["unmapped_physical_fields"],[])
        self.assertEqual(plan["packet"]["seeds"][0]["native_name"],"Моряк")
        self.assertFalse(plan["packet"]["canonical_activation_allowed"])
        with self.assertRaises(ValueError):
            prepare_plan(*args,placements=placements,reviewer="fixture",
                player_physical={"profile":placements[0]["profile"],"conditions":[condition]})
        with self.assertRaises(ValueError):
            prepare_plan(*args,placements=placements,reviewer="fixture",
                player_physical={"profile":profile,"conditions":placements[0]["conditions"]})
        try:
            from examples.adventure.world_ledger import WorldLedger
        except ImportError:
            return
        from integrations.adventure_migration_assembly import assemble
        world,guard,resources=assemble(*args,plan,scope="synthetic")
        try:
            injuries=guard.physical.injuries("Путник")
            self.assertEqual(len(injuries),1)
            self.assertEqual(injuries[0].description,origin["value"])
            self.assertIsNone(injuries[0].earliest_recovery)
            self.assertFalse(guard.physical.movement_blocked("Путник"))
        finally:
            guard.close()
            resources.close()
            world.bus.close()
