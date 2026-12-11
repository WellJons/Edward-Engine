"""Read-only rehearsal archive integrity audit and verified SQLite backup.

Uses the existing publication validators on every stored boundary. Does
not initialize a Store, open a provider, restore a running simulation,
relabel synthetic data as canon or infer missing historical facts.
"""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from hashlib import sha256
from local_web.store import Store
from local_web.archive_storage import unpack,audit_index,FORMAT,encode,pack,DDL,source,index_quality,quality_proof
from local_web.native_publication import prepare_publication
from integrations.adventure_talemate_checkpoint import MAX_SESSION_TURNS,NATIVE_JOURNAL_LIMIT,native_journal,segment_turns

ROOT=Path(__file__).resolve().parents[1]
MAX_BUNDLE_BYTES=64*1024*1024


def existing(path):
    path=Path(path).resolve()
    if not path.is_file():raise ValueError("Existing SQLite archive required")
    return path


def readonly(path):
    c=sqlite3.connect(existing(path).as_uri()+"?mode=ro",uri=True,timeout=10)
    c.row_factory=sqlite3.Row
    c.execute("PRAGMA query_only=ON")
    return c


def audit(path):
    """Check a consistent snapshot; retain at most two publication bundles."""
    with closing(readonly(path)) as c:
        c.execute("BEGIN")
        if [r[0] for r in c.execute("PRAGMA integrity_check")]!=["ok"]:
            raise ValueError("SQLite integrity check failed")
        if c.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("Archive contains broken references")
        if not Store._native_enabled(c):raise ValueError("Expected native rehearsal archive")
        quality=Store._quality_required(c)
        previous=None;head=None;revision=0;largest=0;total=0;stored_bytes=0;normalized=0;quality_rows=0
        has_quality_index=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='native_archive_quality'").fetchone() is not None
        # The stored chat, reviewed source, paired world, atlas and quality
        # receipts must all agree. No model is asked to interpret the past.
        rows=c.execute("""SELECT p.*,t.channel,t.user_text,t.reply,t.status,
            n.base_pair,n.base_world,n.request_id AS native_request,w.digest AS ref_digest,w.body AS ref_body
            FROM native_publications p LEFT JOIN turns t ON t.request_id=p.request_id
            LEFT JOIN native_requests n ON n.request_id=p.request_id
            LEFT JOIN world_reference w ON w.revision=p.revision ORDER BY p.revision""")
        for r in rows:
            revision+=1
            base=previous["pair"] if previous else None
            expected_pair=head["pair_digest"] if head else None
            expected_world=head["world_digest"] if head else None
            if (r["revision"]!=revision or r["channel"]!="chronicles" or r["status"]!="done"
                or r["native_request"] is None or r["base_pair"]!=expected_pair or r["base_world"]!=expected_world):
                raise ValueError("Discontinuous publication or request chain at revision "+str(revision))
            stored=r["private_json"];stored_bytes+=len(stored.encode("utf-8"))
            if json.loads(stored).get("format")==FORMAT:normalized+=1
            bundle=unpack(c,stored,r["bundle_digest"])
            size=len(encode(bundle).encode("utf-8"));largest=max(largest,size);total+=size
            if quality and "quality" not in bundle:raise ValueError("Missing strict quality receipt")
            command=Store._world_command(c,r["request_id"])
            if command is not None:
                if command!="continue_world" or r["user_text"].casefold()!="продолжай" or previous is None:
                    raise ValueError("Invalid archived world command")
                if quality:
                    prior_turn=previous["pair"]["packet"]["turns"][-1]["packet"]
                    if prior_turn.get("boundary")=="player_decision" or previous["quality"]["receipt"]["packet"]["direction"]["stop_reason"]!="natural_pause":
                        raise ValueError("Archived world command crossed player boundary")
                else:
                    from local_web.fast_play import story_predecessor,EVIDENCE
                    story_predecessor(previous)
                    job=c.execute("SELECT policy FROM native_jobs WHERE request_id=?",(r["request_id"],)).fetchone()
                    if (not job or not json.loads(job["policy"]).get("astra_story_play")
                        or bundle["approval"]["packet"]["evidence"]!=EVIDENCE
                        or bundle["approval"]["packet"]["turn"]["packet"].get("boundary")!="player_decision"):
                        raise ValueError("Missing explicit synthetic story command provenance")
            ready=prepare_publication(bundle,base=base,action=None if command else r["user_text"],previous=previous)
            if (ready["revision"]!=revision or ready["pair_digest"]!=r["pair_digest"]
                or ready["bundle_digest"]!=r["bundle_digest"] or ready["reply"]!=r["reply"]
                or ready["world"]["digest"]!=r["world_digest"] or r["ref_digest"]!=r["world_digest"]
                or r["ref_body"] is None or json.loads(r["ref_body"])!=ready["world"]["reference"]):
                raise ValueError("Published chat, checkpoint or public reference differs at revision "+str(revision))
            Store._check_job_bundle(c,r["request_id"],bundle)
            if has_quality_index:
                proof=c.execute("SELECT * FROM native_archive_quality WHERE revision=?",(revision,)).fetchone()
                if proof is not None:
                    if tuple(proof)!=quality_proof(bundle,revision,r["pair_digest"],r["bundle_digest"]):
                        raise ValueError("Quality index differs from original publication")
                    quality_rows+=1
            previous=bundle;head={"pair_digest":r["pair_digest"],"world_digest":r["world_digest"]}
        if c.execute("SELECT COUNT(*) FROM world_reference").fetchone()[0]!=revision:
            raise ValueError("Unexpected public reference history")
        if c.execute("""SELECT 1 FROM turns t LEFT JOIN native_publications p ON p.request_id=t.request_id
            WHERE t.channel='chronicles' AND t.status='done' AND p.request_id IS NULL""").fetchone():
            raise ValueError("Completed Chronicle text lacks native publication")
        pending=c.execute("""SELECT t.status,j.stage,n.base_pair,n.base_world,n.request_id AS native_request
            FROM turns t LEFT JOIN native_requests n ON n.request_id=t.request_id
            LEFT JOIN native_jobs j ON j.request_id=t.request_id
            WHERE t.channel='chronicles' AND t.status IN ('queued','running')""").fetchall()
        if len(pending)>1:raise ValueError("Multiple pending Chronicle actions")
        for p in pending:
            if (p["native_request"] is None or p["status"]!="queued"
                or p["base_pair"]!=(head["pair_digest"] if head else None)
                or p["base_world"]!=(head["world_digest"] if head else None)):
                raise ValueError("Pending action belongs to a stale base")
        from local_web.reviewed_summary_catalog import records as summary_records
        from local_web.source_direction import _history_config
        summaries=summary_records(c)
        config=_history_config(c)
        if summaries:
            if not previous or not config or config.get("layered") is not True:
                raise ValueError("Unexpected reviewed summary catalog")
            from integrations.adventure_reviewed_summaries import validate as validate_summaries
            from core.turns import digest
            turns=previous["pair"]["packet"]["turns"]
            ctx={"scope":"synthetic","turn":turns[-1],"prior":turns[:-1]}
            validate_summaries({"packet":ctx,"hash":digest(ctx)},summaries)
        journal_count=0;minute=None;active_turn_count=0;segment_number=0
        if previous:
            data=previous["pair"]["packet"]
            active_turn_count=len(segment_turns(data["turns"],data.get("segment")))
            segment_number=(revision-1)//MAX_SESSION_TURNS+1
            world,log=native_journal(data["world"])
            journal_count=len(log);minute=world["minute"]
        from local_web.native_arc_catalog import audit as audit_arcs
        arc_records=audit_arcs(c,previous["pair"]["packet"]["turns"] if previous else [])
        from local_web.native_preparation import audit as audit_preparations
        preparation_records=audit_preparations(c)
        has_index=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='native_archive_turns'").fetchone()
        index=audit_index(c) if has_index else {"indexed_turns":0,"indexed_events":0,"objects":0,"object_bytes":0}
        if normalized and index["indexed_turns"]!=revision:
            raise ValueError("Normalized source index differs from global head")
        if not normalized and index["indexed_turns"]:
            raise ValueError("Unexpected source index without normalized publications")
        if has_quality_index and c.execute("SELECT COUNT(*) FROM native_archive_quality").fetchone()[0]!=quality_rows:
            raise ValueError("Unexpected quality proof outside publication chain")
        return {"schema":1,"scope":"synthetic","status":"integrity_verified",
            "canonical":False,"semantic_quality_verified":False,"revision":revision,
            "quality_required":quality,"pending_stage":pending[0]["stage"] if pending else None,
            "pending_action":bool(pending),"ready_for_stopped_migration":not pending,
            "minute":minute,"head_pair":head["pair_digest"] if head else None,
            "capacity":{"session_turn_limit":MAX_SESSION_TURNS,
                "remaining_diagnostic_turns":max(0,MAX_SESSION_TURNS-active_turn_count),
                "active_segment":segment_number,"active_segment_turns":active_turn_count,
                "automatic_segment_rollover":True,
                "native_journal_entries":journal_count,"retained_journal_limit":NATIVE_JOURNAL_LIMIT,
                "largest_bundle_bytes":largest,"total_private_bundle_bytes":total,
                "bundle_limit_bytes":MAX_BUNDLE_BYTES},
            "storage":{"normalized_publications":normalized,"manifest_bytes":stored_bytes,"indexed_quality_receipts":quality_rows,
                "reviewed_summary_records":len(summaries),"reviewed_arc_records":arc_records,"reviewed_preparation_records":preparation_records,**index}}


def verified_backup(source,destination):
    """SQLite's online backup includes committed WAL data, never a raw copy."""
    source=existing(source);target=Path(destination).resolve()
    if target==source or target.is_relative_to(ROOT):raise ValueError("Use a new private backup outside checkout")
    target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    try:
        with closing(readonly(source)) as src, closing(sqlite3.connect(target)) as dst:
            src.backup(dst)
        # A standalone transport archive must not rely on a sidecar WAL.
        with closing(sqlite3.connect(target)) as dst:
            if dst.execute("PRAGMA journal_mode=DELETE").fetchone()[0].lower()!="delete":
                raise ValueError("Could not finalize standalone backup")
        result=audit(target)
        # No restore is performed; an exact byte digest allows subsequent
        # transport verification. Reopening with Store could change bytes.
        h=sha256()
        with target.open("rb") as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b""):h.update(chunk)
        return result|{"backup_sha256":h.hexdigest(),"backup_bytes":target.stat().st_size}
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def compact_backup(source_path,destination):
    """Normalize legacy rows in a NEW verified copy, never the active database."""
    target=Path(destination).resolve()
    original=verified_backup(source_path,target)
    try:
        with closing(sqlite3.connect(target)) as c:
            c.row_factory=sqlite3.Row
            c.execute("PRAGMA foreign_keys=ON")
            c.executescript(DDL)
            c.execute("BEGIN IMMEDIATE")
            for revision in range(1,original["revision"]+1):
                row=c.execute("SELECT private_json,bundle_digest,pair_digest FROM native_publications WHERE revision=?",(revision,)).fetchone()
                if row is None:raise ValueError("Missing publication during compaction")
                bundle=unpack(c,row["private_json"],row["bundle_digest"])
                if json.loads(row["private_json"]).get("format")!=FORMAT:
                    raw=row["private_json"];stored=pack(c,raw,row["bundle_digest"])
                    c.execute("UPDATE native_publications SET private_json=? WHERE revision=?",(stored,revision))
                index_quality(c,bundle,revision,row["pair_digest"],row["bundle_digest"])
            c.commit()
            c.execute("VACUUM")
        result=audit(target)
        if any(result[k]!=original[k] for k in ("revision","head_pair","pending_action","quality_required","capacity")):
            raise ValueError("Compaction changed archive boundary or logical history")
        h=sha256()
        with target.open("rb") as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b""):h.update(chunk)
        return result|{"backup_sha256":h.hexdigest(),"backup_bytes":target.stat().st_size,
            "original_backup_bytes":original["backup_bytes"],"source_unchanged":True}
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def export_source(path,entry_id,out):
    # This is local director-only evidence. It is not a public chat API.
    target=Path(out).resolve()
    if target.is_relative_to(ROOT):raise ValueError("Use private output outside checkout")
    with closing(readonly(path)) as c:
        c.execute("BEGIN")
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='native_archive_turns'").fetchone():
            raise ValueError("Archive index unavailable; compact a verified copy first")
        r=source(c,entry_id)
        if r is None:raise ValueError("Reviewed source is not indexed")
        head=c.execute("SELECT revision FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
        if head is None or r["revision"]>head["revision"]:raise ValueError("Source outside published history")
        published=c.execute("SELECT private_json,bundle_digest FROM native_publications WHERE revision=?",(r["revision"],)).fetchone()
        if published is None:raise ValueError("Source publication missing")
        bundle=unpack(c,published["private_json"],published["bundle_digest"])
        t=bundle["pair"]["packet"]["turns"][-1]["packet"]
        if t["revision"]!=r["revision"] or r["entry"] not in [t["action"],*t["consequences"]]:
            raise ValueError("Indexed source does not match exact published evidence")
    target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as file:
        file.write(encode({"scope":"synthetic","source":r,"canonical":False,
            "knowledge_granted":False}))
    return {"status":"source_exported","entry_id":entry_id,"revision":r["revision"],"canonical":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,required=True)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("audit")
    b=sub.add_parser("backup");b.add_argument("--out",type=Path,required=True)
    x=sub.add_parser("compact-backup");x.add_argument("--out",type=Path,required=True)
    e=sub.add_parser("source");e.add_argument("--entry-id",type=int,required=True);e.add_argument("--out",type=Path,required=True)
    a=parser.parse_args()
    path=a.data.resolve()/"chat.sqlite3"
    if path.is_relative_to(ROOT):parser.error("Use private data outside checkout")
    if a.command=="audit":result=audit(path)
    elif a.command=="backup":result=verified_backup(path,a.out)
    elif a.command=="compact-backup":result=compact_backup(path,a.out)
    else:result=export_source(path,a.entry_id,a.out)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
