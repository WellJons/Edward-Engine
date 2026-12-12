"""Combine the existing private migration projections without a new world model.

Every source actor has a disposition. Only explicitly reviewed living NPCs
in registered locations can become diagnostic roster seeds. Other actors
remain in the immutable source, never silently dropped or teleported.
"""
from __future__ import annotations
import json
from core.turns import digest
from integrations.canon_migration_mapping import (prepare_mapping,review_actor_claims,
    material_candidates,review_actor_material,_seal)
from integrations.canon_migration_geography import prepare_geography,review_route_durations
from integrations.canon_migration_physical import prepare_physical,review_profile,review_condition



def _profile_text(value):
    if isinstance(value,str):return value.strip()
    return json.dumps(value,ensure_ascii=False,sort_keys=True)


def _notion_profile_traits(fields, source_properties=None):
    # These stable identity/speech anchors already exist in the validated
    # source page. Do not require a separate hand-authored character prompt
    # or change the receipt schema for previously captured Notion cards.
    if source_properties is not None:
        fields=fields|{k:source_properties[k] for k in ("Раса / природа","Рост","Речевые якоря","Канонические реплики / жесты") if k in source_properties}
    labels=(
        ("Раса / природа","Каноническая природа персонажа"),
        ("Рост","Физический масштаб"),
        ("Речевые якоря","Канонические возможности и манера общения"),
        ("Канонические реплики / жесты","Примеры характерного поведения, не новые события"),
        ("Характер / речь","Характер и манера речи"),
        ("Знания / границы","Граница знаний персонажа (не расширять без реального канала передачи)"),
        ("Связи внутри группы","Канонический исходный контекст связей (учитывать более поздние события)"),
        ("Связь с Эдом","Канонический исходный контекст связи с Эдом (учитывать более поздние взаимодействия)"),
        ("Моральная граница","Моральная граница"),
        ("Масштаб силы","Канонический масштаб силы (не автоматическая механическая мощность)"),
        ("Именованные техники / навыки","Канонические техники (не считать автоматически доступными)"),
        ("Ограничения","Канонические ограничения"),
        ("Страх потери","Страх потери"),
        ("Чего боится потерять","Чего боится потерять"),
        ("Поведенческие триггеры","Поведенческие триггеры"),
        ("Анти-паттерны","Анти-паттерны"),
        ("Эталонные сцены","Эталонные сцены"),
        ("Возраст","Возраст"),
        ("Внешность","Внешность"),
        ("Оружие","Фирменное оружие (не текущий инвентарь)"),
    )
    lines=[]
    for key,label in labels:
        value=fields.get(key)
        if value is not None and (not isinstance(value,str) or value.strip()):
            rendered=_profile_text(value)
            if rendered:lines.append(label+": "+rendered)
    result="\n".join(lines)
    if not result or len(result)>12000:
        raise ValueError("Notion character profile traits are empty or exceed the native field budget")
    return result


def _notion_profile_reference(profile):
    return {"page_id":profile["notion_page_id"],"title":profile["notion_title"],
        "source_hash":profile["notion_source_hash"],"source_version":profile["notion_source_version"],
        "source_origin":profile["source_origin"],"review_evidence":profile["review_evidence"],
        "knowledge_boundary_ready":profile["knowledge_boundary_ready"],
        "excluded_dynamic_state_fields":profile["excluded_dynamic_state_fields"],
        "has_named_abilities":bool(profile["profile_fields"].get("Именованные техники / навыки")),
        "has_power_scale":bool(profile["profile_fields"].get("Масштаб силы"))}
def prepare_plan(capture,identities,geography,routes,physical,*,placements,reviewer,notion_profiles=None,player_physical=None):
    """One exact input revision and explicit per-actor reviewed placement.

    Legacy capture supplies runtime state. When a Notion profile receipt is
    supplied, exact characterisation fields come from the reviewed canonical
    Notion card; selected actors cannot silently fall back to legacy traits.
    This remains a noncanonical, stopped structural rehearsal.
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
    notion_packet=None
    notion_by_actor={}
    if notion_profiles is not None:
        from integrations.canon_migration_notion_profiles import validate_notion_profile_receipt
        notion_packet=validate_notion_profile_receipt(capture,identities,notion_profiles)
        notion_by_actor={x["actor"]:x for x in notion_packet["profiles"]}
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
        # Legacy values remain available for audit. Canonical Notion profile
        # is authoritative when explicitly supplied; never blend the two.
        notion_profile=notion_by_actor.get(aid) if notion_packet is not None else None
        if notion_packet is None:
            legacy_role=field("identity","Роль")
            legacy_goal=field("drives","Личная цель / желание")
            legacy_traits=field("expression","Характер / речь")
        else:
            # Keep legacy values for audit without making them prerequisites
            # or allowing them to override the canonical Notion card.
            legacy_role=(card.get("identity") or {}).get("Роль")
            legacy_goal=(card.get("drives") or {}).get("Личная цель / желание")
            legacy_traits=(card.get("expression") or {}).get("Характер / речь")
        if notion_packet is not None:
            if notion_profile is None:
                raise ValueError("Selected NPC requires an explicit Notion character-card mapping")
            if not notion_profile["eligible_for_personality_projection"]:
                raise ValueError("Selected NPC Notion card lacks required personality fields")
            if not notion_profile["knowledge_boundary_ready"]:
                raise ValueError("Selected NPC Notion card lacks a knowledge boundary")
            fields=notion_profile["profile_fields"]
            role=fields.get("Роль")
            goal=fields.get("Личная цель / желание")
            if (not isinstance(role,str) or not role.strip() or len(role)>12000
                or not isinstance(goal,str) or not goal.strip() or len(goal)>12000):
                raise ValueError("Notion role and personal goal must be exact nonempty text within the native field budget")
            traits=_notion_profile_traits(fields,notion_profile["source_page"]["properties"])
        else:
            role,goal,traits=legacy_role,legacy_goal,legacy_traits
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
        if notion_profile is not None:
            emotional=notion_profile["profile_fields"].get("Эмоциональная память")
            if isinstance(emotional,str) and emotional.strip():
                if len(emotional)>12000:
                    raise ValueError("Notion emotional-memory summary exceeds the native field budget")
                memories.append("Canonical subjective emotional-memory summary from Notion (not a new event): "+emotional.strip())
        # Multiple reviewed source records may describe the same recollection.
        # Preserve every source receipt and selection, but give the native
        # memory bank one copy of each identical rendered recollection.
        memories=list(dict.fromkeys(memories))
        relations={}
        for m in mp["relationships"]:
            if m["key"]=="relationship_note":
                if m["native_other"] in relations and relations[m["native_other"]]!=m["text"]:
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
        notion_ref=_notion_profile_reference(notion_profile) if notion_profile is not None else None
        selected[aid]={"actor":aid,"native_name":a["native_name"],"location":review["location"],
            "card_hash":a["card_hash"],"role_summary":role,"goal":goal,"traits":traits,
            "memories":memories,"relationships":relations,
            "characterization":[] if notion_profile is not None else mp["characterization"],
            "legacy_characterization":{"role":legacy_role,"goal":legacy_goal,"traits":legacy_traits,
                "additional":mp["characterization"]},"notion_profile_source":notion_ref,
            "profile":pr,"conditions":conditions,"claim_review":claims["hash"],
            "material_review":material["hash"],"evidence":review["evidence"]}
    human_physical=None
    if player_physical is not None:
        if not isinstance(player_physical,dict) or set(player_physical)!={"profile","conditions"}:
            raise ValueError("Exact reviewed player physical state required")
        pr=player_physical["profile"]
        q=pr["packet"]
        aid=player["actor"]
        if q["actor"]!=aid or pr!=review_profile(capture,identities,physical,actor=aid,
                holder=q["profile"]["holder"],reviews=q["reviews"],reviewer=q["reviewer"]):
            raise ValueError("Physical profile belongs to a different player or source")
        if q["profile"]["holder"] in holders:
            raise ValueError("Player physical holder collision")
        conditions=player_physical["conditions"]
        if not isinstance(conditions,list):raise ValueError("Explicit reviewed player conditions required")
        seen=set()
        for cond in conditions:
            c=cond["packet"]
            fields=("actor","field","source_hash","blocks","prevents_movement","min_recovery_minutes","evidence","reviewer")
            if c["actor"]!=aid or c["field"] in seen or cond!=review_condition(capture,identities,physical,**{k:c[k] for k in fields}):
                raise ValueError("Player condition belongs to a different actor or source")
            seen.add(c["field"])
        human_physical={"profile":pr,"conditions":conditions}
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
        s=human_physical if aid==player["actor"] else selected.get(aid)
        pr=s["profile"]["packet"] if s and s["profile"] else None
        codes={c["code"] for c in p["capabilities"] if c["actor"]==aid}
        fields=next(x["physical_fields"] for x in p["conditions"] if x["actor"]==aid)
        notion_profile=notion_by_actor.get(aid) if notion_packet is not None else None
        pending.append({"actor":aid,
            "unmapped_capabilities":sorted(codes-set(pr["profile"]["abilities"] if pr else {})),
            "unmapped_physical_fields":sorted(set(fields)-{c["packet"]["field"] for c in s["conditions"]} if s else set(fields)),
            "unselected_claim_candidates":len(a["known_claim_candidates"])-len(next((v["claim_hashes"]
                for v in placements if v["actor"]==aid),[])),
            "withheld_claims":len(a["withheld"]),
            "notion_profile_status":("applied" if s and s.get("notion_profile_source") else
                "mapped_not_seeded" if notion_profile else "not_mapped" if notion_packet is not None else "not_supplied"),
            "notion_knowledge_boundary_missing":bool(notion_profile and not notion_profile["knowledge_boundary_ready"]),
            "notion_knowledge_boundary_enforcement_required":bool(notion_profile),
            "notion_ability_reconciliation_required":bool(notion_profile and (
                notion_profile["profile_fields"].get("Именованные техники / навыки")
                or notion_profile["profile_fields"].get("Масштаб силы")))})
    player_profile=notion_by_actor.get(player["actor"]) if notion_packet is not None else None
    pending_world=["player_inventory_and_physical_state","political_affiliations_and_stocks",
        "world_calendar","historical_archive","actual_native_simulation","real_model_qualification"]
    if notion_packet is None:
        pending_world.append("canonical_notion_character_profiles_not_applied")
    else:
        pending_world.append("reconcile_notion_abilities_with_native_physical_profiles")
        pending_world.append("integrate_notion_knowledge_boundaries_with_native_perception")
        if player_profile is None:
            pending_world.append("notion_player_profile_not_mapped")
        else:
            pending_world.append("notion_player_profile_and_ability_reconciliation")
    packet={"capture":capture["hash"],"identities":identities["hash"],"geography":geography["hash"],
        "routes":routes["hash"],"physical":physical["hash"],"boundary":i["boundary"],
        "placements":placements,"reviewer":reviewer,"actor_disposition":disposition,
        "seeds":[selected[k] for k in sorted(selected)],"pending_actor_fields":pending,
        "pending_world_layers":pending_world,
        "notion_profiles_hash":notion_profiles["hash"] if notion_profiles is not None else None,
        "notion_profiles_applied":notion_profiles is not None,
        "notion_profile_coverage":notion_packet["coverage"] if notion_packet is not None else None,
        "player_profile_source":_notion_profile_reference(player_profile) if player_profile is not None else None,
        "player":player["native_name"],
        "player_location":r["locations"][player["source_location"]],
        "status":"private_integrated_rehearsal_plan","canonical_activation_allowed":False}
    if human_physical is not None:packet["player_physical"]=human_physical
    return _seal(packet)

def plan_summary(plan):
    p=plan["packet"]
    if digest(p)!=plan["hash"] or p["status"]!="private_integrated_rehearsal_plan":
        raise ValueError("Invalid private integrated migration plan")
    counts={}
    for a in p["actor_disposition"]:
        counts[a["status"]]=counts.get(a["status"],0)+1
    return {"actors":len(p["actor_disposition"]),"dispositions":counts,"reviewed_seeds":len(p["seeds"]),
        "selected_memory_count":sum(len(a["memories"]) for a in p["seeds"]),
        "physical_profiles":sum(a["profile"] is not None for a in p["seeds"])+int(p.get("player_physical") is not None),
        "unmapped_capabilities":sum(len(a["unmapped_capabilities"]) for a in p["pending_actor_fields"]),
        "unmapped_physical_fields":sum(len(a["unmapped_physical_fields"]) for a in p["pending_actor_fields"]),
        "unselected_claim_candidates":sum(a["unselected_claim_candidates"] for a in p["pending_actor_fields"]),
        "notion_profiles_applied":p.get("notion_profiles_applied",False),
        "notion_profile_count":(p.get("notion_profile_coverage") or {}).get("mapped_actor_count",0),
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
    if seed.get("notion_profile_source") is not None:
        return seed["traits"]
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
