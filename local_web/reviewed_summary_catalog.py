"""Private reviewed summary catalog on a stopped synthetic web timeline.

The original published pair is the source. Never infer a new turn, edit
a publication, or accept a proposed text from a model automatically.
"""
import json
from core.turns import digest
from local_web.store import Conflict
from local_web.archive_storage import unpack
from local_web.jobs import sealed
from integrations.adventure_talemate_checkpoint import validate_session
from integrations.adventure_reviewed_summaries import evidence,reviewed,validate

KEY="native_reviewed_summaries"

def records(c):
    row=c.execute("SELECT value FROM settings WHERE key=?",(KEY,)).fetchone()
    return json.loads(row["value"]) if row else []

def _head(c):
    from local_web.source_direction import _history_config
    config=_history_config(c)
    if not config or config.get("layered") is not True:
        raise Conflict("Reviewed layered history is not enabled")
    if c.execute("SELECT 1 FROM turns WHERE channel='chronicles' AND status IN ('queued','running')").fetchone():
        raise Conflict("Resolve pending turn before changing the summary catalog")
    row=c.execute("SELECT * FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
    if row is None:raise Conflict("Approved published history required")
    pair=unpack(c,row["private_json"],row["bundle_digest"])["pair"]
    p=validate_session(pair)
    if pair["sha256"]!=row["pair_digest"] or len(p["turns"])!=row["revision"]:
        raise ValueError("Publication head differs")
    # Leave the latest published turn raw. It is not a fabricated next turn.
    ctx={"scope":"synthetic","turn":p["turns"][-1],"prior":p["turns"][:-1]}
    return pair["sha256"],{"packet":ctx,"hash":digest(ctx)}

def _package(c,first,last,children):
    head,ctx=_head(c);catalog=records(c)
    known=validate(ctx,catalog);e=evidence(ctx,first,last)
    if not isinstance(children,list) or len(set(children))!=len(children):
        raise ValueError("Invalid reviewed dependency list")
    if any(h not in known for h in children):raise ValueError("Unknown reviewed child summary")
    p={"head":head,"catalog_hash":digest(catalog),"evidence":e,
       "children":[{"hash":h,"packet":known[h]} for h in children],
       "status":"needs_semantic_review","canonical":False}
    return {"packet":p,"hash":digest(p)},ctx,catalog

def export(store,first,last,*,children=None):
    with store.db() as c:
        c.execute("BEGIN")
        return _package(c,first,last,children or [])[0]

def accept(store,package,*,text,reviewer,reason,attest):
    if attest is not True:raise ValueError("Explicit semantic review required")
    if not isinstance(package,dict) or set(package)!={"packet","hash"} or digest(package["packet"])!=package["hash"]:
        raise ValueError("Changed summary review package")
    p=package["packet"];e=p["evidence"]
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        expected,ctx,catalog=_package(c,e["first"],e["last"],[x["hash"] for x in p["children"]])
        if package!=expected:raise Conflict("Summary review belongs to an older head or catalog")
        result=reviewed(ctx,e["first"],e["last"],text=text,reviewer=reviewer,reason=reason,
            attest=True,children=[x["hash"] for x in p["children"]])
        updated=[*catalog,result]
        validate(ctx,updated)
        c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (KEY,sealed(updated)))
        return result

def for_context(store,context):
    with store.db() as c:
        c.execute("BEGIN")
        catalog=records(c)
    validate(context,catalog)
    return catalog
