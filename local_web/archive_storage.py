"""Lossless normalized SQLite storage for reviewed native publications.

This changes only the database representation, not pair/bundle identities.
Original validators receive exactly the same reconstructed JSON. Global
reviewed turns are stored once; repeated native message objects and the
candidate/pair world share content-addressed objects. No canonical scope.
"""
import json
from hashlib import sha256

FORMAT="edward-native-storage-v1"
LIMIT=64*1024*1024

DDL="""
CREATE TABLE IF NOT EXISTS native_archive_objects(
    hash TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS native_archive_turns(
    revision INTEGER PRIMARY KEY, object_hash TEXT NOT NULL REFERENCES native_archive_objects(hash));
CREATE TABLE IF NOT EXISTS native_archive_events(
    entry_id INTEGER PRIMARY KEY, revision INTEGER NOT NULL REFERENCES native_archive_turns(revision),
    entry_hash TEXT NOT NULL, kind TEXT NOT NULL, actor TEXT NOT NULL, body TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS native_archive_events_revision ON native_archive_events(revision,entry_id);
CREATE TABLE IF NOT EXISTS native_archive_quality(
    revision INTEGER PRIMARY KEY REFERENCES native_publications(revision),
    pair_digest TEXT NOT NULL, bundle_digest TEXT NOT NULL, turn_hash TEXT NOT NULL,
    quality_json TEXT NOT NULL, proof_hash TEXT NOT NULL);

"""


def hash_text(raw):
    return sha256(raw.encode("utf-8")).hexdigest()


def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)


def put(c,value):
    raw=encode(value);h=hash_text(raw)
    if len(raw.encode("utf-8"))>LIMIT:raise ValueError("Archive object exceeds supported size")
    c.execute("INSERT OR IGNORE INTO native_archive_objects VALUES(?,?)",(h,raw))
    row=c.execute("SELECT body FROM native_archive_objects WHERE hash=?",(h,)).fetchone()
    if row is None or row["body"]!=raw:raise ValueError("Archive object identity collision or corruption")
    return h


def get(c,h):
    if not isinstance(h,str) or len(h)!=64:raise ValueError("Invalid archive object reference")
    row=c.execute("SELECT body FROM native_archive_objects WHERE hash=?",(h,)).fetchone()
    if row is None:raise ValueError("Missing archive object")
    raw=row["body"]
    if len(raw.encode("utf-8"))>LIMIT or hash_text(raw)!=h:raise ValueError("Archive object integrity mismatch")
    value=json.loads(raw)
    if encode(value)!=raw:raise ValueError("Noncanonical archive object")
    return value


def index_turn(c,turn):
    from integrations.adventure_talemate_scene import checked_turn,source_entries
    p=checked_turn(turn);revision=p["revision"]
    h=put(c,turn)
    c.execute("INSERT OR IGNORE INTO native_archive_turns VALUES(?,?)",(revision,h))
    row=c.execute("SELECT object_hash FROM native_archive_turns WHERE revision=?",(revision,)).fetchone()
    if row is None or row["object_hash"]!=h:raise ValueError("Archived source revision changed")
    for e in source_entries(p):
        raw=encode(e);values=(e["id"],revision,hash_text(raw),e["kind"],e["actor"],raw)
        c.execute("INSERT OR IGNORE INTO native_archive_events VALUES(?,?,?,?,?,?)",values)
        row=c.execute("SELECT * FROM native_archive_events WHERE entry_id=?",(e["id"],)).fetchone()
        if row is None or tuple(row)!=values:raise ValueError("Archived visible event changed")
    return h


def load_turns(c,count):
    from integrations.adventure_talemate_scene import checked_turn,source_entries
    if type(count) is not int or count<1 or count>LIMIT//64:raise ValueError("Invalid archived turn count")
    result=[];size=0
    for row in c.execute("SELECT revision,object_hash FROM native_archive_turns WHERE revision<=? ORDER BY revision",(count,)):
        t=get(c,row["object_hash"]);p=checked_turn(t)
        if p["revision"]!=len(result)+1 or row["revision"]!=p["revision"]:
            raise ValueError("Gap in archived source revisions")
        size+=len(encode(t).encode("utf-8"))
        if size>LIMIT:raise ValueError("Reconstructed source history exceeds supported size")
        result.append(t)
    if len(result)!=count:raise ValueError("Incomplete archived source history")
    return result


def pack(c,raw,bundle_digest):
    """Call only inside the same transaction as the validated publication."""
    if hash_text(raw)!=bundle_digest:raise ValueError("Publication digest mismatch")
    original=json.loads(raw)
    # Legacy diagnostic mocks and unknown old payload shapes are never
    # interpreted as native data. Real publications pass native validation.
    if not {"candidate","pair"}<=set(original):return raw
    p=original["pair"]["packet"];candidate=original["candidate"]["packet"]
    if p["world"]!=candidate["world"]:raise ValueError("Candidate and pair world differ")
    world=put(c,p["world"])
    turns=p.pop("turns")
    indexed=c.execute("SELECT COALESCE(MAX(revision),0) FROM native_archive_turns").fetchone()[0]
    for t in turns[min(indexed,len(turns)):]:index_turn(c,t)
    history=p["native_scene"].pop("history")
    messages=[put(c,m) for m in history]
    del p["world"];del candidate["world"]
    manifest={"format":FORMAT,"bundle":original,"world":world,
              "turn_count":len(turns),"messages":messages}
    packed=encode(manifest)
    if encode(unpack(c,packed,bundle_digest))!=raw:
        raise ValueError("Archive normalization did not round-trip exact publication")
    return packed


def unpack(c,stored,bundle_digest):
    """Support mixed legacy and normalized publications, fail on any corruption."""
    if not isinstance(stored,str) or len(stored.encode("utf-8"))>LIMIT:
        raise ValueError("Stored archive manifest exceeds supported size")
    value=json.loads(stored)
    if isinstance(value,dict) and value.get("format")==FORMAT:
        if set(value)!={"format","bundle","world","turn_count","messages"} or not isinstance(value["messages"],list):
            raise ValueError("Invalid archive storage manifest")
        if len(value["messages"])>256*34:raise ValueError("Too many native messages in segment")
        bundle=value["bundle"];p=bundle["pair"]["packet"];candidate=bundle["candidate"]["packet"]
        if "world" in p or "world" in candidate or "turns" in p or "history" in p["native_scene"]:
            raise ValueError("Conflicting embedded archive data")
        p["world"]=get(c,value["world"]);candidate["world"]=p["world"]
        p["turns"]=load_turns(c,value["turn_count"])
        history=[];size=0
        for h in value["messages"]:
            m=get(c,h);size+=len(encode(m).encode("utf-8"))
            if size>LIMIT:raise ValueError("Reconstructed native history exceeds supported size")
            history.append(m)
        p["native_scene"]["history"]=history
        raw=encode(bundle)
    else:
        bundle=value;raw=stored
    if len(raw.encode("utf-8"))>LIMIT or hash_text(raw)!=bundle_digest:
        raise ValueError("Reconstructed publication digest mismatch")
    return bundle


def source(c,entry_id):
    """Exact indexed visible source; never a grant of NPC knowledge."""
    if type(entry_id) is not int or entry_id<1:raise ValueError("Invalid event identity")
    row=c.execute("SELECT * FROM native_archive_events WHERE entry_id=?",(entry_id,)).fetchone()
    if row is None:return None
    t=c.execute("SELECT object_hash FROM native_archive_turns WHERE revision=?",(row["revision"],)).fetchone()
    if t is None:raise ValueError("Missing source turn")
    from integrations.adventure_talemate_scene import checked_turn,source_entries
    p=checked_turn(get(c,t["object_hash"]))
    e=next((x for x in source_entries(p) if x["id"]==entry_id),None)
    if (e is None or p["revision"]!=row["revision"] or encode(e)!=row["body"]
        or hash_text(row["body"])!=row["entry_hash"] or e["kind"]!=row["kind"] or e["actor"]!=row["actor"]):
        raise ValueError("Indexed source differs from reviewed turn")
    return {"revision":row["revision"],"entry":e,"entry_hash":row["entry_hash"]}


def audit_index(c):
    """Check all normalized source rows against their immutable turn objects."""
    from integrations.adventure_talemate_scene import source_entries
    count=c.execute("SELECT COUNT(*) FROM native_archive_turns").fetchone()[0]
    turns=load_turns(c,count) if count else []
    expected=0
    for t in turns:
        p=t["packet"]
        for e in source_entries(p):
            expected+=1
            r=source(c,e["id"])
            if r is None or r["revision"]!=p["revision"] or r["entry"]!=e:
                raise ValueError("Incomplete archived source index")
    if c.execute("SELECT COUNT(*) FROM native_archive_events").fetchone()[0]!=expected:
        raise ValueError("Unexpected archived event index row")
    for row in c.execute("SELECT hash,body FROM native_archive_objects"):
        if hash_text(row["body"])!=row["hash"]:raise ValueError("Archived object integrity mismatch")
    stats=c.execute("SELECT COUNT(*) n,COALESCE(SUM(length(CAST(body AS BLOB))),0) bytes FROM native_archive_objects").fetchone()
    return {"indexed_turns":count,"indexed_events":expected,"objects":stats["n"],"object_bytes":stats["bytes"]}


def quality_proof(bundle,revision,pair_digest,bundle_digest):
    """Derived from a fully validated publication, never from a model proposal."""
    if "quality" not in bundle:return None
    t=bundle["pair"]["packet"]["turns"][-1]
    q=bundle["quality"]
    if (t["packet"]["revision"]!=revision or bundle["pair"]["sha256"]!=pair_digest
        or q["brief"]["packet"]["turn_hash"]!=t["hash"]):
        raise ValueError("Quality archive identity differs from publication")
    p={"revision":revision,"pair_digest":pair_digest,"bundle_digest":bundle_digest,
       "turn_hash":t["hash"],"quality_json":encode(q)}
    return tuple(p.values())+(hash_text(encode(p)),)


def index_quality(c,bundle,revision,pair_digest,bundle_digest):
    values=quality_proof(bundle,revision,pair_digest,bundle_digest)
    if values is None:return
    c.execute("INSERT OR IGNORE INTO native_archive_quality VALUES(?,?,?,?,?,?)",values)
    row=c.execute("SELECT * FROM native_archive_quality WHERE revision=?",(revision,)).fetchone()
    if row is None or tuple(row)!=values:raise ValueError("Archived quality proof changed")


def read_quality(row,*,revision,pair_digest,bundle_digest,turn_hash):
    """Verify local derived receipt index. Full audit cross-checks original bundle."""
    if (row["revision"]!=revision or row["pair_digest"]!=pair_digest
        or row["bundle_digest"]!=bundle_digest or row["turn_hash"]!=turn_hash):
        raise ValueError("Quality proof belongs to another published turn")
    p={k:row[k] for k in ("revision","pair_digest","bundle_digest","turn_hash","quality_json")}
    if len(p["quality_json"].encode("utf-8"))>LIMIT or hash_text(encode(p))!=row["proof_hash"]:
        raise ValueError("Archived quality proof checksum differs")
    q=json.loads(p["quality_json"])
    if (not isinstance(q,dict) or set(q)!={"brief","receipt"}
        or encode(q)!=p["quality_json"]):
        raise ValueError("Invalid archived quality proof")
    b=q["brief"];r=q["receipt"]
    if (hash_text(encode(b["packet"]))!=b["hash"] or hash_text(encode(r["packet"]))!=r["hash"]
        or b["packet"]["turn_hash"]!=turn_hash or r["packet"]["brief_hash"]!=b["hash"]
        or r["packet"]["status"]!="quality_approved"):
        raise ValueError("Invalid archived quality receipt")
    return q


def iter_quality(c,prior,*,expected_head):
    """Read only previous receipts from a consistent publication snapshot.

    Index rows are derived local data; not a cryptographic signature.
    Missing legacy rows fall back to full reconstruction and validation.
    Corrupt existing index rows never silently fall back.
    """
    from integrations.adventure_talemate_checkpoint import validate_session
    head=c.execute("SELECT pair_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
    if (head["pair_digest"] if head else None)!=expected_head:
        raise ValueError("Archive head changed before quality retrieval")
    count=0
    for pub in c.execute("""SELECT revision,pair_digest,bundle_digest FROM native_publications ORDER BY revision"""):
        count+=1
        if count>len(prior) or pub["revision"]!=count:
            raise ValueError("Unexpected archived quality revision")
        t=prior[count-1]
        row=c.execute("SELECT * FROM native_archive_quality WHERE revision=?",(count,)).fetchone()
        if row is None:
            raw=c.execute("SELECT private_json FROM native_publications WHERE revision=?",(count,)).fetchone()
            bundle=unpack(c,raw["private_json"],pub["bundle_digest"])
            if validate_session(bundle["pair"])["turns"]!=prior[:count] or "quality" not in bundle:
                raise ValueError("Legacy quality history differs")
            q=bundle["quality"]
        else:
            q=read_quality(row,revision=count,pair_digest=pub["pair_digest"],
                bundle_digest=pub["bundle_digest"],turn_hash=t["hash"])
        yield {"turn_hash":t["hash"],"quality":q}
    if count!=len(prior):raise ValueError("Missing prior quality revision")
