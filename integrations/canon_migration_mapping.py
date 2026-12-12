"""Private source-to-actor mapping; no model calls or live native writes.

Reuse the old engine's canon_known_claims rule, verified from its SQL
definition. A negative access record is never an actor memory. The
global claim, current character card, and runtime identity remain
distinct; the capture remains authoritative and is not discarded.
"""
from __future__ import annotations
import copy
from core.turns import digest
from integrations.postgres_migration_source import validate_capture,audit_actor_links

ACCESS={"direct","reported","limited_perception","unknown","not_delivered"}

def _seal(p):
    p=copy.deepcopy(p)
    return {"packet":p,"hash":digest(p)}

def _index(rows,fields):
    result={}
    for r in rows:
        k=tuple(r[f] for f in fields)
        if k in result:
            raise ValueError("Duplicate source key: "+",".join(fields))
        result[k]=r
    return result

def prepare_mapping(capture,*,identities,reviewer):
    """Explicit one-to-one names for the existing runtime actor identities.

    Private migration manifest only. Names may be disambiguated, but the
    original name/id and every source row remain recoverable. No tier,
    position, physical quantity or personality is guessed.
    """
    p=validate_capture(capture)
    audit_actor_links(capture)
    if not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500:
        raise ValueError("Explicit mapping reviewer required")
    w=p["boundary"]["world"]
    tables={s["table"]:s["rows"] for s in p["sections"]}
    def active(t):
        return [r for r in tables[t] if r["world"]==w]
    actors=_index(active("actors"),("id",))
    states=_index(active("canon_character_state"),("actor",))
    grounds=_index(active("canon_agent_grounding"),("actor",))
    claims=_index(active("canon_claims"),("id",))
    snapshots=_index(tables["canon_source_snapshots"],("batch","source_id"))
    if (not isinstance(identities,dict) or set(identities)!={a[0] for a in actors}
        or any(not isinstance(n,str) or not n.strip() or n!=n.strip() or len(n)>200
               for n in identities.values())
        or len({n.casefold() for n in identities.values()})!=len(identities)):
        raise ValueError("Every runtime actor needs a unique reviewed native name")
    if set(grounds)-set(actors):
        raise ValueError("Orphan personal grounding")
    entries=[]
    for (aid,),actor in sorted(actors.items()):
        card=states[(aid,)]
        ground=grounds.get((aid,))
        issues=[]
        if (card["batch"],card["source_id"]) not in snapshots:
            issues.append("missing_card_snapshot")
        if ground is None:
            if actor["controller"]!="player" and actor["alive"]:
                issues.append("missing_personal_grounding")
        elif ((ground["batch"],ground["source_id"])!=(card["batch"],card["source_id"])
              or snapshots.get((ground["batch"],ground["source_id"]),{}).get("content_hash")!=ground["source_hash"]):
            issues.append("grounding_source_mismatch")
        candidates=[]
        withheld=[]
        for access in sorted((r for r in active("canon_claim_access") if r["actor"]==aid),
                             key=lambda r:r["claim"]):
            claim=claims[(access["claim"],)]
            mode=access["access"]
            if mode not in ACCESS:
                raise ValueError("Unknown legacy knowledge access mode")
            ref={"claim":access["claim"],"access":mode,
                 "access_hash":digest(access),"claim_hash":digest(claim)}
            # Original SQL deliberately exposes confirmed claims only;
            # even confirmed claims are not omniscient for every actor.
            if mode in ("unknown","not_delivered") or claim["certainty"]!="confirmed":
                withheld.append(ref)
                continue
            statement=access.get("perceived_statement") if mode=="limited_perception" else claim["statement"]
            snap=snapshots.get((claim["batch"],claim["source_id"]))
            if not isinstance(statement,str) or not statement.strip() or snap is None:
                withheld.append(ref|{"reason":"missing_exact_perception_or_source"})
                issues.append("claim_needs_source_review")
                continue
            candidates.append(ref|{"statement":statement,"channel":access["channel"],
                "source_id":claim["source_id"],"source_hash":snap["content_hash"],
                "certainty":claim["certainty"]})
        relations=[{"other":r["other"],"native_other":identities[r["other"]],"row_hash":digest(r)}
            for r in active("canon_relationship_anchors") if r["actor"]==aid]
        entries.append({"actor":aid,"native_name":identities[aid],"original_name":actor["name"],
            "controller":actor["controller"],"alive":actor["alive"],"source_location":actor["location"],
            "actor_hash":digest(actor),"card_hash":digest(card),"grounding_hash":digest(ground) if ground else None,
            "known_claim_candidates":candidates,"withheld":withheld,"relationships":relations,
            "issues":sorted(set(issues))})
    return _seal({"schema":1,"capture":capture["hash"],"boundary":p["boundary"],
        "identities":identities,"reviewer":reviewer,"actors":entries,
        "status":"private_identity_and_knowledge_mapping","canonical_activation_allowed":False})

def review_actor_claims(capture,mapping,*,actor,reviewed_hashes,reviewer):
    """Bounded private actor-only recall projection, not a world event.

    Exact candidate hashes from one actor's verified source are required.
    Preserve report/perception language and channel rather than asserting
    that the actor directly witnessed an objective fact.
    """
    m=mapping["packet"]
    if mapping!=prepare_mapping(capture,identities=m["identities"],reviewer=m["reviewer"]):
        raise ValueError("Stale or changed migration mapping")
    if (not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500
        or not isinstance(reviewed_hashes,list) or len(reviewed_hashes)>128
        or any(not isinstance(h,str) for h in reviewed_hashes)
        or len(set(reviewed_hashes))!=len(reviewed_hashes)):
        raise ValueError("Explicit actor-only review required")
    a=next((x for x in m["actors"] if x["actor"]==actor),None)
    if a is None or a["issues"] or a["alive"] is not True:
        raise ValueError("Actor not eligible for private recall projection")
    candidates={digest(c):c for c in a["known_claim_candidates"]}
    if any(h not in candidates for h in reviewed_hashes):
        raise ValueError("Only this actor's exact reviewed perceptions allowed")
    records=[]
    for h in reviewed_hashes:
        c=candidates[h]
        label={"direct":"Own established knowledge","reported":"Received account",
               "limited_perception":"Limited personal perception"}[c["access"]]
        records.append({"candidate":h,"text":label+" ["+c["channel"]+"]: "+c["statement"],
            "source_id":c["source_id"],"source_hash":c["source_hash"],"access":c["access"]})
    return _seal({"schema":1,"capture":capture["hash"],"mapping":mapping["hash"],"actor":actor,
        "native_name":a["native_name"],"reviewer":reviewer,"recollections":records,
        "status":"private_reviewed_recall","new_world_fact":False,"publication_allowed":False})

def mapping_summary(mapping):
    p=mapping["packet"]
    if digest(p)!=mapping["hash"] or p["status"]!="private_identity_and_knowledge_mapping":
        raise ValueError("Invalid mapping receipt")
    return {"actor_count":len(p["actors"]),"known_candidates":sum(len(a["known_claim_candidates"]) for a in p["actors"]),
        "withheld":sum(len(a["withheld"]) for a in p["actors"]),
        "actors_requiring_review":sum(bool(a["issues"]) for a in p["actors"]),
        "mapping":mapping["hash"],"canonical_activation_allowed":False}


def material_candidates(capture,mapping,*,actor):
    """Own grounding and relationships, never the other actor's card.

    Grounding memory entries are director-authored material, not proof
    that a memory is consciously accessible. Each entry must be reviewed
    independently before it enters the new personal memory bank.
    """
    m=mapping["packet"]
    if mapping!=prepare_mapping(capture,identities=m["identities"],reviewer=m["reviewer"]):
        raise ValueError("Stale or changed migration mapping")
    return _material_candidates(capture,mapping,actor=actor)


def _material_candidates(capture,mapping,*,actor):
    # Internal helper: caller already validated the exact full mapping.
    m=mapping["packet"]
    a=next((x for x in m["actors"] if x["actor"]==actor),None)
    if a is None or a["issues"] or a["alive"] is not True:
        raise ValueError("Actor not eligible for private material projection")
    w=m["boundary"]["world"]
    tables={s["table"]:s["rows"] for s in capture["packet"]["sections"]}
    snapshots=_index(tables["canon_source_snapshots"],("batch","source_id"))
    g=next((r for r in tables["canon_agent_grounding"] if r["world"]==w and r["actor"]==actor),None)
    records=[]
    if g is not None:
        memory=g.get("memory",{})
        if not isinstance(memory,dict):
            raise ValueError("Unsupported personal memory format")
        for key,value in sorted(memory.items()):
            if not isinstance(value,str) or not value.strip() or len(value)>12000:
                raise ValueError("Personal memory needs separate source review")
            records.append({"kind":"personal_memory","key":key,"text":value,
                "source_id":g["source_id"],"source_hash":g["source_hash"],"row_hash":digest(g)})
        for key in ("speech_mode","goal","fear","boundary","voice","current_concern"):
            value=g.get(key)
            if value is None or value=="":
                continue
            if not isinstance(value,str) or len(value)>12000:
                raise ValueError("Unsupported personal characterization")
            records.append({"kind":"characterization","key":key,"text":value,
                "source_id":g["source_id"],"source_hash":g["source_hash"],"row_hash":digest(g)})
    for r in tables["canon_relationship_anchors"]:
        if r["world"]!=w or r["actor"]!=actor:
            continue
        snap=snapshots.get((r["batch"],r["source_id"]))
        if snap is None:
            raise ValueError("Relationship anchor source missing")
        for key in ("source_memory","relationship_note"):
            value=r.get(key)
            if not isinstance(value,str) or not value.strip():
                continue
            if len(value)>12000:
                raise ValueError("Relationship anchor needs separate review")
            records.append({"kind":"relationship","key":key,"other":r["other"],
                "native_other":m["identities"][r["other"]],"text":value,
                "source_id":r["source_id"],"source_hash":snap["content_hash"],"row_hash":digest(r)})
    return _seal({"capture":capture["hash"],"mapping":mapping["hash"],"actor":actor,
        "native_name":a["native_name"],"candidates":records,
        "status":"private_material_needs_review","publication_allowed":False})

def review_actor_material(capture,mapping,material,*,reviewed_hashes,reviewer):
    """Explicit field-level selection; do not convert traits into memories."""
    p=material["packet"]
    if material!=material_candidates(capture,mapping,actor=p["actor"]):
        raise ValueError("Changed personal material")
    if (not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500
        or not isinstance(reviewed_hashes,list) or len(reviewed_hashes)>128
        or any(not isinstance(h,str) for h in reviewed_hashes)
        or len(set(reviewed_hashes))!=len(reviewed_hashes)):
        raise ValueError("Explicit per-field review required")
    indexed={digest(r):r for r in p["candidates"]}
    if any(h not in indexed for h in reviewed_hashes):
        raise ValueError("Only exact personal source material allowed")
    selected=[indexed[h]|{"candidate":h} for h in reviewed_hashes]
    return _seal({"capture":capture["hash"],"mapping":mapping["hash"],"material":material["hash"],
        "actor":p["actor"],"native_name":p["native_name"],"reviewer":reviewer,
        "memory":[r for r in selected if r["kind"]=="personal_memory"],
        "characterization":[r for r in selected if r["kind"]=="characterization"],
        "relationships":[r for r in selected if r["kind"]=="relationship"],
        "status":"private_reviewed_material","publication_allowed":False})


def personal_material_catalog(capture,mapping):
    """Prepare every living NPC independently from one exact mapping.

    One missing card or malformed personal field does not discard other
    characters' valid evidence. Nothing is selected for native import.
    """
    m=mapping["packet"]
    if mapping!=prepare_mapping(capture,identities=m["identities"],reviewer=m["reviewer"]):
        raise ValueError("Stale or changed migration mapping")
    ready=[]
    pending=[]
    for a in m["actors"]:
        if a["controller"]!="world" or a["alive"] is not True:
            continue
        if a["issues"]:
            pending.append({"actor":a["actor"],"issues":a["issues"]})
            continue
        try:
            material=_material_candidates(capture,mapping,actor=a["actor"])
        except (ValueError,TypeError,KeyError) as exc:
            pending.append({"actor":a["actor"],"issues":["personal_material_needs_review"],
                "detail":type(exc).__name__+": "+str(exc)})
            continue
        ready.append(material)
    return {"capture":capture["hash"],"mapping":mapping["hash"],"actors":ready,
        "pending_actors":pending,"status":"private_material_needs_review",
        "canonical_activation_allowed":False}
