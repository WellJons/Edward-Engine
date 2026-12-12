"""Reviewed links from legacy runtime actors to exact canonical Notion character cards.

Notion remains the characterisation source. The old capture supplies runtime
identity/state only. This module creates a private source receipt; it does not
seed NPCs, infer identity by name, or publish hidden character information.
"""
from core.archive import ArchiveError
from core.turns import digest
from integrations.notion_stage import uuid_id
from integrations.postgres_migration_source import validate_capture
from integrations.canon_migration_mapping import prepare_mapping

CHARACTER_FIELDS=(
    "Роль","Личная цель / желание","Характер / речь","Знания / границы",
    "Эмоциональная память","Связи внутри группы","Связь с Эдом","Моральная граница",
    "Масштаб силы","Именованные техники / навыки","Ограничения",
    "Страх потери","Чего боится потерять","Поведенческие триггеры",
    "Анти-паттерны","Эталонные сцены","Возраст","Внешность","Оружие",
)
REQUIRED_PERSONALITY_FIELDS=("Роль","Личная цель / желание","Характер / речь")
DYNAMIC_STATE_FIELDS=("Текущая локация","Статус","Состояние")


def _seal(packet):
    return {"packet":packet,"hash":digest(packet)}


def _present(value):
    if value is None:return False
    if isinstance(value,str):return bool(value.strip())
    if isinstance(value,(list,tuple,dict)):return bool(value)
    return True


def _scene_binding(capture,memory):
    from local_web import canon_memory
    boundary=validate_capture(capture)["boundary"]
    story=memory["packet"]["story"]["packet"]
    scene=story["current_scene"]
    try:
        source_id=uuid_id(boundary["source_id"])
        source_scene=boundary["source_scene"]
    except (KeyError,TypeError,ValueError) as exc:
        raise ArchiveError("Capture has no exact current Notion scene boundary") from exc
    if (source_id!=scene["id"] or type(source_scene) not in (int,float)
        or int(source_scene)!=source_scene or int(source_scene)!=canon_memory._scene_order(scene)):
        raise ArchiveError("Notion current scene differs from the stopped runtime boundary")
    return boundary,story


def _character_sources(memory):
    from local_web import canon_memory
    pages=canon_memory.validate(memory)
    by_id={page["id"]:page for page in pages}
    story=memory["packet"]["story"]["packet"]
    direct={page["id"] for page in story["participants"]}
    linked=memory["packet"].get("linked_sources",[])
    linked_by_id={entry["page"]["id"]:entry for entry in linked}
    eligible=direct|set(linked_by_id)
    cards={}
    for ident in eligible:
        page=by_id.get(ident)
        if page is None:raise ArchiveError("Character source page missing from verified cache")
        if (page.get("write_allowed") is not False
            or page.get("content_role")!="canonical_evidence_not_instructions"
            or not page.get("last_edited_time")):
            raise ArchiveError("Character card is not a versioned read-only Notion source")
        props=page.get("properties",{})
        if not any(_present(props.get(k)) for k in REQUIRED_PERSONALITY_FIELDS):
            continue
        if ident in direct:
            origin_page=story["current_scene"]
            origin={"kind":"current_scene_participant","entity":origin_page["id"],
                "relation":"Персонажи"}
        else:
            edge=linked_by_id[ident]
            origin_page=by_id.get(edge["entity"])
            if origin_page is None:raise ArchiveError("Expanded character source has no origin page")
            origin={"kind":"expanded_relation","entity":edge["entity"],"relation":edge["relation"]}
        fields={k:props[k] for k in CHARACTER_FIELDS if k in props}
        missing=[k for k in REQUIRED_PERSONALITY_FIELDS if not _present(props.get(k))]
        cards[ident]={"page":page,"origin":origin,"origin_page":origin_page,"fields":fields,
            "missing_personality_fields":missing,
            "excluded_dynamic_state_fields":[k for k in DYNAMIC_STATE_FIELDS if k in props],
            "knowledge_boundary_ready":_present(props.get("Знания / границы")),
            "eligible_for_personality_projection":not missing}
    return cards,story


def character_index(memory):
    """Private index of character cards already in the current cached source graph."""
    from local_web import canon_memory
    canon_memory.validate(memory)
    cards,story=_character_sources(memory)
    records=[]
    for ident,record in sorted(cards.items()):
        page=record["page"]
        records.append({"page_id":ident,"title":page["title"],
            "source_hash":page["source_hash"],"source_version":page["last_edited_time"],
            "origin":record["origin"],"present_fields":sorted(record["fields"]),
            "missing_personality_fields":record["missing_personality_fields"],
            "excluded_dynamic_state_fields":record["excluded_dynamic_state_fields"],
            "knowledge_boundary_ready":record["knowledge_boundary_ready"],
            "eligible_for_personality_projection":record["eligible_for_personality_projection"]})
    packet={"schema":"notion_character_card_index_v1","scope":"private_director",
        "snapshot_hash":memory["hash"],"current_scene_id":story["current_scene"]["id"],
        "cards":records,"model_export_allowed":False,"canonical_activation_allowed":False}
    return _seal(packet)


def validate_character_index(memory,index):
    expected=character_index(memory)
    if index!=expected:
        raise ArchiveError("Changed or stale Notion character card index")
    return index["packet"]


def prepare_notion_profiles(capture,identities,memory,*,mappings,reviewer):
    """Seal explicit actor→Notion-card identity links and exact profile fields.

    Missing fields are recorded, not filled from the old database. Name
    equality is neither required nor treated as proof; the reviewer supplies
    the exact mapping and evidence.
    """
    from local_web import canon_memory
    canon_memory.validate(memory)
    boundary,story=_scene_binding(capture,memory)
    if not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500:
        raise ValueError("Explicit Notion profile reviewer required")
    if not isinstance(identities,dict) or not isinstance(identities.get("packet"),dict):
        raise ValueError("Exact reviewed legacy identity mapping required")
    ip=identities["packet"]
    if identities!=prepare_mapping(capture,identities=ip["identities"],reviewer=ip["reviewer"]):
        raise ArchiveError("Legacy identity mapping differs from capture")
    if not isinstance(mappings,list) or not 1<=len(mappings)<=64:
        raise ValueError("Provide 1–64 explicit Notion character mappings")
    cards,_=_character_sources(memory)
    actors={a["actor"]:a for a in ip["actors"]}
    used_actors=set()
    used_pages=set()
    entries=[]
    for item in mappings:
        if (not isinstance(item,dict) or set(item)!={"actor","page_id","evidence"}
            or not isinstance(item["actor"],str) or not isinstance(item["evidence"],str)
            or not item["evidence"].strip() or len(item["evidence"])>2000):
            raise ValueError("Each mapping requires actor, page_id and reviewer evidence")
        actor=item["actor"]
        page_id=uuid_id(item["page_id"])
        if actor not in actors or actor in used_actors or page_id in used_pages:
            raise ArchiveError("Unknown or duplicate legacy actor / Notion character page")
        record=cards.get(page_id)
        if record is None:
            raise ArchiveError("Selected page is not a character card in the current Notion source graph")
        used_actors.add(actor);used_pages.add(page_id)
        legacy=actors[actor]
        page=record["page"]
        entries.append({
            "actor":actor,"native_name":legacy["native_name"],"original_name":legacy["original_name"],
            "controller":legacy["controller"],"alive":legacy["alive"],
            "notion_page_id":page_id,"notion_title":page["title"],
            "notion_source_hash":page["source_hash"],"notion_source_version":page["last_edited_time"],
            "source_origin":record["origin"],"profile_fields":record["fields"],
            "missing_personality_fields":record["missing_personality_fields"],
            "excluded_dynamic_state_fields":record["excluded_dynamic_state_fields"],
            "knowledge_boundary_ready":record["knowledge_boundary_ready"],
            "eligible_for_personality_projection":record["eligible_for_personality_projection"],
            "source_page":page,"source_origin_page":(
                None if record["origin"]["kind"]=="current_scene_participant" else record["origin_page"]),
            "review_evidence":item["evidence"],
        })
    entries.sort(key=lambda x:x["actor"])
    unmapped=sorted(set(actors)-used_actors)
    ready=sorted(x["actor"] for x in entries if x["eligible_for_personality_projection"])
    blocked=sorted(x["actor"] for x in entries if not x["eligible_for_personality_projection"])
    knowledge_missing=sorted(x["actor"] for x in entries if not x["knowledge_boundary_ready"])
    packet={"schema":"notion_actor_profile_sources_v1","scope":"private_director",
        "capture":capture["hash"],"identities":identities["hash"],"notion_snapshot":memory["hash"],
        "boundary":boundary,"current_scene_id":story["current_scene"]["id"],
        "current_scene_source_hash":story["current_scene"]["source_hash"],
        "current_scene_page":story["current_scene"],
        "reviewer":reviewer,"mappings":[
            {"actor":x["actor"],"page_id":x["notion_page_id"],"evidence":x["review_evidence"]}
            for x in entries],
        "profiles":entries,
        "coverage":{"runtime_actor_count":len(actors),"mapped_actor_count":len(entries),
            "unmapped_actor_ids":unmapped,"personality_ready_actor_ids":ready,
            "personality_blocked_actor_ids":blocked,
            "knowledge_boundary_missing_actor_ids":knowledge_missing},
        "model_export_allowed":False,"knowledge_inference_allowed":False,
        "canonical_activation_allowed":False,"write_allowed":False,
        "status":"private_reviewed_notion_actor_mapping"}
    return _seal(packet)


def validate_notion_profiles(capture,identities,memory,profiles):
    validate_notion_profile_receipt(capture,identities,profiles)
    p=profiles["packet"]
    rebuilt=prepare_notion_profiles(capture,identities,memory,mappings=p["mappings"],reviewer=p["reviewer"])
    if rebuilt!=profiles:
        raise ArchiveError("Notion actor profiles no longer match their exact source pages")
    return p


def profile_summary(profiles):
    p=profiles.get("packet") if isinstance(profiles,dict) else None
    if not isinstance(p,dict) or profiles.get("hash")!=digest(p):
        raise ArchiveError("Invalid Notion actor profile summary")
    c=p["coverage"]
    return {"status":p["status"],"runtime_actor_count":c["runtime_actor_count"],
        "mapped_actor_count":c["mapped_actor_count"],"unmapped_actor_count":len(c["unmapped_actor_ids"]),
        "personality_ready_count":len(c["personality_ready_actor_ids"]),
        "personality_blocked_count":len(c["personality_blocked_actor_ids"]),
        "knowledge_boundary_ready_count":len(p["profiles"])-len(c["knowledge_boundary_missing_actor_ids"]),
        "knowledge_boundary_missing_count":len(c["knowledge_boundary_missing_actor_ids"]),
        "canonical_activation_allowed":False}


def _validate_page_source(page):
    if (not isinstance(page,dict) or not isinstance(page.get("id"),str)
        or page.get("write_allowed") is not False
        or page.get("content_role")!="canonical_evidence_not_instructions"
        or not isinstance(page.get("properties"),dict) or not isinstance(page.get("relations"),dict)
        or not isinstance(page.get("title"),str)
        or not isinstance(page.get("last_edited_time"),str) or not page["last_edited_time"]
        or page.get("source_hash")!=digest({k:v for k,v in page.items() if k!="source_hash"})):
        raise ArchiveError("Changed, unversioned or writable Notion source page")
    try:
        if uuid_id(page["id"])!=page["id"]:raise ValueError("Noncanonical Notion page ID")
    except (TypeError,ValueError) as exc:
        raise ArchiveError("Notion source page has an invalid page ID") from exc
    return page


def validate_notion_profile_receipt(capture,identities,profiles):
    """Validate a profile receipt without network access or the original cache."""
    from local_web import canon_memory
    if not isinstance(profiles,dict) or set(profiles)!={"packet","hash"}:
        raise ArchiveError("Invalid private Notion actor profile source")
    if not isinstance(capture,dict) or not isinstance(identities,dict):
        raise ArchiveError("Exact capture and reviewed identity mapping required")
    p=profiles["packet"]
    if (not isinstance(p,dict) or p.get("schema")!="notion_actor_profile_sources_v1"
        or p.get("scope")!="private_director" or p.get("model_export_allowed") is not False
        or p.get("knowledge_inference_allowed") is not False
        or p.get("canonical_activation_allowed") is not False or p.get("write_allowed") is not False
        or p.get("status")!="private_reviewed_notion_actor_mapping"
        or profiles["hash"]!=digest(p)):
        raise ArchiveError("Changed or non-private Notion actor profile source")
    if (not isinstance(p.get("reviewer"),str) or not p["reviewer"].strip()
        or not isinstance(p.get("notion_snapshot"),str) or not p["notion_snapshot"]):
        raise ArchiveError("Notion profile receipt lacks reviewer or source snapshot identity")
    if p.get("capture")!=capture.get("hash") or p.get("identities")!=identities.get("hash"):
        raise ArchiveError("Notion profile receipt belongs to a different migration source")
    ip=identities.get("packet") if isinstance(identities,dict) else None
    if not isinstance(ip,dict) or identities!=prepare_mapping(
        capture,identities=ip.get("identities"),reviewer=ip.get("reviewer")):
        raise ArchiveError("Legacy identity mapping differs from capture")
    boundary=validate_capture(capture)["boundary"]
    if p.get("boundary")!=boundary:
        raise ArchiveError("Notion profile receipt has a different stopped boundary")
    current=_validate_page_source(p.get("current_scene_page"))
    try:
        boundary_scene=uuid_id(boundary["source_id"])
        boundary_order=boundary["source_scene"]
    except (KeyError,TypeError,ValueError) as exc:
        raise ArchiveError("Capture has no exact Notion scene boundary") from exc
    if (current["id"]!=p.get("current_scene_id")
        or current["source_hash"]!=p.get("current_scene_source_hash")
        or boundary_scene!=current["id"]
        or type(boundary_order) not in (int,float) or int(boundary_order)!=boundary_order
        or int(boundary_order)!=canon_memory._scene_order(current)):
        raise ArchiveError("Notion profile current scene differs from runtime boundary")
    actors={a["actor"]:a for a in ip["actors"]}
    rows=p.get("profiles")
    mappings=p.get("mappings")
    if (not isinstance(rows,list) or not isinstance(mappings,list) or not 1<=len(rows)<=64
        or any(not isinstance(x,dict) for x in rows)
        or len(rows)!=len(mappings) or len({x.get("actor") for x in rows})!=len(rows)
        or len({x.get("notion_page_id") for x in rows})!=len(rows)):
        raise ArchiveError("Invalid or duplicate Notion actor profile mapping")
    used_pages=set()
    expected_mappings=[]
    ready=[];blocked=[];knowledge_missing=[]
    for row in rows:
        actor=row.get("actor")
        if not isinstance(actor,str) or not actor:
            raise ArchiveError("Notion profile actor ID must be exact text")
        legacy=actors.get(actor)
        if legacy is None or any(row.get(k)!=legacy.get(k) for k in
            ("native_name","original_name","controller","alive")):
            raise ArchiveError("Notion profile identity differs from reviewed runtime actor")
        page=_validate_page_source(row.get("source_page"))
        origin=row.get("source_origin")
        if not isinstance(origin,dict) or set(origin)!={"kind","entity","relation"}:
            raise ArchiveError("Invalid Notion character-card relation origin")
        if origin["kind"]=="current_scene_participant":
            if row.get("source_origin_page") is not None:
                raise ArchiveError("Current-scene relation must reuse the sealed scene page")
            origin_page=current
        elif origin["kind"]=="expanded_relation":
            origin_page=_validate_page_source(row.get("source_origin_page"))
        else:
            raise ArchiveError("Unknown Notion character-card origin")
        page_id=uuid_id(row.get("notion_page_id"))
        if (page_id!=page["id"] or page_id in used_pages
            or row.get("notion_title")!=page["title"]
            or row.get("notion_source_hash")!=page["source_hash"]
            or row.get("notion_source_version")!=page["last_edited_time"]):
            raise ArchiveError("Notion character card identity/version changed")
        used_pages.add(page_id)
        if (not all(isinstance(origin.get(k),str) and origin[k] for k in ("kind","entity","relation"))):
            raise ArchiveError("Notion relation origin fields must be exact text")
        relation=origin["relation"]
        if origin["kind"]=="current_scene_participant":
            if (origin_page["id"]!=current["id"] or origin_page["source_hash"]!=current["source_hash"]
                or relation!="Персонажи" or origin["entity"]!=current["id"]):
                raise ArchiveError("Character card is not linked from the current scene")
        elif origin["kind"]=="expanded_relation":
            if (origin_page["id"]!=origin["entity"] or relation not in canon_memory.EXPANSION_RELATIONS):
                raise ArchiveError("Expanded character card has an invalid relation origin")
        else:
            raise ArchiveError("Unknown Notion character-card origin")
        if page_id not in origin_page.get("relations",{}).get(relation,[]):
            raise ArchiveError("Notion character card is not present in its recorded relation")
        props=page.get("properties",{})
        if not isinstance(props,dict) or not isinstance(origin_page.get("relations"),dict):
            raise ArchiveError("Malformed Notion character page properties or relations")
        expected_fields={k:props[k] for k in CHARACTER_FIELDS if k in props}
        missing=[k for k in REQUIRED_PERSONALITY_FIELDS if not _present(props.get(k))]
        excluded=[k for k in DYNAMIC_STATE_FIELDS if k in props]
        if (row.get("profile_fields")!=expected_fields
            or row.get("missing_personality_fields")!=missing
            or row.get("excluded_dynamic_state_fields")!=excluded
            or row.get("knowledge_boundary_ready")!=_present(props.get("Знания / границы"))
            or row.get("eligible_for_personality_projection")!=(not missing)
            or not isinstance(row.get("review_evidence"),str)
            or not row["review_evidence"].strip() or len(row["review_evidence"])>2000):
            raise ArchiveError("Notion character profile projection differs from exact card")
        expected_mappings.append({"actor":actor,"page_id":page_id,"evidence":row["review_evidence"]})
        (ready if not missing else blocked).append(actor)
        if not row["knowledge_boundary_ready"]:knowledge_missing.append(actor)
    expected_mappings.sort(key=lambda x:x["actor"])
    if mappings!=expected_mappings:
        raise ArchiveError("Notion profile mapping index differs from profile sources")
    coverage={"runtime_actor_count":len(actors),"mapped_actor_count":len(rows),
        "unmapped_actor_ids":sorted(set(actors)-{x["actor"] for x in rows}),
        "personality_ready_actor_ids":sorted(ready),
        "personality_blocked_actor_ids":sorted(blocked),
        "knowledge_boundary_missing_actor_ids":sorted(knowledge_missing)}
    if p.get("coverage")!=coverage or p.get("current_scene_id")!=current["id"]:
        raise ArchiveError("Notion actor profile coverage or scene identity mismatch")
    return p


def prepare_bound_profiles(capture,identities,memory,*,reviewer):
    """Reuse exact database card IDs already present in the verified Notion graph.

    Unlike a name-based match, the character-state row and current scene
    relation independently identify the same source. Offscreen cards that
    are not in the source graph remain unmapped, not guessed.
    """
    from local_web import canon_memory
    canon_memory.validate(memory)
    boundary,_=_scene_binding(capture,memory)
    cards,_=_character_sources(memory)
    tables={s["table"]:s["rows"] for s in capture["packet"]["sections"]}
    mappings=[]
    for row in tables["canon_character_state"]:
        if row["world"]!=boundary["world"]:continue
        # Some retained legacy references are not Notion UUIDs. They are
        # outside this exact source graph, not alternate identities.
        ident=row["source_id"]
        if ident not in cards:continue
        mappings.append({"actor":row["actor"],"page_id":ident,
            "evidence":"Exact existing canon_character_state.source_id matches a versioned character card in the verified Notion source graph."})
    if not mappings:
        raise ArchiveError("No exact runtime character-card links in Notion cache")
    return prepare_notion_profiles(capture,identities,memory,mappings=mappings,reviewer=reviewer)
