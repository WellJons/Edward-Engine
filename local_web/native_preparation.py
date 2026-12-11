"""Private immutable preparation ledger tied to a stopped published head."""
import json
from local_web.store import Store,Conflict
from local_web.archive_storage import unpack
from local_web.jobs import sealed
from integrations.adventure_preparation import stage,validate

DDL="""CREATE TABLE IF NOT EXISTS native_preparations(
    base_pair TEXT PRIMARY KEY REFERENCES native_publications(pair_digest),
    record_hash TEXT NOT NULL UNIQUE,body TEXT NOT NULL);"""

def _exists(c):
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='native_preparations'").fetchone() is not None

def at(c,pair_hash):
    if pair_hash is None or not _exists(c):return None
    row=c.execute("SELECT record_hash,body FROM native_preparations WHERE base_pair=?",(pair_hash,)).fetchone()
    if row is None:return None
    from integrations.adventure_preparation import checked
    r=json.loads(row["body"]);p=checked(r)
    if r["hash"]!=row["record_hash"] or p["pair"]!=pair_hash:raise ValueError("Invalid stored native preparation")
    return r

def _head(c):
    if not Store._native_enabled(c) or not Store._quality_required(c):
        raise Conflict("Strict native rehearsal required")
    if not c.execute("SELECT 1 FROM settings WHERE key='world_review_required' AND value='1'").fetchone():
        raise Conflict("Independent world review required")
    if c.execute("SELECT 1 FROM turns WHERE channel='chronicles' AND status IN ('queued','running')").fetchone():
        raise Conflict("Resolve pending request before preparing world")
    row=c.execute("SELECT private_json,bundle_digest,pair_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
    if row is None:raise Conflict("Approved native head required")
    pair=unpack(c,row["private_json"],row["bundle_digest"])["pair"]
    if pair["sha256"]!=row["pair_digest"]:raise ValueError("Prepared base identity differs")
    if at(c,pair["sha256"]) is not None:raise Conflict("One reviewed preparation already retained at this head")
    return pair

def prepare(store,*,kind,brief,proposal,decision):
    """Run original staging in the private Concordia process; save only on CAS."""
    with store.db() as c:
        c.execute("BEGIN")
        pair=_head(c)
    record=stage(pair,kind=kind,brief=brief,proposal=proposal,decision=decision)
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        if _head(c)!=pair:raise Conflict("Published base changed during preparation")
        c.execute("INSERT INTO native_preparations VALUES(?,?,?)",(pair["sha256"],record["hash"],sealed(record)))
    return record

def for_request(store,request,base):
    with store.db() as c:
        c.execute("BEGIN")
        row=c.execute("SELECT n.base_pair,t.status FROM native_requests n JOIN turns t ON t.request_id=n.request_id WHERE n.request_id=?",(request,)).fetchone()
        if row is None or row["status"]!="queued" or row["base_pair"]!=(base["sha256"] if base else None):
            raise Conflict("Preparation request belongs to stale head")
        r=at(c,row["base_pair"])
    if r is not None:validate(base,r)
    return r

def require_candidate(c,request,candidate):
    """Exact persisted prelude required; never accept an injected or omitted one."""
    row=c.execute("SELECT base_pair FROM native_requests WHERE request_id=?",(request,)).fetchone()
    if row is None:raise Conflict("Missing native request")
    expected=at(c,row["base_pair"])
    actual=candidate.get("packet",{}).get("preparation")
    if expected!=actual:raise Conflict("Candidate differs from reviewed private preparation")

def audit(c):
    if not _exists(c):return 0
    count=0
    for row in c.execute("SELECT base_pair FROM native_preparations"):
        ident=row["base_pair"];r=at(c,ident)
        base=c.execute("SELECT private_json,bundle_digest,revision FROM native_publications WHERE pair_digest=?",(ident,)).fetchone()
        if base is None:raise ValueError("Preparation base absent")
        pair=unpack(c,base["private_json"],base["bundle_digest"])["pair"]
        validate(pair,r)
        later=c.execute("SELECT request_id,private_json,bundle_digest FROM native_publications WHERE revision=?",(base["revision"]+1,)).fetchone()
        if later:
            b=unpack(c,later["private_json"],later["bundle_digest"])
            require_candidate(c,later["request_id"],b["candidate"])
        count+=1
    return count
