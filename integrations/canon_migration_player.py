"""Exact source boundary and private player-state review.

Missing inventory evidence is NOT an empty inventory. The source date
is retained as a label; relative runtime minutes do not replace it.
"""
from core.turns import digest
from integrations.canon_migration_mapping import _seal
from integrations.postgres_migration_source import validate_capture,audit_actor_links
from integrations.adventure_migration_session import review_resume

def player_source(capture):
    p=validate_capture(capture)
    audit_actor_links(capture)
    t={s["table"]:s["rows"] for s in p["sections"]}
    b=p["boundary"]
    a=next(r for r in t["actors"] if r["world"]==b["world"] and r["controller"]=="player")
    checkpoints=[r for r in t["canon_checkpoint"] if r["world"] in (b["world"],p["canon_world"])]
    if len(checkpoints)!=2 or {r["world"] for r in checkpoints}!={b["world"],p["canon_world"]}:
        raise ValueError("Both source boundaries required")
    c=checkpoints[0]
    fields=("batch","source_id","scene_no","world_date","endpoint","player_choice_open","choice_scope","forbidden_assumptions")
    if any(c[k]!=r[k] for r in checkpoints for k in fields):
        raise ValueError("Runtime and canonical boundaries disagree")
    if (c["source_id"]!=b["source_id"] or c["scene_no"]!=b["source_scene"]
        or c["endpoint"]!=b["endpoint"] or c["player_choice_open"] is not True):
        raise ValueError("Source boundary differs from stopped runtime")
    snap=[s for s in t["canon_source_snapshots"] if (s["batch"],s["source_id"])==(c["batch"],c["source_id"])]
    if len(snap)!=1 or snap[0]["content_hash"]!=b["source_hash"] or snap[0]["source_role"]!="current_scene":
        raise ValueError("Exact current scene snapshot required")
    batches=[r for r in t["canon_import_batches"] if r["id"]==c["batch"]]
    if len(batches)!=1 or batches[0]["status"]!="reviewed":
        raise ValueError("Current source batch must be reviewed")
    return _seal({"capture":capture["hash"],"boundary":b,"actor":a["id"],"name":a["name"],
        "actor_hash":digest(a),"condition":a["condition"],"profile":a["profile"],
        "calendar_label":c["world_date"],"choice_scope":c["choice_scope"],
        "forbidden_assumptions":c["forbidden_assumptions"],"scene_body_hash":digest(snap[0]["body"]),
        "status":"private_player_source","inventory_complete":False,"canonical_activation_allowed":False})

def review_player_resume(capture,plan,source,*,inventory,status,observation,evidence,reviewer,scope):
    """Require explicit inventory completeness and source references.

    This is trusted human/director review, not an automatic semantic
    inference. References must resolve to exact captured source versions.
    A reviewer must establish inventory completeness; otherwise stop.
    """
    if source!=player_source(capture) or digest(plan["packet"])!=plan["hash"]:
        raise ValueError("Changed exact player source")
    p=source["packet"]
    if plan["packet"]["capture"]!=capture["hash"] or plan["packet"]["boundary"]!=p["boundary"]:
        raise ValueError("Player resume belongs to another source")
    if (not isinstance(evidence,dict) or set(evidence)!={"inventory_complete","inventory","status","observation"}
        or evidence["inventory_complete"] is not True):
        raise ValueError("Unknown inventory is not an empty inventory")
    tables={s["table"]:s["rows"] for s in capture["packet"]["sections"]}
    versions={(r["source_id"],r["content_hash"]):r["body"] for r in tables["canon_source_snapshots"]}
    for kind in ("inventory","status","observation"):
        refs=evidence[kind]
        if not isinstance(refs,list) or not refs:
            raise ValueError("Each reviewed field requires exact source evidence")
        for r in refs:
            if (not isinstance(r,dict) or set(r)!={"source_id","source_hash","quote"}
                or (r["source_id"],r["source_hash"]) not in versions
                or not isinstance(r["quote"],str) or not r["quote"].strip()
                or r["quote"] not in versions[(r["source_id"],r["source_hash"])]):
                raise ValueError("Reviewed player field evidence does not resolve")
    if not any((r["source_id"],r["source_hash"])==(p["boundary"]["source_id"],p["boundary"]["source_hash"])
               for r in evidence["observation"]):
        raise ValueError("Observation must cite exact current scene")
    return review_resume(plan,observation=observation,inventory=inventory,status=status,
        evidence="Exact reviewed player source "+source["hash"]+"; evidence "+digest(evidence),
        reviewer=reviewer,scope=scope)
