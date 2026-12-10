"""Private source-version inventory and exact reviewed historical excerpts.

A legacy scene body is not automatically a player's recollection. Source
versions remain immutable. No invented dialogue, chronology or audiences.
"""
from core.turns import digest
from integrations.canon_migration_mapping import _seal
from integrations.postgres_migration_source import validate_capture

ROLES={"current_scene","historical_scene","predecessor","scene"}

def inventory(capture,*,live_supplement=None):
    p=validate_capture(capture)
    t={s["table"]:s["rows"] for s in p["sections"]}
    batches={b["id"]:b for b in t["canon_import_batches"]}
    versions={}
    for s in t["canon_source_snapshots"]:
        b=batches.get(s["batch"])
        if b is None:
            raise ValueError("Unresolved source batch")
        if s["source_role"] not in ROLES or b["world"]!=p["canon_world"]:
            continue
        key=(s["source_id"],s["content_hash"])
        if not isinstance(s["body"],str) or not s["body"].strip():
            raise ValueError("Missing historical source body")
        item=versions.setdefault(key,{"source_id":key[0],"source_hash":key[1],
            "body_hash":digest(s["body"]),"references":[]})
        if item["body_hash"]!=digest(s["body"]):
            raise ValueError("Conflicting body for exact source version")
        item["references"].append({"batch":s["batch"],"role":s["source_role"],
            "batch_status":b["status"],"row_hash":digest(s)})
    if live_supplement is not None:
        from integrations.canon_migration_live_sources import validate_live_history
        live=validate_live_history(capture,live_supplement)
        for r in live["documents"]:
            d=r["document"]
            key=(d["source_id"],r["source_hash"])
            if key in versions:
                raise ValueError("Duplicate live historical version")
            versions[key]={"source_id":key[0],"source_hash":key[1],"body_hash":r["body_hash"],
                "references":[{"origin":"live_notion_excerpt","page_url":d["page_url"],
                    "source_version":d["source_version"],"scene_order":d["scene_order"],
                    "row_hash":digest(d)}]}
    rows=[]
    for key,v in sorted(versions.items()):
        v["references"].sort(key=lambda r:r["row_hash"])
        rows.append(v)
    return _seal({"capture":capture["hash"],"boundary":p["boundary"],"versions":rows,
        "status":"private_history_inventory","canonical_activation_allowed":False,
        **({"live_supplement":live_supplement["hash"]} if live_supplement is not None else {})})

def review_history(capture,source_inventory,*,viewer,decisions,reviewer,live_supplement=None):
    """Select exact passages from an explicitly adjudicated set of versions.

    Only excerpts with independently reviewed personal access enter the
    archive. Off-screen narration, secrets and excluded versions stay in
    the private capture. Order is the reviewed list, not source timestamps.
    """
    if source_inventory!=inventory(capture,live_supplement=live_supplement):
        raise ValueError("Changed historical source inventory")
    if (not isinstance(viewer,str) or not viewer.strip() or not isinstance(reviewer,str)
        or not reviewer.strip() or len(reviewer)>500 or not isinstance(decisions,list)):
        raise ValueError("Explicit historical perspective review required")
    p=capture["packet"]
    tables={s["table"]:s["rows"] for s in p["sections"]}
    player=[a for a in tables["actors"] if a["world"]==p["boundary"]["world"] and a["controller"]=="player"]
    if len(player)!=1 or viewer!=player[0]["name"]:
        raise ValueError("Historical viewer must be the captured protagonist")
    indexed={(v["source_id"],v["source_hash"]):v for v in source_inventory["packet"]["versions"]}
    bodies={(s["source_id"],s["content_hash"]):s["body"] for s in tables["canon_source_snapshots"]
            if (s["source_id"],s["content_hash"]) in indexed}
    if live_supplement is not None:
        for r in live_supplement["packet"]["documents"]:
            d=r["document"]
            bodies[(d["source_id"],r["source_hash"])]=d["excerpt"]
    seen=set()
    selected=set()
    archived=[]
    omitted=[]
    for r in decisions:
        if not isinstance(r,dict) or set(r)!={"source_id","source_hash","decision","evidence","passages"}:
            raise ValueError("Exact source version decision required")
        key=(r["source_id"],r["source_hash"])
        if key not in indexed or key in seen or r["decision"] not in ("include","exclude","defer"):
            raise ValueError("Invalid source version decision")
        if not isinstance(r["evidence"],str) or not r["evidence"].strip() or len(r["evidence"])>2000:
            raise ValueError("Independent source review evidence required")
        if not isinstance(r["passages"],list):
            raise ValueError("Explicit reviewed passages required")
        seen.add(key)
        if r["decision"]!="include":
            if r["passages"]:
                raise ValueError("Excluded or deferred versions cannot supply text")
            omitted.append({"source_id":key[0],"source_hash":key[1],"decision":r["decision"]})
            continue
        if key[0] in selected or not r["passages"]:
            raise ValueError("One reviewed version per historical source")
        selected.add(key[0])
        last=0
        body=bodies[key]
        for passage in r["passages"]:
            if (not isinstance(passage,dict) or set(passage)!={"start","end","text","access_evidence"}
                or type(passage["start"]) is not int or type(passage["end"]) is not int
                or not last<=passage["start"]<passage["end"]<=len(body)
                or body[passage["start"]:passage["end"]]!=passage["text"]
                or not passage["text"].strip() or len(passage["text"])>12000
                or not isinstance(passage["access_evidence"],str) or not passage["access_evidence"].strip()
                or len(passage["access_evidence"])>2000):
                raise ValueError("Exact nonoverlapping personally accessible source excerpt required")
            last=passage["end"]
            archived.append({"source_id":key[0],"source_hash":key[1],"body_hash":indexed[key]["body_hash"],
                "start":passage["start"],"end":passage["end"],"text":passage["text"],
                "access_evidence":passage["access_evidence"]})
    if seen!=set(indexed):
        raise ValueError("Every source version needs an explicit disposition")
    return _seal({"capture":capture["hash"],"inventory":source_inventory["hash"],"viewer":viewer,
        "reviewer":reviewer,"decisions":decisions,"passages":archived,"omitted":omitted,
        "status":"private_reviewed_historical_perspective","canonical_activation_allowed":False})
