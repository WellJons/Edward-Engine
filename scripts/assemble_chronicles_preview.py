"""Assemble the actual stopped encounter using existing private projections.

No model calls, no world tick, no write to Notion/SQL. This is a structural
preview, not a playable canonical checkpoint. Unknown inventory/costs and
offscreen locations are left unresolved rather than guessed.
"""
import argparse
import json
from pathlib import Path
from core.turns import digest
from integrations.canon_migration_geography import review_route_durations
from integrations.canon_migration_physical import review_profile,review_condition
from integrations.canon_migration_plan import prepare_plan,plan_summary
from integrations.canon_migration_perception import bind_encounter
from integrations.canon_migration_mapping import material_candidates
from scripts.native_turn import write_new


def build_preview(directory,*,notion_profiles=None):
    directory=Path(directory).resolve()
    root=Path(__file__).resolve().parents[1]
    if directory.is_relative_to(root):
        raise ValueError("Keep the private migration directory outside checkout")
    def load(name):
        return json.loads((directory/(name+".json")).read_text(encoding="utf-8-sig"))
    capture,identities,geography,physical=(load(k) for k in ("capture","identities","geography","physical"))
    encounter=load("encounter_review")
    actors={x["actor"]:x for x in identities["packet"]["actors"]}
    positions={x["actor"]:x for x in geography["packet"]["positions"]}
    player=next(x for x in actors.values() if x["controller"]=="player")
    reviewer="Structural preview of reviewed stopped encounter; not canonical approval"
    # Exact original location IDs; no invented durations or edges.
    routes=review_route_durations(capture,geography,
        locations={x["id"]:x["id"] for x in geography["packet"]["places"]},reviews=[],reviewer=reviewer)
    placements=[]
    for row in encounter["review"]["packet"]["actors"]:
        if row["access"] not in ("same_room","adjacent_visible"):continue
        aid=row["actor"]
        a=actors[aid]
        pos=positions[aid]
        if not pos["native_placement_allowed"] or a["source_location"]!=player["source_location"]:
            raise ValueError("Encounter location does not match exact runtime")
        material=material_candidates(capture,identities,actor=aid)
        # Exact personal grounding and already-confirmed personal claim
        # access only. This selection is for the stopped diagnostic, not
        # an authorization to expose a private NPC profile to a shared LLM.
        placements.append({"actor":aid,"card_hash":a["card_hash"],"location":routes["packet"]["locations"][a["source_location"]],
            "claim_hashes":[digest(x) for x in a["known_claim_candidates"]],
            "material_hashes":list(dict.fromkeys(digest(x) for x in material["packet"]["candidates"])),
            "profile":None,"conditions":[],"evidence":row["evidence"]})
    if not placements:raise ValueError("No reviewed NPCs in current encounter")
    # Keep the verified current injury; no invented recovery time, body
    # loss, movement prohibition or energy cost. No capability is enabled.
    pa=next(x for x in physical["packet"]["conditions"] if x["actor"]==player["actor"])
    conditions=[]
    value=pa["physical_fields"].get("injuries")
    if isinstance(value,str) and value.strip():
        source={"actor":player["actor"],"field":"injuries","value":value,"actor_hash":pa["actor_hash"]}
        conditions.append(review_condition(capture,identities,physical,actor=player["actor"],field="injuries",
            source_hash=digest(source),blocks=[],prevents_movement=False,min_recovery_minutes=None,
            evidence="Existing stopped runtime injury; no new duration or specific prohibition established",reviewer=reviewer))
    profile=review_profile(capture,identities,physical,actor=player["actor"],holder="preview:player",
        reviews=[],reviewer=reviewer)
    plan=prepare_plan(capture,identities,geography,routes,physical,placements=placements,reviewer=reviewer,
        player_physical={"profile":profile,"conditions":conditions},notion_profiles=notion_profiles)
    binding=bind_encounter(capture,identities,plan,encounter["source"],encounter["review"],scope="synthetic")
    return (capture,identities,geography,routes,physical,plan),binding


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    a=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    target=a.out.resolve()
    if target.is_relative_to(root) or target.exists():
        parser.error("Use a new private output file outside checkout")
    profiles_path=a.data/"notion_profiles.json"
    notion_profiles=json.loads(profiles_path.read_text(encoding="utf-8-sig")) if profiles_path.is_file() else None
    args,binding=build_preview(a.data,notion_profiles=notion_profiles)
    from integrations.adventure_migration_assembly import assemble
    world,guard,resources=assemble(*args,scope="synthetic",notion_profiles=notion_profiles)
    try:
        # Store only in the private local file, never print the hidden
        # identities or personal state to the terminal.
        saved={"status":"private_structural_preview","plan":args[-1],"routes":args[3],
            "encounter_binding":binding,"world":world.to_dict(),
            "physical":guard.physical.snapshot(),"canonical_activation_allowed":False}
        write_new(target,saved)
        print(json.dumps({"status":"native_structural_assembly_ok","source_scene":args[-1]["packet"]["boundary"]["source_scene"],
            "registered_places":len(saved["world"]["locations"]),"local_npcs":len(saved["world"]["npcs"]),
            "player_conditions":len(guard.physical.injuries(args[-1]["packet"]["player"])),
            "clock_minutes":world.clock_minutes,"model_calls":0,"plan_summary":plan_summary(args[-1]),
            "canonical_activation_allowed":False},ensure_ascii=False))
    finally:
        guard.close();resources.close();world.bus.close()

if __name__=="__main__":
    main()
