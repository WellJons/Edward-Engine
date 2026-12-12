"""Combine the existing private migration projections without a new world model.

Every source actor has a disposition. Only explicitly reviewed living NPCs
in registered locations can become diagnostic roster seeds. Other actors
remain in the immutable source, never silently dropped or teleported.
"""
from __future__ import annotations
from core.turns import digest
from integrations.canon_migration_mapping import (prepare_mapping,review_actor_claims,
    material_candidates,review_actor_material,_seal)
from integrations.canon_migration_geography import prepare_geography,review_route_durations
from integrations.canon_migration_physical import prepare_physical,review_profile,review_condition

def prepare_plan(capture,identities,geography,routes,physical,*,placements,reviewer):
    """One exact input revision and explicit per-actor reviewed placement.

    Native fields are projections from the old personal card and the
    independently reviewed material. Never seed the complete GM catalog.
    This is still a noncanonical, stopped structural rehearsal.
    """
    if not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500:
        raise ValueError("Explicit integration reviewer required")
    i,g,r,p=(x["packet"] for x in (identities,geography,routes,physical))
    if (identities!=prepare_mapping(capture,identities=i["identities"],reviewer=i["reviewer"])
        or geography!=prepare_geography(capture,reviewer=g["reviewer"])
        or routes!=review_route_durations(capture,geography,locations=r["locations"],
            reviews=r["reviewed"],reviewer=r["reviewer"])
        or physical!=prepare_physical(capture,identities,reviewer=p["reviewer"])):
        raise ValueError("All migration projections must match the same source")
    if not isinstance(placements,list):
        raise ValueError("Explicit reviewed placement list required")
    actors={a["actor"]:a for a in i["actors"]}
    positions={a["actor"]:a for a in g["positions"]}
    player=next(a for a in actors.values() if a["controller"]=="player")
    tables={s["table"]:s["rows"] for s in capture["packet"]["sections"]}
    cards={c["actor"]:c for c in tables["canon_character_state"] if c["world"]==i["boundary"]["world"]}
    selected={}
    holders=set()
    for review in placements:
        if not isinstance(review,dict) or set(review)!={"actor","card_hash","location","claim_hashes",
            "material_hashes","profile","conditions","evidence"}:
            raise ValueError("Exact reviewed placement shape required")
        aid=review["actor"]
        a=actors.get(aid)
        pos=positions.get(aid)
        if (a is None or aid in selected or a["controller"]!="world" or a["alive"] is not True
            or a["issues"] or not pos["native_placement_allowed"]
            or review["location"]!=r["locations"][pos["source_location"]]
            or review["card_hash"]!=a["card_hash"] or not isinstance(review["evidence"],str)
            or not review["evidence"].strip() or len(review["evidence"])>2000):
            raise ValueError("Actor cannot be placed from this source review")
        card=cards[aid]
        if digest(card)!=a["card_hash"]:
            raise ValueError("Changed personal card")
        def field(section,key):
            v=card.get(section,{}).get(key)
            if not isinstance(v,str) or not v.strip() or len(v)>12000:
                raise ValueError("Required personal card field needs source review: "+key)
            return v
        # These exact old card fields are reviewed by placement card_hash.
        role=field("identity","Роль")
        goal=field("drives","Личная цель / желание")
        traits=field("expression","Характер / речь")
        claims=review_actor_claims(capture,identities,actor=aid,
            reviewed_hashes=review["claim_hashes"],reviewer=reviewer)
        offered=material_candidates(capture,identities,actor=aid)
        material=review_actor_material(capture,identities,offered,
            reviewed_hashes=review["material_hashes"],reviewer=reviewer)
        mp=material["packet"]
        memories=["Imported prior recollection (not a new event): "+c["text"] for c in claims["packet"]["recollections"]]
        memories.extend("Imported personal recollection (not a new event): "+m["text"] for m in mp["memory"])
        memories.extend("Imported relationship recollection (not a new event): "+m["text"]
            for m in mp["relationships"] if m["key"]=="source_memory")
        if len(set(memories))!=len(memories):
            raise ValueError("Duplicate reviewed personal recollection")
        relations={}
        for m in mp["relationships"]:
            if m["key"]=="relationship_note":
                if m["native_other"] in relations:
                    raise ValueError("Ambiguous reviewed relationship note")
                relations[m["native_other"]]=m["text"]
        pr=review["profile"]
        if pr is not None:
            q=pr["packet"]
            if q["actor"]!=aid or pr!=review_profile(capture,identities,physical,actor=aid,
                holder=q["profile"]["holder"],reviews=q["reviews"],reviewer=q["reviewer"]):
                raise ValueError("Profile belongs to different actor or source")
            holder=q["profile"]["holder"]
            if holder in holders:
                raise ValueError("Physical holder collision")
            holders.add(holder)
        conditions=review["conditions"]
        if not isinstance(conditions,list):
            raise ValueError("Explicit condition review list required")
        seen=set()
        for cond in conditions:
            q=cond["packet"]
            fields=("actor","field","source_hash","blocks","prevents_movement","min_recovery_minutes","evidence","reviewer")
            if q["actor"]!=aid or q["field"] in seen or cond!=review_condition(capture,identities,physical,
                **{k:q[k] for k in fields}):
                raise ValueError("Condition belongs to different actor or source")
            seen.add(q["field"])
        selected[aid]={"actor":aid,"native_name":a["native_name"],"location":review["location"],
            "card_hash":a["card_hash"],"role_summary":role,"goal":goal,"traits":traits,
            "memories":memories,"relationships":relations,"characterization":mp["characterization"],
            "profile":pr,"conditions":conditions,"claim_review":claims["hash"],
            "material_review":material["hash"],"evidence":review["evidence"]}
    disposition=[]
    for aid,a in sorted(actors.items()):
        status=("human_boundary" if aid==player["actor"] else "reviewed_detached_npc" if aid in selected
                else "retained_deceased" if not a["alive"] else "unresolved_location"
                if not positions[aid]["native_placement_allowed"] else "awaiting_review")
        disposition.append({"actor":aid,"native_name":a["native_name"],"status":status,
            "source_location":a["source_location"],"actor_hash":a["actor_hash"]})
    # Coverage is explicit: a missing native record must never look like
    # a confirmed absence of capability, condition, relationship or person.
    pending=[]
    for aid,a in sorted(actors.items()):
        s=selected.get(aid)
        pr=s["profile"]["packet"] if s and s["profile"] else None
        codes={c["code"] for c in p["capabilities"] if c["actor"]==aid}
        fields=next(x["physical_fields"] for x in p["conditions"] if x["actor"]==aid)
        pending.append({"actor":aid,
            "unmapped_capabilities":sorted(codes-set(pr["profile"]["abilities"] if pr else {})),
            "unmapped_physical_fields":sorted(set(fields)-{c["packet"]["field"] for c in s["conditions"]} if s else set(fields)),
            "unselected_claim_candidates":len(a["known_claim_candidates"])-len(next((v["claim_hashes"]
                for v in placements if v["actor"]==aid),[])),
            "withheld_claims":len(a["withheld"])})
    return _seal({"capture":capture["hash"],"identities":identities["hash"],"geography":geography["hash"],
        "routes":routes["hash"],"physical":physical["hash"],"boundary":i["boundary"],
        "placements":placements,"reviewer":reviewer,"actor_disposition":disposition,
        "seeds":[selected[k] for k in sorted(selected)],"pending_actor_fields":pending,
        "pending_world_layers":["player_inventory_and_physical_state","political_affiliations_and_stocks",
            "world_calendar","historical_archive","actual_native_simulation","real_model_qualification"],
        "player":player["native_name"],
        "player_location":r["locations"][player["source_location"]],
        "status":"private_integrated_rehearsal_plan","canonical_activation_allowed":False})

def plan_summary(plan):
    p=plan["packet"]
    if digest(p)!=plan["hash"] or p["status"]!="private_integrated_rehearsal_plan":
        raise ValueError("Invalid private integrated migration plan")
    counts={}
    for a in p["actor_disposition"]:
        counts[a["status"]]=counts.get(a["status"],0)+1
    return {"actors":len(p["actor_disposition"]),"dispositions":counts,"reviewed_seeds":len(p["seeds"]),
        "selected_memory_count":sum(len(a["memories"]) for a in p["seeds"]),
        "physical_profiles":sum(a["profile"] is not None for a in p["seeds"]),
        "unmapped_capabilities":sum(len(a["unmapped_capabilities"]) for a in p["pending_actor_fields"]),
        "unmapped_physical_fields":sum(len(a["unmapped_physical_fields"]) for a in p["pending_actor_fields"]),
        "unselected_claim_candidates":sum(a["unselected_claim_candidates"] for a in p["pending_actor_fields"]),
        "canonical_activation_allowed":False}


def native_traits(seed):
    """Project reviewed characterization into the existing native traits field.

    Keep the card's original voice/traits and exact extra personal fields.
    This is characterization, never a new recollection, witnessed event,
    physical capability, or permission to translate someone else's speech.
    """
    labels={"fear":"Страх потери","boundary":"Личная граница",
        "voice":"Манера речи","current_concern":"Текущая забота",
        "goal":"Дополнительная личная цель","speech_mode":"Режим собственной речи"}
    traits=seed["traits"]
    lines=[]
    for record in seed["characterization"]:
        key=record["key"]
        if key not in labels:
            raise ValueError("Unknown reviewed characterization field")
        value=record["text"]
        if value in (traits,seed["goal"]) or not value.strip():
            continue
        lines.append(labels[key]+": "+value)
    return traits+("\n\n"+"\n".join(lines) if lines else "")
