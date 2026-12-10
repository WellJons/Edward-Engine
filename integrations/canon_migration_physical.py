"""Private legacy capability/condition mapping; not a new combat simulator.

The old statuses are preserved exactly. Numerical combat calibrations are
estimates, not damage, mana, body stock, or a power-level conversion.
Unspecified costs and conditions are not assumed to be free or resolved.
"""
from __future__ import annotations
import copy
import math
from core.turns import digest
from integrations.postgres_migration_source import validate_capture,audit_actor_links
from integrations.canon_migration_mapping import _index,_seal,prepare_mapping

STATUSES={"established","conditional","unestablished","forbidden"}
CONDITION_KEYS={"physical_condition","injuries","fatigue","conscious","rested","flight","mounted","wing_offered"}

def prepare_physical(capture,identity_mapping,*,reviewer):
    p=validate_capture(capture)
    audit_actor_links(capture)
    m=identity_mapping["packet"]
    if identity_mapping!=prepare_mapping(capture,identities=m["identities"],reviewer=m["reviewer"]):
        raise ValueError("Exact reviewed identity mapping required")
    if not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500:
        raise ValueError("Explicit physical source reviewer required")
    w=p["boundary"]["world"]
    tables={s["table"]:s["rows"] for s in p["sections"]}
    def active(t):
        return [r for r in tables[t] if r["world"]==w]
    actors=_index(active("actors"),("id",))
    states=_index(active("canon_character_state"),("actor",))
    grounds=_index(active("canon_agent_grounding"),("actor",))
    canon=_index(active("canon_combat_capabilities"),("actor","code"))
    legacy=_index(active("abilities"),("actor","code"))
    snapshots=_index(tables["canon_source_snapshots"],("batch","source_id"))
    def source(r):
        snap=snapshots.get((r["batch"],r["source_id"]))
        if snap is None or snap["content_hash"]!=r["source_hash"]:
            raise ValueError("Physical source snapshot mismatch")
    for t in (canon,legacy):
        for (actor,code),r in t.items():
            if (actor,) not in actors or not isinstance(code,str) or not code.strip() or r["status"] not in STATUSES:
                raise ValueError("Invalid source capability")
    capabilities=[]
    for key in sorted(set(canon)|set(legacy)):
        c,r=canon.get(key),legacy.get(key)
        issues=[]
        if c:
            source(c)
            if (not isinstance(c["conditions"],list) or any(not isinstance(x,str) or not x.strip() for x in c["conditions"])
                or not isinstance(c["description"],str) or not isinstance(c["limitations"],str)):
                raise ValueError("Invalid canonical capability material")
            if c["status"]=="established" and c["conditions"]:
                issues.append("established_with_unresolved_conditions")
        else:
            issues.append("missing_canonical_capability")
        if c and r and c["status"]!=r["status"]:
            issues.append("status_conflict")
        capabilities.append({"actor":key[0],"native_name":m["identities"][key[0]],"code":key[1],
            "status":c["status"] if c else r["status"],"canonical":copy.deepcopy(c),
            "legacy":copy.deepcopy(r),"issues":issues,"native_cost_known":False})
    calibrations=[]
    for r in active("canon_combat_calibration"):
        source(r)
        if ((r["actor"],) not in actors or any(type(r[k]) is not int for k in ("estimate","lower_bound","upper_bound"))
            or not r["lower_bound"]<=r["estimate"]<=r["upper_bound"]):
            raise ValueError("Invalid combat estimate")
        calibrations.append({"source":copy.deepcopy(r),"row_hash":digest(r),"native_numeric_conversion_allowed":False})
    conditions=[]
    for (aid,),a in sorted(actors.items()):
        if not isinstance(a["condition"],dict):
            raise ValueError("Unsupported legacy condition format")
        c=states[(aid,)]
        g=grounds.get((aid,))
        conditions.append({"actor":aid,"native_name":m["identities"][aid],"alive":a["alive"],
            "location":a["location"],"actor_hash":digest(a),
            "condition":copy.deepcopy(a["condition"]),"physical_fields":{k:v for k,v in a["condition"].items() if k in CONDITION_KEYS},
            "card_capabilities":copy.deepcopy(c.get("capabilities",{})),
            "grounding_capabilities":copy.deepcopy(g.get("capabilities",{})) if g else None,
            "native_injury_conversion_allowed":False})
    extra={}
    for t in ("wounds","mobility","travel_resources","magic_styles","magic_focus_practice",
              "magic_refinement_attempts","magic_refinement_blueprints","magic_blueprint_receipts"):
        extra[t]=active(t)
    # Keep global magic laws and artifact records as private source material.
    # Neither a confirmed world law nor an artifact card grants an actor a
    # technique, ownership, knowledge, immunity or a numerical coefficient.
    catalog=[]
    for r in tables["canon_world_records"]:
        if r["world"]!=p["canon_world"] or r["kind"] not in ("Магия / система","Артефакт"):
            continue
        snap=snapshots.get((r["batch"],r["source_id"]))
        if snap is None:
            raise ValueError("Missing canonical magic/artifact source")
        catalog.append({"record_hash":digest(r),"record":copy.deepcopy(r),
            "source_hash":snap["content_hash"],"native_activation_allowed":False})
    catalog.sort(key=lambda r:r["record_hash"])
    return _seal({"capture":capture["hash"],"identities":identity_mapping["hash"],"boundary":p["boundary"],
        "capabilities":capabilities,"conditions":conditions,"calibrations":calibrations,
        "legacy_physical_records":extra,"magic_catalog":catalog,"reviewer":reviewer,"status":"private_physical_mapping",
        "canonical_activation_allowed":False})

def review_profile(capture,identity_mapping,mapping,*,actor,holder,reviews,reviewer):
    """Produce existing PhysicalBinding profile shape from exact source reviews.

    Every reviewed ability retains its original status. Costs, required
    stock and body dependencies need an explicit attestation, even when
    empty. An unknown or conditional technique cannot become established.
    Omitting a capability is safe: native eligibility denies unknown ones.
    """
    if mapping!=prepare_physical(capture,identity_mapping,reviewer=mapping["packet"]["reviewer"]):
        raise ValueError("Stale physical migration mapping")
    if (not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500
        or not isinstance(holder,str) or not holder.strip() or holder!=holder.strip() or len(holder)>256
        or not isinstance(reviews,list) or len(reviews)>256):
        raise ValueError("Explicit physical profile review required")
    p=mapping["packet"]
    a=next((x for x in p["conditions"] if x["actor"]==actor),None)
    if a is None or a["alive"] is not True:
        raise ValueError("Expected living source actor")
    candidates={r["code"]:r for r in p["capabilities"] if r["actor"]==actor}
    abilities={}
    for r in reviews:
        if (not isinstance(r,dict) or set(r)!={"code","candidate_hash","cost","requires_stock","requires_body","evidence"}
            or r["code"] not in candidates or r["code"] in abilities
            or not isinstance(r["evidence"],str) or not r["evidence"].strip() or len(r["evidence"])>2000):
            raise ValueError("Exact reviewed native ability conversion required")
        c=candidates[r["code"]]
        if c["issues"] or c["canonical"] is None or r["candidate_hash"]!=digest(c):
            raise ValueError("Unresolved or changed ability source")
        for field in ("cost","requires_stock"):
            if not isinstance(r[field],dict) or any(not isinstance(k,str) or not k.strip() or k!=k.strip()
                or len(k)>256 or type(v) not in (int,float) or not math.isfinite(v) or v<=0 for k,v in r[field].items()):
                raise ValueError("Invalid reviewed resource requirements")
        body=r["requires_body"]
        if (not isinstance(body,list) or any(not isinstance(b,str) or not b.strip() or b!=b.strip() or len(b)>120 for b in body)
            or len(set(body))!=len(body)):
            raise ValueError("Invalid reviewed body requirements")
        src=c["canonical"]
        limits="\n".join(x for x in (src["description"],src["limitations"],
            "Conditions: "+"; ".join(src["conditions"]) if src["conditions"] else "",
            c["legacy"]["note"] if c["legacy"] else "") if x)
        if not limits.strip() or len(limits)>4000 or len(c["code"])>256 or c["code"]!=c["code"].strip():
            raise ValueError("Capability needs separately reviewed native representation")
        abilities[c["code"]]={"status":c["status"],"source":"legacy:"+digest(c),
            "limits":limits,"cost":copy.deepcopy(r["cost"]),"requires_stock":copy.deepcopy(r["requires_stock"]),
            "requires_body":copy.deepcopy(body)}
    return _seal({"capture":capture["hash"],"identities":identity_mapping["hash"],"mapping":mapping["hash"],
        "actor":actor,"native_name":a["native_name"],"profile":{"holder":holder,"abilities":abilities},
        "reviews":reviews,"unmapped":sorted(set(candidates)-set(abilities)),"reviewer":reviewer,
        "status":"private_reviewed_physical_profile","publication_allowed":False})

def physical_summary(mapping):
    p=mapping["packet"]
    if digest(p)!=mapping["hash"] or p["status"]!="private_physical_mapping":
        raise ValueError("Invalid private physical mapping")
    return {"abilities":len(p["capabilities"]),"statuses":{s:sum(r["status"]==s for r in p["capabilities"]) for s in sorted(STATUSES)},
        "unresolved":sum(bool(r["issues"]) for r in p["capabilities"]),"calibrations":len(p["calibrations"]),
        "actors_with_physical_fields":sum(bool(r["physical_fields"]) for r in p["conditions"]),
        "legacy_wounds":len(p["legacy_physical_records"]["wounds"]),"magic_catalog_records":len(p["magic_catalog"]),
        "canonical_activation_allowed":False}


def review_condition(capture,identities,mapping,*,actor,field,source_hash,blocks,
                     prevents_movement,min_recovery_minutes,evidence,reviewer):
    """Preserve an independently established current effect, not its onset.

    Unknown, recovered, or merely historical conditions are not eligible
    unless a reviewer establishes a present limitation from the exact source.
    No duration, lost body part or historical attacker is inferred.
    """
    if mapping!=prepare_physical(capture,identities,reviewer=mapping["packet"]["reviewer"]):
        raise ValueError("Stale physical migration mapping")
    a=next((x for x in mapping["packet"]["conditions"] if x["actor"]==actor),None)
    if a is None or a["alive"] is not True or field not in a["physical_fields"]:
        raise ValueError("Expected living source actor and exact physical field")
    source={"actor":actor,"field":field,"value":a["physical_fields"][field],"actor_hash":a["actor_hash"]}
    value=source["value"]
    if (source_hash!=digest(source) or not isinstance(value,str) or not value.strip()
        or len(value.strip())>4000 or not isinstance(blocks,list)
        or any(not isinstance(b,str) or not b.strip() or b!=b.strip() or len(b)>256 for b in blocks)
        or len(set(blocks))!=len(blocks) or type(prevents_movement) is not bool
        or (min_recovery_minutes is not None and (type(min_recovery_minutes) is not int
            or not 1<=min_recovery_minutes<=525600))
        or not isinstance(evidence,str) or not evidence.strip() or len(evidence)>256 or evidence!=evidence.strip()
        or not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500):
        raise ValueError("Explicit current physical effect review required")
    # Keep an unknown recovery horizon distinct from a claim of permanent injury.
    return _seal({"capture":capture["hash"],"identities":identities["hash"],"mapping":mapping["hash"],
        "actor":actor,"native_name":a["native_name"],"field":field,"source_hash":source_hash,
        "blocks":sorted(blocks),"prevents_movement":prevents_movement,"min_recovery_minutes":min_recovery_minutes,
        "evidence":evidence,"reviewer":reviewer,"description":value.strip(),
        "status":"private_reviewed_prior_condition","publication_allowed":False})
