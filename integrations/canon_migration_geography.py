"""Private geography/politics projection from an exact old-engine capture.

Do not turn old model counters into canonical resources, historical travel
into current edges, unknown actor positions into map nodes, or catalog
summaries into universal knowledge. No model calls or live writes.
"""
from __future__ import annotations
import copy
from core.turns import digest
from integrations.postgres_migration_source import validate_capture,audit_actor_links
from integrations.canon_migration_mapping import _index,_seal

WORLD_KINDS={"Город / место","Государство","Организация","Религия","Общество / право"}

def prepare_geography(capture,*,reviewer):
    p=validate_capture(capture)
    audit_actor_links(capture)
    if not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500:
        raise ValueError("Explicit private source review required")
    w=p["boundary"]["world"]
    tables={s["table"]:s["rows"] for s in p["sections"]}
    def active(t):
        return [r for r in tables[t] if r["world"]==w]
    places=_index(active("places"),("id",))
    factions=_index(active("factions"),("id",))
    actors=_index(active("actors"),("id",))
    routes=_index(active("travel_routes"),("id",))
    snapshots=_index(tables["canon_source_snapshots"],("batch","source_id"))
    # Rule ids may occur across import versions. Resolve exact id/hash,
    # retaining duplicate equivalent rows rather than selecting latest blindly.
    rules={}
    for rule in tables["canon_world_calibrations"]:
        key=(rule["rule_id"],rule["source_hash"])
        rules.setdefault(key,[]).append(rule)
    def binding_rule(binding):
        matches=rules.get((binding["rule_id"],binding["source_hash"]),[])
        if not matches:
            raise ValueError("Missing canonical binding rule")
        for r in matches:
            if snapshots.get((r["batch"],r["source_id"]),{}).get("content_hash")!=r["source_hash"]:
                raise ValueError("Calibration source snapshot mismatch")
        if len({digest([r["value"],r["evidence"]]) for r in matches})!=1:
            raise ValueError("Ambiguous canonical binding rule")
        return {"binding_hash":digest(binding),"rule_id":binding["rule_id"],
            "source_hash":binding["source_hash"],"rule_hashes":sorted(digest(r) for r in matches),
            "value":matches[0]["value"],"evidence":matches[0]["evidence"]}
    pb=_index(active("canon_place_bindings"),("place",))
    fb=_index(active("canon_polity_bindings"),("faction",))
    models=_index(active("live_polity_models"),("faction",))
    if set(pb)-set(places) or set(fb)-set(factions) or set(models)-set(factions):
        raise ValueError("Orphan location or polity binding")
    pos=[]
    for (aid,),a in sorted(actors.items()):
        known=(a["location"],) in places
        pos.append({"actor":aid,"source_location":a["location"],"actor_hash":digest(a),
            "status":"registered_place" if known else "unresolved_location",
            "native_placement_allowed":known})
    if any(a["controller"]=="player" and (a["location"],) not in places for a in actors.values()):
        raise ValueError("Human boundary lacks registered place")
    place_records=[]
    for key,r in sorted(places.items()):
        b=pb.get(key)
        place_records.append({"id":r["id"],"name":r["name"],"region":r["region"],
            "row_hash":digest(r),"binding":binding_rule(b) if b else None,
            "model_shelter":b["model_shelter"] if b else None})
    polity_records=[]
    for key,r in sorted(factions.items()):
        b=fb.get(key)
        model=models.get(key)
        if model and (not b or model["rule_id"]!=b["rule_id"]):
            raise ValueError("Polity model and canonical binding mismatch")
        polity_records.append({"id":r["id"],"name":r["name"],"row_hash":digest(r),
            "binding":binding_rule(b) if b else None,
            "legacy_runtime_model":copy.deepcopy(model),
            "legacy_runtime_row":copy.deepcopy(r),"native_stock_activation_allowed":False})
    affiliations=[]
    for r in active("affiliations"):
        if (r["actor"],) not in actors or (r["faction"],) not in factions:
            raise ValueError("Unresolved faction affiliation")
        affiliations.append(copy.deepcopy(r))
    constituents=[]
    for r in active("canon_polity_constituents"):
        if (r["polity"],) not in factions:
            raise ValueError("Unresolved polity constituent parent")
        # A member may be an unregistered cultural/territorial identity.
        # Preserve its original type and source; never add a new faction.
        constituents.append(copy.deepcopy(r))
    route_records=[]
    for key,r in sorted(routes.items()):
        if ((r["origin"],) not in places or (r["destination"],) not in places
            or r["origin"]==r["destination"] or type(r["distance_m"]) is not int
            or r["distance_m"]<=0 or type(r["open"]) is not bool):
            raise ValueError("Invalid old runtime route")
        route_records.append({"id":r["id"],"source_hash":digest(r),"source":copy.deepcopy(r),
            "native_duration":None,"status":"requires_explicit_duration_review"})
    for r in active("journeys"):
        if (r["actor"],) not in actors or (r["route"],) not in routes:
            raise ValueError("Unresolved old journey source")
    catalog=[]
    for r in tables["canon_world_records"]:
        if r["world"]!=p["canon_world"] or r["kind"] not in WORLD_KINDS:
            continue
        snap=snapshots.get((r["batch"],r["source_id"]))
        catalog.append({"record_hash":digest(r),"record":copy.deepcopy(r),
            "source_hash":snap["content_hash"] if snap else None,
            "status":"private_source_reference" if snap else "source_review_required"})
    catalog.sort(key=lambda r:r["record_hash"])
    return _seal({"schema":1,"capture":capture["hash"],"boundary":p["boundary"],
        "places":place_records,"positions":pos,"polities":polity_records,
        "affiliations":affiliations,"constituents":constituents,
        "routes":route_records,"journeys":active("journeys"),
        "historical_travel":copy.deepcopy(tables["canon_travel_memories"]),
        "world_catalog":catalog,"reviewer":reviewer,
        "status":"private_geography_mapping","canonical_activation_allowed":False})

def review_route_durations(capture,mapping,*,locations,reviews,reviewer):
    """Only explicit reviewed time conversions; no implicit walking speed.

    RouteBinding has one duration per directed edge, not per transport
    mode. Reject simultaneous overlapping reviewed modes instead of
    silently merging them. Historical memories are never edge candidates.
    """
    if mapping!=prepare_geography(capture,reviewer=mapping["packet"]["reviewer"]):
        raise ValueError("Stale geography mapping")
    p=mapping["packet"]
    if (not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500
        or not isinstance(locations,dict) or set(locations)!={r["id"] for r in p["places"]}
        or any(not isinstance(v,str) or not v.strip() for v in locations.values())
        or len(set(locations.values()))!=len(locations)
        or not isinstance(reviews,list)):
        raise ValueError("Exact reviewed location mapping required")
    candidates={r["id"]:r for r in p["routes"]}
    selected=[]
    used=set()
    ids=set()
    for r in reviews:
        if (not isinstance(r,dict) or set(r)!={"route","source_hash","minutes","evidence"}
            or r["route"] not in candidates or r["route"] in ids
            or type(r["minutes"]) is not int or r["minutes"]<1
            or not isinstance(r["evidence"],str) or not r["evidence"].strip() or len(r["evidence"])>2000):
            raise ValueError("Exact explicit route conversion review required")
        c=candidates[r["route"]]
        if r["source_hash"]!=c["source_hash"]:
            raise ValueError("Changed source route")
        s=c["source"]
        key=(locations[s["origin"]],locations[s["destination"]])
        if key in used:
            raise ValueError("Multiple reviewed modes for the same native edge")
        used.add(key)
        ids.add(r["route"])
        selected.append({"origin":key[0],"destination":key[1],"minutes":r["minutes"],"open":s["open"]})
    return _seal({"capture":capture["hash"],"mapping":mapping["hash"],"locations":locations,
        "native_routes":selected,"reviewed":reviews,"unmapped_routes":sorted(set(candidates)-ids),
        "reviewer":reviewer,"status":"private_reviewed_route_projection","publication_allowed":False})

def geography_summary(mapping):
    p=mapping["packet"]
    if digest(p)!=mapping["hash"] or p["status"]!="private_geography_mapping":
        raise ValueError("Invalid private geography mapping")
    return {"places":len(p["places"]),"polities":len(p["polities"]),
        "unresolved_actor_locations":sum(r["status"]=="unresolved_location" for r in p["positions"]),
        "runtime_route_candidates":len(p["routes"]),"historical_travel_records":len(p["historical_travel"]),
        "world_catalog_records":len(p["world_catalog"]),"native_stock_activation_allowed":False,
        "canonical_activation_allowed":False}
