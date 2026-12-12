"""Private native rehearsal publication, not canonical game activation.

Reuse the existing Adventure/Talemate approval and narrative readout.
No provider execution, automatic approval or independent world generator.
"""
import json
from hashlib import sha256
from local_web.store import message
from local_web.world import packet as world_packet

def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)

def prepare_publication(bundle,*,base,action,previous=None):
    from integrations.adventure_turn_review import validate_approval
    from integrations.adventure_talemate_checkpoint import validate_session,validate_segment_extension
    from integrations.adventure_talemate_scene import approved_readout
    required={"candidate","approval","pair","narrative","reference"}
    if not isinstance(bundle,dict) or not required<=set(bundle) or set(bundle)-required-{"quality"}:
        raise ValueError("Exact reviewed native publication bundle required")
    # All source material stays local, including private scene/agent memory.
    raw=encode(bundle)
    if len(raw.encode("utf-8"))>64*1024*1024:
        raise ValueError("Private rehearsal bundle exceeds supported size")
    candidate,approval,pair=(bundle[k] for k in ("candidate","approval","pair"))
    checked=validate_approval(candidate,approval,base)
    data=validate_segment_extension(pair,base)
    old=validate_session(base)["turns"] if base is not None else []
    if (data["world"]!=candidate["packet"]["world"]
        or data["turns"]!=[*old,checked["turn"]]
        or candidate["packet"]["action"]!=action):
        raise ValueError("Native publication does not match the exact queued action and prior save")
    if previous is not None and "quality" in previous and "quality" not in bundle:
        raise ValueError("Cannot downgrade established saga quality chain")
    if "quality" in bundle:
        from local_web.native_quality import validate_quality
        if previous is not None and previous["pair"]!=base:
            raise ValueError("Quality predecessor differs from native base")
        readout=validate_quality(bundle,base=base,previous=previous)
    else:
        readout=approved_readout(pair,bundle["narrative"])
    if readout["player_action"]!=action or readout["scope"]!="synthetic":
        raise ValueError("Narrative readout differs from queued human action")
    ref=bundle["reference"]
    public=world_packet(ref)
    if ref["source"]=="Текущий тестовый мир Concordia":
        from local_web.native_review import fixture_reference
        from local_web.story_routes import scene_reference,PHYSICAL_PROJECTION
        turn=data["turns"][-1]
        version=2 if ref["reviewer"]==PHYSICAL_PROJECTION else 1
        if ref!=scene_reference(pair,turn,fixture_reference(turn),version=version):
            raise ValueError("Story scene projection differs from committed native state")
    if (ref["scope"]!="fixture" or ref["hero"]["name"]!=data["turns"][-1]["packet"]["viewer"]):
        raise ValueError("Native rehearsal requires matching explicitly synthetic public reference")
    # Only reviewed prose blocks, not raw journal/IDs/private checkpoint,
    # are used as chat text. World-reference content still requires trusted
    # semantic review; a hash does not prove that secrets were omitted.
    reply=message("\n\n".join(b["text"] for b in readout["blocks"]))
    return {"bundle_digest":sha256(raw.encode("utf-8")).hexdigest(),"pair_digest":pair["sha256"],
        "revision":readout["revision"],"reply":reply,"world":public,"private_json":raw}


def restored_boundary(saved):
    """Validate the stopped migrated checkpoint, without loading a model."""
    from core.turns import digest
    from integrations.adventure_migration_perception import _local
    if (not isinstance(saved,dict) or saved.get("status") not in
        ("native_restored_initial_session","native_restored_local_candidate")
        or saved.get("canonical_activation_allowed") is not False):
        raise ValueError("Expected restored local session, not fixture")
    plan=saved["plan"]
    binding=saved["encounter_binding"]
    if (digest(plan["packet"])!=plan["hash"] or digest(binding["packet"])!=binding["hash"]
        or binding["packet"]["plan"]!=plan["hash"]):
        raise ValueError("Changed migrated encounter")
    checkpoint,world=_local(saved["checkpoint"],plan,"synthetic")
    if (checkpoint["resume"]!=saved["resume"]["hash"]
        or digest(saved["resume"]["packet"])!=saved["resume"]["hash"]
        or checkpoint.get("astra_director_profile",{}).get("scope")!="story-director"):
        raise ValueError("Expected recovered Astra-only native boundary")
    return checkpoint,world


def restored_reference(saved,revision,*,description=None):
    """Only public labels and known local position, never private actor cards."""
    p,w=restored_boundary(saved)
    from integrations.adventure_local_cast import cast_policy
    policy=cast_policy(saved["encounter_binding"]["packet"],p.get("generated_cast",[]),p.get("revealed_names",[]))
    people=[]
    for i,a in enumerate(policy["review"]["packet"]["actors"]):
        if a["access"] not in ("same_room","adjacent_visible"):continue
        row=w["npcs"].get(a["native_name"])
        if row is None or row["location_id"]!=w["player_location_id"]:continue
        people.append({"id":"local-"+str(i+1),"name":a["public_label"],
            "description":None,"last_seen":None})
    location=w["locations"][w["player_location_id"]]["name"]
    boundary=saved["plan"]["packet"]["boundary"]
    desc=description or boundary["endpoint"]
    if len(desc)>4000:desc=desc[:3997]+"..."
    status=w["player_status"]
    try:
        condition=json.loads(status)
        status=condition.get("injuries") if isinstance(condition,dict) else None
    except (ValueError,TypeError):
        status=None
    return {"schema":1,"scope":"reviewed_reference","revision":revision,
        "reviewer":"Local restored encounter; shared Astra director",
        "source":"Восстановленная сцена Notion / Concordia",
        "scene":{"title":"Сцена "+str(boundary["source_scene"]),
            "date":None,"place":location,"description":desc,"mood":"neutral",
            "present":[a["id"] for a in people]},
        "hero":{"name":p["player"],"condition":status,
            "inventory":w["player_inventory"] if p.get("inventory_complete",True) else None,
            "abilities":None},
        "people":people,"places":[{"id":"local-place","name":location,
            "description":None,"kind":"other"}],"routes":[],"chronology":[]}


def prepare_restored_publication(saved,*,base,action,revision):
    from core.turns import digest
    from integrations.canon_migration_perception import _contains_identity,local_known_name_policy,discover_local_names
    from integrations.adventure_talemate_checkpoint import match_journal_extension
    old,previous=restored_boundary(base)
    new,current=restored_boundary(saved)
    if (saved["status"]!="native_restored_local_candidate"
        or saved.get("previous_checkpoint")!=base["checkpoint"]["hash"]
        or saved["plan"]!=base["plan"] or saved["encounter_binding"]!=base["encounter_binding"]
        or new["resume"]!=old["resume"] or new["minute"]<old["minute"]
        or saved["step"].get("action")!=action):
        raise ValueError("Restored candidate differs from the exact queued step")
    projection=saved["projection"];q=projection["packet"]
    archive=saved["talemate"];a=archive["packet"]
    if (digest(q)!=projection["hash"] or q["base"]!=base["checkpoint"]["hash"]
        or q["candidate"]!=saved["checkpoint"]["hash"]
        or q["binding"]!=saved["encounter_binding"]["hash"]
        or digest(a)!=archive["hash"] or a["checkpoint"]!=saved["checkpoint"]["hash"]
        or a["projection"]!=projection["hash"] or a["viewer"]!=new["player"]
        or a["minute"]!=new["minute"] or a["canonical_activation_allowed"] is not False):
        raise ValueError("Local projection or Talemate archive differs")
    prior=previous["narrative_log"]
    added=match_journal_extension(prior,current["narrative_log"]) if prior else current["narrative_log"]
    human=[e["text"] for e in added if e["kind"]=="player_action"]
    if human!=([action] if action is not None else []):
        raise ValueError("Unexpected human action in restored native journal")
    visible=q["visible"]
    from integrations.adventure_local_cast import validate_cast_extension,cast_policy
    source_policy=saved["encounter_binding"]["packet"]
    cast=validate_cast_extension(old.get("generated_cast",[]),new.get("generated_cast",[]),current,source_policy)
    policy=cast_policy(source_policy,cast)
    revealed=discover_local_names(policy,added,q.get("decisions",[]),old.get("revealed_names",[]))
    if revealed!=new.get("revealed_names",[]):raise ValueError("Unestablished local name discovery")
    effective=local_known_name_policy(policy,revealed)
    if any(_contains_identity(t,h) for t in visible for h in effective["hidden"]):
        raise ValueError("Hidden identity in player-facing text")
    if not visible:raise ValueError("No visible consequence; keep last playable boundary")
    reply=message("\n\n".join(visible))
    reference=restored_reference(saved,revision,description=reply)
    world=world_packet(reference)
    bundle={"pair":saved,"reference":reference,"restored_local":True}
    raw=encode(bundle)
    if len(raw.encode("utf-8"))>64*1024*1024:raise ValueError("Restored local publication exceeds supported size")
    return {"revision":revision,"reply":reply,"world":world,
        "pair_digest":saved["checkpoint"]["hash"],"bundle_digest":sha256(raw.encode("utf-8")).hexdigest(),
        "private_json":raw}
