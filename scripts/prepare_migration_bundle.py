"""One private source capture and projection pass; never activates canon.

Consumes the existing boundary/history/encounter review ZIP. All outputs
remain outside Git. Existing semantic reviews are used; unresolved
placements, inventory, durations and capability costs are not guessed.
"""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile
from integrations.postgres_migration_source import validate_capture,audit_actor_links
from scripts.native_turn import write_new

FILES=("boundary.json","live_history_documents.json","encounter_draft.json")

def read_drafts(path):
    with ZipFile(path) as archive:
        result={}
        for name in FILES:
            items=[i for i in archive.infolist() if i.filename==name]
            if len(items)!=1 or items[0].file_size>2_000_000:
                raise ValueError("Missing, duplicate or oversized review document: "+name)
            with archive.open(items[0]) as f:
                result[name]=json.loads(f.read().decode("utf-8-sig"))
    boundary=result["boundary.json"]
    history=result["live_history_documents.json"]
    encounter=result["encounter_draft.json"]
    if (set(history)!={"boundary","documents"} or set(encounter)!={"boundary","actors"}
        or history["boundary"]!=boundary or encounter["boundary"]!=boundary):
        raise ValueError("Review archive contains mixed source boundaries")
    return boundary,history["documents"],encounter

def merge_history_documents(documents,additional):
    """Reuse exact reviewed input documents; never silently replace a version."""
    if not isinstance(documents,list) or not isinstance(additional,list):
        raise ValueError("Expected historical document collections")
    merged={}
    for doc in [*documents,*additional]:
        if not isinstance(doc,dict) or not isinstance(doc.get("source_id"),str):
            raise ValueError("Historical document missing source identity")
        sid=doc["source_id"]
        if sid in merged and merged[sid]!=doc:
            raise ValueError("Conflicting historical documents for source "+sid)
        merged.setdefault(sid,doc)
    return list(merged.values())


def projections(capture,documents,encounter,*,reviewer,emit,notion_memory=None):
    """Emit independent exact private mappings and report unresolved stages."""
    from integrations.canon_migration_mapping import prepare_mapping,mapping_summary,personal_material_catalog
    from integrations.canon_migration_geography import prepare_geography,geography_summary
    from integrations.canon_migration_physical import prepare_physical,physical_summary
    from integrations.canon_migration_economy import prepare_economy
    from integrations.canon_migration_live_sources import prepare_live_history
    from integrations.canon_migration_history import inventory
    from integrations.canon_migration_player import player_source
    from integrations.canon_migration_perception import bind_source_draft
    p=validate_capture(capture)
    audit_actor_links(capture)
    if encounter["boundary"]!=p["boundary"]:
        raise ValueError("Encounter draft belongs to another capture")
    tables={s["table"]:s["rows"] for s in p["sections"]}
    actors=[a for a in tables["actors"] if a["world"]==p["boundary"]["world"]]
    report={"capture":capture["hash"],"boundary":p["boundary"],"stages":{},
        "pending":["review_exact_history_versions_and_passages","review_player_inventory_and_status",
            "review_actor_placement_and_personal_material","review_ability_costs_and_conditions",
            "review_travel_durations_and_native_geography","review_economic_units_and_cadence",
            "assemble_native_plan","real_model_qualification"],
        "canonical_activation_allowed":False}
    results={}
    def stage(name,fn,*,deps=()):
        missing=[k for k in deps if k not in results]
        if missing:
            report["stages"][name]={"status":"blocked","depends_on":missing}
            return
        try:
            value=fn()
        except (ValueError,KeyError,TypeError) as exc:
            # Private report retains diagnostic details. No source text is
            # printed to the terminal or sent to external CI/artifacts.
            report["stages"][name]={"status":"needs_review","error":type(exc).__name__+": "+str(exc)}
            return
        emit(name+".json",value)
        results[name]=value
        report["stages"][name]={"status":"prepared"}
    stage("identities",lambda:prepare_mapping(capture,
        identities={a["id"]:a["name"] for a in actors},reviewer=reviewer))
    if notion_memory is not None:
        from integrations.canon_migration_notion_profiles import prepare_bound_profiles,profile_summary
        stage("notion_profiles",lambda:prepare_bound_profiles(capture,results["identities"],notion_memory,
            reviewer=reviewer),deps=("identities",))
        if "notion_profiles" in results:
            report["stages"]["notion_profiles"]["summary"]=profile_summary(results["notion_profiles"])
    stage("geography",lambda:prepare_geography(capture,reviewer=reviewer))
    stage("physical",lambda:prepare_physical(capture,results["identities"],reviewer=reviewer),deps=("identities",))
    stage("economy",lambda:prepare_economy(capture,results["geography"],reviewer=reviewer),deps=("geography",))
    if documents:
        stage("live_history",lambda:prepare_live_history(capture,documents=documents,reviewer=reviewer))
    else:
        report["stages"]["live_history"]={"status":"not_supplied"}
    # A missing or invalid optional supplement must not prevent examination
    # of the already captured historical archive. Report the scope explicitly.
    stage("history_inventory",lambda:inventory(capture,live_supplement=results.get("live_history")))
    if "history_inventory" in results:
        report["stages"]["history_inventory"]["coverage"]=(
            "capture_and_live_supplement" if "live_history" in results else "capture_only")
        report["stages"]["history_inventory"]["version_count"]=len(results["history_inventory"]["packet"]["versions"])
    stage("player_source",lambda:player_source(capture))
    def encounter_review():
        source,review=bind_source_draft(capture,results["identities"],encounter,reviewer=reviewer)
        return {"source":source,"review":review}
    stage("encounter_review",encounter_review,deps=("identities",))
    stage("personal_material_candidates",lambda:personal_material_catalog(capture,
        results["identities"]),deps=("identities",))
    if "personal_material_candidates" in results:
        catalog=results["personal_material_candidates"]
        report["stages"]["personal_material_candidates"].update(
            ready_actor_count=len(catalog["actors"]),
            pending_actor_count=len(catalog["pending_actors"]),
            coverage="partial" if catalog["pending_actors"] else "all_living_npcs")
    for k,fn in (("identities",mapping_summary),("geography",geography_summary),("physical",physical_summary)):
        if k in results:
            report["stages"][k]["summary"]=fn(results[k])
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draft-archive",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path,help="New private directory outside the checkout")
    parser.add_argument("--reviewer",required=True)
    parser.add_argument("--canon-world",default="chronicles")
    parser.add_argument("--capture",type=Path,help="Reuse an already captured exact private snapshot instead of DB")
    parser.add_argument("--notion-data",type=Path,help="Existing private local Notion memory directory")
    parser.add_argument("--notion-selections",type=Path,help="Private JSON list of exact historical excerpt selections")
    a=parser.parse_args()
    if (a.notion_data is None)!=(a.notion_selections is None):
        parser.error("Provide --notion-data and --notion-selections together")
    root=Path(__file__).resolve().parents[1]
    archive=a.draft_archive.resolve()
    target=a.out.resolve()
    existing=a.capture.resolve() if a.capture else None
    notion_paths=[a.notion_data.resolve(),a.notion_selections.resolve()] if a.notion_data else []
    if any(v.is_relative_to(root) for v in (archive,target,*([existing] if existing else []),*notion_paths)) or target.exists():
        parser.error("Use private inputs outside the checkout and a new output directory")
    if not a.reviewer.strip() or len(a.reviewer)>500:
        parser.error("Explicit reviewer required")
    boundary,docs,encounter=read_drafts(archive)
    if notion_paths:
        from local_web.canon_memory import load,migration_documents
        if notion_paths[1].stat().st_size>8*1024*1024:
            parser.error("Notion selection document too large")
        selections=json.loads(notion_paths[1].read_text(encoding="utf-8-sig"))
        docs=merge_history_documents(docs,migration_documents(load(notion_paths[0]),boundary,selections))
    if existing is None:
        from scripts.capture_migration_source import capture_current
        capture,_,_=capture_current(boundary,canon_world=a.canon_world)
    else:
        capture=json.loads(existing.read_text(encoding="utf-8-sig"))
        p=validate_capture(capture)
        if p["boundary"]!=boundary or p["canon_world"]!=a.canon_world:
            raise ValueError("Private capture belongs to another reviewed source")
    target.mkdir(mode=0o700,parents=True,exist_ok=False)
    write_new(target/"capture.json",capture)
    report=projections(capture,docs,encounter,reviewer=a.reviewer,
        emit=lambda name,value:write_new(target/name,value))
    write_new(target/"report.json",report)
    print(json.dumps({"capture":capture["hash"],"stages":{k:v["status"] for k,v in report["stages"].items()},
        "canonical_activation_allowed":False}))

if __name__=="__main__":
    main()
