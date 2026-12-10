"""Private, read-only capture of the old engine's migration sources.

This is a lossless staging envelope, not a native simulation or authority
to activate canon. All world-scoped base tables are inventoried; known
batch-scoped canonical snapshots are included by import-batch identity.
Unscoped tables are explicitly inventoried rather than guessed. No
provider, GitHub artifact, or shared narrative context is a destination.
"""
from __future__ import annotations
import json
from core.turns import digest

BATCH_TABLES=("canon_source_snapshots","canon_source_edges","canon_memory_cues",
    "canon_travel_memories","canon_world_calibrations","canon_divine_identity_refs",
    "canon_fauna_species","canon_legend_versions","canon_population_profiles",
    "personality_learning_rules")
SOURCE_TABLES={"canon_population_links":"subject_source","canon_population_motive_models":"source_id",
    "canon_population_occupations":"source_id","canon_population_relation_models":"subject_source",
    "population_job_templates":"source_id"}
GLOBAL_TABLES=("director_event_roles","laws","social_occupations")

def _status(s,expected):
    w,r=s["world"],s["runtime"]
    actual={"world":w["id"],"revision":w["revision"],"minute":w["minute"],
        "source_scene":r["source_scene"],"source_id":r["source_id"],
        "source_hash":r["source_hash"],"endpoint":r["endpoint"]}
    if (actual!=expected or r["status"]!="await_player" or r.get("active_request") is not None
        or w["mode"]!="sandbox"):
        raise ValueError("Source runtime differs from reviewed stopped boundary")
    return actual

def _section(name,columns,rows,*,scope):
    rows=sorted(rows,key=lambda row:json.dumps(row,ensure_ascii=False,sort_keys=True,allow_nan=False))
    return {"table":name,"scope":scope,"columns":columns,"count":len(rows),
        "rows":rows,"rows_hash":digest(rows)}

def capture(conn,*,expected,canon_world):
    """Call on a fresh connection, then rollback; no mutations.

    Exact boundary is provided by the trusted operator after reviewing
    live Notion, never inferred from an obsolete stored snapshot.
    """
    from psycopg import sql
    if not isinstance(canon_world,str) or not canon_world or canon_world==expected["world"]:
        raise ValueError("Separate canonical graph and runtime required")
    conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
    def status():
        s=conn.execute("SELECT engine.live_story_status(%s)",(expected["world"],)).fetchone()[0]
        return _status(s,expected)
    before=status()
    columns={}
    for table,column,kind in conn.execute("""
        SELECT c.table_name,c.column_name,c.data_type
        FROM information_schema.columns c
        JOIN information_schema.tables t USING(table_catalog,table_schema,table_name)
        WHERE c.table_schema='engine' AND t.table_type='BASE TABLE'
        ORDER BY c.table_name,c.ordinal_position
    """).fetchall():
        columns.setdefault(table,[]).append({"name":column,"type":kind})
    names={t:{c["name"] for c in cs} for t,cs in columns.items()}
    for required in ("actors","canon_catalog","canon_checkpoint","canon_import_batches",
                     "canon_claim_access","canon_character_state","canon_index_edges"):
        if "world" not in names.get(required,set()):
            raise ValueError("Required source table missing: "+required)
    worlds=(expected["world"],canon_world)
    sections=[]
    batch_ids=[]
    for table,cs in sorted(columns.items()):
        if "world" not in names[table]:
            continue
        q=sql.SQL("SELECT to_jsonb(t) FROM {}.{} t WHERE world IN (%s,%s)").format(
            sql.Identifier("engine"),sql.Identifier(table))
        rows=[r[0] for r in conn.execute(q,worlds).fetchall()]
        sections.append(_section(table,cs,rows,scope="world"))
        if table=="canon_import_batches":
            batch_ids=[r["id"] for r in rows]
    if not batch_ids:
        raise ValueError("Missing canonical import batches")
    for table in BATCH_TABLES:
        if "batch" not in names.get(table,set()) or "world" in names[table]:
            raise ValueError("Expected batch-scoped canonical source: "+table)
        q=sql.SQL("SELECT to_jsonb(t) FROM {}.{} t WHERE batch::text=ANY(%s)").format(
            sql.Identifier("engine"),sql.Identifier(table))
        rows=[r[0] for r in conn.execute(q,([str(b) for b in batch_ids],)).fetchall()]
        sections.append(_section(table,columns[table],rows,scope="batch"))
    # World registry has id rather than world; retain only the two exact
    # source identities. Global definitions are copied as definitions,
    # never as active events or facts. Population relations retain edges
    # from every imported profile, including external target references.
    by_table={s["table"]:s for s in sections}
    source_ids=sorted({str(r["source_id"]) for t in ("canon_source_snapshots","canon_population_profiles")
        for r in by_table[t]["rows"]})
    if not source_ids:
        raise ValueError("Missing canonical source identities")
    scopes=[("worlds","id",list(worlds),"registry")]
    scopes.extend((t,k,source_ids,"source") for t,k in SOURCE_TABLES.items())
    scopes.extend((t,None,None,"definition") for t in GLOBAL_TABLES)
    for table,key,values,kind in scopes:
        if table not in names or (key is not None and key not in names[table]):
            raise ValueError("Missing reviewed source schema: "+table)
        q=sql.SQL("SELECT to_jsonb(t) FROM {}.{} t").format(sql.Identifier("engine"),sql.Identifier(table))
        if key is not None:
            q+=sql.SQL(" WHERE {}::text=ANY(%s)").format(sql.Identifier(key))
        rows=[r[0] for r in conn.execute(q,(values,) if key is not None else ()).fetchall()]
        sections.append(_section(table,columns[table],rows,scope=kind))
    if status()!=before:
        raise ValueError("Source changed during repeatable-read capture")
    sections.sort(key=lambda s:s["table"])
    by_table={s["table"]:s for s in sections}
    for table,world in (("actors",expected["world"]),("canon_catalog",canon_world),
                        ("canon_checkpoint",expected["world"])):
        if not any(r["world"]==world for r in by_table[table]["rows"]):
            raise ValueError("Required source rows missing: "+table)
    if len(by_table["worlds"]["rows"])!=2:
        raise ValueError("Both source world registry records are required")
    omitted=[{"table":t,"columns":cs,"reason":"no approved world/batch scope"}
        for t,cs in sorted(columns.items()) if t not in by_table]
    p={"schema":1,"status":"private_source_captured","boundary":before,
        "canon_world":canon_world,"sections":sections,"unmapped_tables":omitted,
        "canonical_activation_allowed":False}
    return {"packet":p,"hash":digest(p)}

def validate_capture(receipt):
    if (not isinstance(receipt,dict) or set(receipt)!={"packet","hash"}
        or digest(receipt["packet"])!=receipt["hash"]):
        raise ValueError("Exact source capture receipt required")
    p=receipt["packet"]
    if p["schema"]!=1 or p["status"]!="private_source_captured" or p["canonical_activation_allowed"] is not False:
        raise ValueError("Expected inactive private source capture")
    sections=p["sections"]
    names=[s["table"] for s in sections]
    if names!=sorted(set(names)) or set(names)&{s["table"] for s in p["unmapped_tables"]}:
        raise ValueError("Invalid source table inventory")
    for s in sections:
        if s!=_section(s["table"],s["columns"],s["rows"],scope=s["scope"]):
            raise ValueError("Changed source section: "+s["table"])
    return p
