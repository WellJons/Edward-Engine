"""Read-only source intake before a future local canon migration.

Preserve original PostgreSQL rows and Notion snapshot provenance. This is
a private partial migration package, not a native Adventure/Talemate save.
No canonical activation, database writes, external model or credential export.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import os
from core.turns import digest,canonical_json

ROOT=Path(__file__).resolve().parents[1]
# Explicit schema contract, not arbitrary SQL or automatic dumping of
# administrative tables. Other engine subsystems remain unmapped.
WORLD_TABLES=(
    "worlds","canon_checkpoint","canon_catalog","canon_index_edges",
    "canon_import_batches","canon_character_state","canon_agent_grounding",
    "canon_agent_intents","canon_claims","canon_claim_access",
    "canon_relationship_anchors","canon_thread_records","canon_world_records",
    "actors","places","affiliations","relationships","npc_runtime",
    "npc_voice_profiles","npc_temperaments","npc_social_dispositions",
    "psych_profiles","psych_state","psych_memory","psych_themes",
    "director_presence_memory","director_motifs","director_tracks",
    "emotional_echo","abilities","techniques","wounds","combat_physiology",
    "travel_routes","route_knowledge","travel_resources","messages",
    "rehearsal_runs","rehearsal_presence","rehearsal_zones",
    "live_story_runtime","live_story_turns","story_sessions",
    "scene_archive","scene_receipts","scene_actor_memory","scene_world_memory",
    "scene_causal_links","dramatic_threads","arc_obligations","arcs",
)
BATCH_TABLES=("canon_source_snapshots","canon_source_edges","canon_memory_cues")


def rows(conn,table,worlds,batches):
    if table not in WORLD_TABLES+BATCH_TABLES:raise ValueError("Unapproved source table")
    from psycopg import sql
    key="id" if table=="worlds" else "batch" if table in BATCH_TABLES else "world"
    values=batches if key=="batch" else worlds
    query=sql.SQL("SELECT to_jsonb(t)::text FROM engine.{} t WHERE {} = ANY(%s) ORDER BY to_jsonb(t)::text COLLATE \"C\"").format(
        sql.Identifier(table),sql.Identifier(key))
    # Read in a cursor owned by the same repeatable-read transaction.
    with conn.cursor(name="edward_transfer_"+table) as cur:
        cur.execute(query,(list(values),))
        for (raw,) in cur:
            # Preserve PostgreSQL JSON numeric precision and exact source text.
            # Decode only for verification; do not round-trip through floats.
            yield raw


def write_rows(path,items):
    h=sha256();count=0;size=0
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"wb") as stream:
        for item in items:
            if isinstance(item,str):
                if "\n" in item or "\r" in item or not isinstance(json.loads(item),dict):
                    raise ValueError("Expected one complete PostgreSQL JSON object")
                line=(item+"\n").encode("utf-8")
            elif isinstance(item,dict):
                line=(canonical_json(item)+"\n").encode("utf-8")
            else:raise ValueError("Expected complete source row")
            if len(line)>16*1024*1024:raise ValueError("Source row exceeds supported transfer size")
            stream.write(line);h.update(line);count+=1;size+=len(line)
    return {"file":path.name,"rows":count,"bytes":size,"sha256":h.hexdigest()}


def inspect(conn,world):
    from integrations.checkpoint import load_checkpoint
    from integrations.postgres_context import scalar
    checkpoint=load_checkpoint(conn,world)
    graph=scalar(conn,"SELECT engine.canon_graph_world(%s)",(world,))
    runtime=conn.execute("SELECT active_request FROM engine.live_story_runtime WHERE world=%s",(world,)).fetchone()
    if not runtime or runtime[0] is not None:raise ValueError("Active turn must be resolved before transfer")
    worlds=sorted({world,graph})
    batches=[x[0] for x in conn.execute(
        "SELECT id FROM engine.canon_import_batches WHERE world=ANY(%s) ORDER BY id",(worlds,)).fetchall()]
    cp=conn.execute("SELECT batch FROM engine.canon_checkpoint WHERE world=%s",(graph,)).fetchone()
    if not cp or cp[0] not in batches:raise ValueError("Current canon source batch unavailable")
    schema={table:set(columns) for table,columns in conn.execute("""
        SELECT c.table_name,array_agg(c.column_name ORDER BY c.ordinal_position)
        FROM information_schema.columns c JOIN information_schema.tables t
          ON (t.table_schema,t.table_name)=(c.table_schema,c.table_name)
        WHERE c.table_schema='engine' AND t.table_type='BASE TABLE' GROUP BY c.table_name
        """).fetchall()}
    for table in WORLD_TABLES+BATCH_TABLES:
        key="id" if table=="worlds" else "batch" if table in BATCH_TABLES else "world"
        if key not in schema.get(table,set()):
            raise ValueError("Required source table/field missing: "+table)
    omitted=sorted(set(schema)-set(WORLD_TABLES)-set(BATCH_TABLES))
    return {"scope":"director_private_migration_source","world":world,"canonical_graph":graph,
        "checkpoint":checkpoint,"current_batch":cp[0],"worlds":worlds,"batches":batches,
        "available_tables":len(schema),"selected_tables":sorted(WORLD_TABLES+BATCH_TABLES),
        "unmapped_tables":omitted,"migration_ready":False,"canonical_write":False}


def export(conn,world,directory,*,row_reader=rows):
    """Caller owns an explicitly read-only, repeatable-read transaction."""
    mode=conn.execute("SELECT current_setting('transaction_read_only'),current_setting('transaction_isolation')").fetchone()
    if tuple(mode)!=("on","repeatable read"):raise ValueError("Repeatable-read read-only transaction required")
    info=inspect(conn,world)
    directory=Path(directory).resolve()
    if directory.is_relative_to(ROOT):raise ValueError("Private output must be outside checkout")
    directory.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={}
    for table in WORLD_TABLES+BATCH_TABLES:
        files[table]=write_rows(directory/(table+".jsonl"),row_reader(conn,table,info["worlds"],info["batches"]))
    packet={"schema":1,"source":info,"files":files,
        "status":"source_capture_complete","semantic_mapping_complete":False,
        "native_activation_allowed":False,"canonical_write":False}
    result={"packet":packet,"hash":digest(packet)}
    write_rows(directory/"manifest.jsonl",[result])
    verify(directory)
    return result


def verify(directory):
    """Verify row counts, byte hashes and exact source boundary offline."""
    directory=Path(directory).resolve()
    manifest=directory/"manifest.jsonl"
    if manifest.stat().st_size>4*1024*1024:raise ValueError("Invalid source manifest")
    raw=manifest.read_text(encoding="utf-8").splitlines()
    if len(raw)!=1:raise ValueError("Expected single migration manifest")
    envelope=json.loads(raw[0]);p=envelope["packet"]
    if (set(envelope)!={"packet","hash"} or digest(p)!=envelope["hash"]
        or p["schema"]!=1 or p["status"]!="source_capture_complete"
        or p["semantic_mapping_complete"] is not False or p["native_activation_allowed"] is not False
        or p["canonical_write"] is not False or set(p["files"])!=set(WORLD_TABLES+BATCH_TABLES)):
        raise ValueError("Invalid source capture manifest")
    source=p["source"];worlds=set(source["worlds"]);batches=set(source["batches"])
    matching=[];runtime=[];checkpoints=[];world_rows=[];sessions=[]
    for table,meta in p["files"].items():
        if meta["file"]!=table+".jsonl":raise ValueError("Unexpected source filename")
        key="id" if table=="worlds" else "batch" if table in BATCH_TABLES else "world"
        allowed=batches if key=="batch" else worlds
        h=sha256();count=0;size=0
        with (directory/meta["file"]).open("rb") as stream:
            for line in stream:
                h.update(line);count+=1;size+=len(line)
                row=json.loads(line)
                if not isinstance(row,dict) or row.get(key) not in allowed:
                    raise ValueError("Unexpected world/batch row in "+table)
                if table=="canon_source_snapshots" and (row["batch"],row["source_id"])==(source["current_batch"],source["checkpoint"]["scene_id"]):
                    matching.append(row)
                if table=="live_story_runtime" and row["world"]==source["world"]:runtime.append(row)
                if table=="canon_checkpoint" and row["world"]==source["canonical_graph"]:checkpoints.append(row)
                if table=="worlds" and row["id"]==source["world"]:world_rows.append(row)
                if table=="story_sessions" and row["world"]==source["world"]:sessions.append(row)
        if (count,size,h.hexdigest())!=(meta["rows"],meta["bytes"],meta["sha256"]):
            raise ValueError("Changed source table: "+table)
    cp=source["checkpoint"]
    if len(runtime)!=1 or len(checkpoints)!=1 or len(world_rows)!=1 or not sessions:
        raise ValueError("Missing stopped runtime identity")
    r=runtime[0];s=checkpoints[0];w=world_rows[0]
    if (r["status"]!="await_player" or r["active_request"] is not None
        or (r["source_id"],r["source_scene"],r["source_hash"],r["endpoint"])!=(cp["scene_id"],cp["scene_number"],cp["source_hash"],cp["endpoint"])
        or (s["batch"],s["source_id"],s["scene_no"],s["endpoint"])!=(source["current_batch"],cp["scene_id"],cp["scene_number"],cp["endpoint"])
        or (w["revision"],w["minute"])!=(cp["revision"],cp["minute"])
        or any(x["pending_scene"] is not None for x in sessions)):
        raise ValueError("Captured runtime boundary differs from manifest")
    if len(matching)!=1 or matching[0]["content_hash"]!=cp["source_hash"]:
        raise ValueError("Exact current scene source absent")
    if matching[0]["properties"].get("Конечная секунда")!=cp["endpoint"]:
        raise ValueError("Current source endpoint differs")
    return {"status":"source_files_verified","tables":len(p["files"]),
        "rows":sum(x["rows"] for x in p["files"].values()),
        "scene":cp["scene_number"],"revision":cp["revision"],
        "unmapped_tables":len(source["unmapped_tables"]),
        "migration_ready":False,"canonical_write":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    for name in ("inspect","export"):
        s=sub.add_parser(name);s.add_argument("--world",default="rehearsal_live294")
        if name=="export":s.add_argument("--out",required=True,type=Path)
    v=sub.add_parser("verify");v.add_argument("--data",required=True,type=Path)
    args=parser.parse_args()
    if args.command=="verify":
        print(json.dumps(verify(args.data),ensure_ascii=False,indent=2));return
    # Reuse the installed psycopg connection, but require certificate
    # verification for a transfer of complete private source records.
    if not os.environ.get("EDWARD_SSLROOTCERT"):
        parser.error("Configure a trusted PostgreSQL CA in EDWARD_SSLROOTCERT first")
    from edward_director import connect
    with connect() as conn:
        try:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            conn.execute("SET LOCAL statement_timeout = '120s'")
            if args.command=="inspect":
                info=inspect(conn,args.world)
                result={"scene":info["checkpoint"]["scene_number"],"revision":info["checkpoint"]["revision"],
                    "available_tables":info["available_tables"],"selected_tables":len(info["selected_tables"]),
                    "unmapped_tables":len(info["unmapped_tables"]),"migration_ready":False,"canonical_write":False}
            else:
                export(conn,args.world,args.out);result=verify(args.out)
        finally:conn.rollback()
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
