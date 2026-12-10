"""Private supplemental live Notion historical excerpts.

The database capture remains byte-for-byte unchanged. These are reviewed
excerpts from independently read pages, NOT database rows or full-page
copies. A reviewer's assertion of live provenance is not a network attestation.
No current scene/card replacement, writes to Notion, or automatic inclusion.
"""
from datetime import datetime
import uuid
from core.turns import digest
from integrations.canon_migration_mapping import _seal
from integrations.postgres_migration_source import validate_capture

def prepare_live_history(capture,*,documents,reviewer):
    p=validate_capture(capture)
    if not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500:
        raise ValueError("Explicit live source reviewer required")
    if not isinstance(documents,list) or not 1<=len(documents)<=500:
        raise ValueError("Explicit live historical excerpt collection required")
    tables={s["table"]:s["rows"] for s in p["sections"]}
    # Never allow a supplement to replace the exact stopped scene or the
    # protagonist's personal card. They have their own migration gates.
    protected={p["boundary"]["source_id"]}
    protected.update(r["source_id"] for r in tables["canon_character_state"]
        if r["world"]==p["boundary"]["world"])
    seen=set()
    rows=[]
    for d in documents:
        if not isinstance(d,dict) or set(d)!={"source_id","page_url","source_version",
                "scene_order","canon_status","excerpt","evidence"}:
            raise ValueError("Exact live source metadata and excerpt required")
        try:
            sid=str(uuid.UUID(d["source_id"]))
            timestamp=datetime.fromisoformat(d["source_version"].replace("Z","+00:00"))
        except (ValueError,TypeError,AttributeError) as exc:
            raise ValueError("Invalid live page identity or version label") from exc
        if (d["source_id"]!=sid or sid in protected or sid in seen or timestamp.tzinfo is None
            or d["page_url"]!="https://app.notion.com/p/"+sid.replace("-","")
            or type(d["scene_order"]) is not int or not 0<=d["scene_order"]<p["boundary"]["source_scene"]
            or d["canon_status"]!="Канон"
            or not isinstance(d["excerpt"],str) or not d["excerpt"].strip() or len(d["excerpt"])>12000
            or not isinstance(d["evidence"],str) or not d["evidence"].strip() or len(d["evidence"])>2000):
            raise ValueError("Historical live source is not eligible for supplemental review")
        seen.add(sid)
        rows.append({"document":d,"source_hash":"notion-excerpt-sha256:"+digest(d),
            "body_hash":digest(d["excerpt"]),"body_extent":"reviewed_excerpt_only"})
    return _seal({"capture":capture["hash"],"boundary":p["boundary"],"documents":rows,
        "reviewer":reviewer,"status":"private_live_historical_supplement",
        "canonical_activation_allowed":False})

def validate_live_history(capture,supplement):
    p=supplement["packet"]
    if supplement!=prepare_live_history(capture,documents=[r["document"] for r in p["documents"]],
            reviewer=p["reviewer"]):
        raise ValueError("Changed live historical supplement")
    return p
