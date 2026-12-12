"""Read-only management API alternative to the PostgreSQL password.

One SQL SELECT captures the complete existing migration inventory in one
statement snapshot. No grants, functions, writes or server-side exports.
"""
import json
import re
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from core.turns import digest
from integrations.postgres_migration_source import (
    BATCH_TABLES,SOURCE_TABLES,GLOBAL_TABLES,_section,_status,validate_capture,audit_actor_links,
)

SCHEMA_SQL="""SELECT c.table_name,jsonb_agg(jsonb_build_object('name',c.column_name,'type',c.data_type) ORDER BY c.ordinal_position) AS columns
FROM information_schema.columns c
JOIN information_schema.tables t USING(table_catalog,table_schema,table_name)
WHERE c.table_schema='engine' AND t.table_type='BASE TABLE'
GROUP BY c.table_name ORDER BY c.table_name"""

def literal(s):
    if not isinstance(s,str) or not re.fullmatch(r"[a-zA-Z0-9_:\-]+",s):
        raise ValueError("Invalid source identity")
    return "'"+s+"'"

def ident(s):
    if not re.fullmatch(r"[a-z_][a-z0-9_]*",s):
        raise ValueError("Unexpected engine schema identifier")
    return '"'+s+'"'

def status_sql(world):
    return ("SELECT jsonb_build_object('world',to_jsonb(w),'runtime',to_jsonb(r)) AS status "
        "FROM engine.worlds w JOIN engine.live_story_runtime r ON r.world=w.id WHERE w.id="+literal(world))

def inventory(rows):
    cols={}
    for row in rows:
        t=row["table_name"];ident(t)
        if t in cols or not isinstance(row["columns"],list) or not row["columns"]:
            raise ValueError("Invalid source schema inventory")
        cols[t]=row["columns"]
    return cols

def query_plan(columns,expected,canon_world):
    if canon_world==expected["world"]:raise ValueError("Separate source worlds required")
    worlds="("+literal(expected["world"])+","+literal(canon_world)+")"
    names={t:{c["name"] for c in cs} for t,cs in columns.items()}
    for t in ("actors","canon_catalog","canon_checkpoint","canon_import_batches",
              "canon_claim_access","canon_character_state","canon_index_edges"):
        if "world" not in names.get(t,set()):raise ValueError("Missing world table "+t)
    specs={t:("world","world IN "+worlds) for t in columns if "world" in names[t]}
    for t in BATCH_TABLES:
        if "batch" not in names.get(t,set()) or t in specs:raise ValueError("Missing batch table "+t)
        specs[t]=("batch","batch::text IN (SELECT id FROM batches)")
    specs["worlds"]=("registry","id IN "+worlds)
    for t,k in SOURCE_TABLES.items():
        specs[t]=("source",ident(k)+"::text IN (SELECT id FROM sources)")
    for t in GLOBAL_TABLES:specs[t]=("definition","TRUE")
    if set(specs)-set(columns):raise ValueError("Missing source tables")
    cte=("WITH batches AS (SELECT id::text AS id FROM engine.canon_import_batches WHERE world IN "+worlds+
        "), sources AS (SELECT source_id::text AS id FROM engine.canon_source_snapshots WHERE batch::text IN (SELECT id FROM batches)"
        " UNION SELECT source_id::text AS id FROM engine.canon_population_profiles WHERE batch::text IN (SELECT id FROM batches)) ")
    parts=[]
    for t,(_,where) in sorted(specs.items()):
        parts.append("SELECT "+literal(t)+" AS name, count(*) AS n, coalesce(jsonb_agg(to_jsonb(x)),'[]'::jsonb) AS payload FROM engine."+ident(t)+" x WHERE "+where)
    parts.append("SELECT '__status__',1,status FROM ("+status_sql(expected["world"])+") s")
    return cte+" UNION ALL ".join(parts),specs

def capture_api(query,*,expected,canon_world):
    columns=inventory(query(SCHEMA_SQL))
    sql,specs=query_plan(columns,expected,canon_world)
    rows=query(sql)
    by={}
    for row in rows:
        name=row["name"]
        if name in by:raise ValueError("Duplicate captured table")
        by[name]=row
    if set(by)!=set(specs)|{"__status__"}:raise ValueError("Incomplete management API export")
    before=_status(by.pop("__status__")["payload"],expected)
    sections=[]
    for name,row in sorted(by.items()):
        payload=row["payload"]
        if not isinstance(payload,list) or int(row["n"])!=len(payload):
            raise ValueError("Truncated source table "+name)
        sections.append(_section(name,columns[name],payload,scope=specs[name][0]))
    if inventory(query(SCHEMA_SQL))!=columns:raise ValueError("Source schema changed during export")
    latest=query(status_sql(expected["world"]))
    if len(latest)!=1 or _status(latest[0]["status"],expected)!=before:
        raise ValueError("Source runtime changed during export")
    tables={s["table"]:s["rows"] for s in sections}
    if not tables["canon_import_batches"] or not tables["canon_source_snapshots"]:
        raise ValueError("Incomplete canonical import")
    for t,w in (("actors",expected["world"]),("canon_checkpoint",expected["world"]),("canon_catalog",canon_world)):
        if not any(r["world"]==w for r in tables[t]):raise ValueError("Required source rows missing: "+t)
    if {r["id"] for r in tables["worlds"]}!={expected["world"],canon_world}:
        raise ValueError("Missing source world registry")
    p={"schema":1,"status":"private_source_captured","boundary":before,"canon_world":canon_world,
        "sections":sections,"unmapped_tables":[{"table":t,"columns":cs,"reason":"no approved world/batch scope"}
            for t,cs in sorted(columns.items()) if t not in specs],"canonical_activation_allowed":False}
    result={"packet":p,"hash":digest(p)}
    return result,validate_capture(result),audit_actor_links(result)

def management_query(project,token):
    if not re.fullmatch(r"[a-z0-9]{20}",project) or not token or any(c.isspace() for c in token):
        raise ValueError("Expected project reference and local access token")
    url="https://api.supabase.com/v1/projects/"+project+"/database/query/read-only"
    def query(sql):
        req=Request(url,data=json.dumps({"query":sql}).encode("utf-8"),
            headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Accept":"application/json"},method="POST")
        try:
            with urlopen(req,timeout=120) as response:
                raw=response.read(64*1024*1024+1)
        except HTTPError as exc:
            raise RuntimeError("Supabase read-only API HTTP "+str(exc.code)) from None
        except (URLError,TimeoutError):
            raise RuntimeError("Supabase read-only API connection failed") from None
        if len(raw)>64*1024*1024:raise ValueError("Source export exceeds private size budget")
        result=json.loads(raw)
        if not isinstance(result,list) or any(not isinstance(row,dict) for row in result):
            raise ValueError("Unexpected management API response")
        return result
    return query
