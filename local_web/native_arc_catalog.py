"""Private append-only native Talemate Plan/Beat ledger.

Reviewed opportunities are not future facts. The original source history
is authoritative; every change cites the immediate next approved episode.
No publication, inference, or forced world event occurs here.
"""
import json
from core.turns import digest
from local_web.store import Conflict
from local_web.archive_storage import unpack
from local_web.jobs import sealed
from integrations.adventure_talemate_checkpoint import validate_session

DDL="""CREATE TABLE IF NOT EXISTS native_arc_reviews(
    revision INTEGER PRIMARY KEY REFERENCES native_publications(revision),
    pair_digest TEXT NOT NULL, previous_hash TEXT, review_json TEXT NOT NULL,
    receipt_json TEXT NOT NULL, record_hash TEXT NOT NULL UNIQUE);"""

def _seal(p):
    return {"packet":p,"hash":digest(p)}

def _checked(value):
    if not isinstance(value,dict) or set(value)!={"packet","hash"} or digest(value["packet"])!=value["hash"]:
        raise ValueError("Changed arc review packet")
    return value["packet"]

def _head(c,*,stopped=True):
    if stopped and c.execute("SELECT 1 FROM turns WHERE channel='chronicles' AND status IN ('queued','running')").fetchone():
        raise Conflict("Resolve pending turn before reviewing arcs")
    row=c.execute("SELECT revision,pair_digest,private_json,bundle_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
    if row is None:raise Conflict("Approved native history required")
    pair=unpack(c,row["private_json"],row["bundle_digest"])["pair"]
    data=validate_session(pair)
    if pair["sha256"]!=row["pair_digest"] or len(data["turns"])!=row["revision"]:
        raise ValueError("Invalid arc source head")
    return row["revision"],pair["sha256"],data["turns"]

def _context(turns,revision):
    if not 1<=revision<=len(turns):raise ValueError("Unknown approved arc revision")
    return _seal({"scope":"synthetic","turn":turns[revision-1],"prior":turns[:revision-1]})

def records(c):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='native_arc_reviews'").fetchone():return []
    result=[];previous=None;last=None
    for row in c.execute("SELECT * FROM native_arc_reviews ORDER BY revision"):
        r={"revision":row["revision"],"pair":row["pair_digest"],"previous":row["previous_hash"],
            "review":json.loads(row["review_json"]),"receipt":json.loads(row["receipt_json"])}
        if digest(r)!=row["record_hash"] or r["previous"]!=previous or (last is not None and r["revision"]!=last+1):
            raise ValueError("Discontinuous private arc ledger")
        _checked(r["receipt"]);_checked(r["review"])
        result.append(r|{"hash":row["record_hash"]});previous=row["record_hash"];last=r["revision"]
    return result

def _package(c):
    head,pair,turns=_head(c)
    chain=records(c)
    prior=chain[-1] if chain else None
    # A new plan may start at the current approved boundary. Subsequent
    # revisions must catch up in order: never jump across consequences.
    revision=prior["revision"]+1 if prior else head
    if revision>head:raise Conflict("Arc plan already reviewed at current head")
    target=c.execute("SELECT pair_digest FROM native_publications WHERE revision=?",(revision,)).fetchone()
    if not target:raise ValueError("Missing arc source publication")
    ctx=_context(turns,revision)
    p={"head":pair,"head_revision":head,"revision":revision,"pair":target["pair_digest"],
       "previous":prior["hash"] if prior else None,"context":ctx,
       "previous_receipt":prior["receipt"] if prior else None,
       "status":"needs_semantic_review","canonical":False}
    return _seal(p),turns,prior

def export(store):
    with store.db() as c:
        c.execute("BEGIN")
        return _package(c)[0]

def accept(store,package,*,specs,outcomes,reviewer,attest,scene):
    """Reuse native Plan and its detached storage, then atomic head CAS."""
    if attest is not True:raise ValueError("Explicit trusted arc review required")
    p=_checked(package)
    from integrations.adventure_talemate_arcs import prepare,revise,store_private
    with store.db() as c:
        c.execute("BEGIN")
        exact,turns,prior=_package(c)
        if exact!=package:raise Conflict("Stale arc review package")
    if prior is None:
        if outcomes!=[]:raise ValueError("First arc has no previous outcomes")
        receipt=prepare(p["context"],specs=specs,reviewer=reviewer,scope="synthetic")
    else:
        receipt=revise(_context(turns,p["revision"]-1),p["context"],prior["receipt"],
            outcomes=outcomes,new_specs=specs,reviewer=reviewer,scope="synthetic")
    store_private(scene,receipt,scope="synthetic")
    # Do not duplicate the cumulative source history in every row.
    # Reconstruct the exact exported package from immutable source hashes.
    header={k:v for k,v in p.items() if k not in ("context","previous_receipt")}
    review=_seal({"header":header,"package_hash":package["hash"],"context_hash":p["context"]["hash"],
        "previous_receipt_hash":p["previous_receipt"]["hash"] if prior else None,
        "specs":specs,"outcomes":outcomes,"reviewer":reviewer})
    # Persist exact semantic inputs, not merely a hash of a model claim.
    record={"revision":p["revision"],"pair":p["pair"],"previous":p["previous"],
            "review":review,"receipt":receipt}
    h=digest(record)
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        if _package(c)[0]!=package:raise Conflict("Arc source or review changed before save")
        c.execute("INSERT INTO native_arc_reviews VALUES(?,?,?,?,?,?)",
            (record["revision"],record["pair"],record["previous"],sealed(review),sealed(receipt),h))
    return record|{"hash":h}

def audit(c,turns):
    """Structural check usable without importing the Talemate runtime.

    Semantic decisions remain trusted. Native Plan replay is separate.
    """
    chain=records(c)
    previous=None
    for r in chain:
        row=c.execute("SELECT pair_digest FROM native_publications WHERE revision=?",(r["revision"],)).fetchone()
        if row is None or row["pair_digest"]!=r["pair"]:raise ValueError("Arc source publication differs")
        review=_checked(r["review"]);p=review["header"];receipt=_checked(r["receipt"])
        ctx=_context(turns,r["revision"])
        prev=previous["receipt"] if previous else None
        original=_seal(p|{"context":ctx,"previous_receipt":prev})
        if (review["package_hash"]!=original["hash"] or review["context_hash"]!=ctx["hash"]
            or review["previous_receipt_hash"]!=(prev["hash"] if prev else None) or p["revision"]!=r["revision"]
            or p["pair"]!=r["pair"] or p["previous"]!=r["previous"]
            or receipt["context"]!=ctx["hash"] or receipt["scope"]!="synthetic"
            or receipt["reviewer"]!=review["reviewer"] or receipt["publication_allowed"] is not False
            or receipt["world_changed"] is not False or p["canonical"] is not False):
            raise ValueError("Arc receipt differs from original approved source")
        head=c.execute("SELECT pair_digest FROM native_publications WHERE revision=?",(p["head_revision"],)).fetchone()
        if head is None or head["pair_digest"]!=p["head"] or p["head_revision"]<r["revision"]:
            raise ValueError("Arc review head differs")
        previous=r
    return len(chain)

def replay(store,*,scene_factory):
    """Reconstruct every original native Plan decision in a private runtime."""
    from integrations.adventure_talemate_arcs import prepare,revise,store_private
    with store.db() as c:
        c.execute("BEGIN")
        _,_,turns=_head(c,stopped=False)
        audit(c,turns);chain=records(c)
    for i,r in enumerate(chain):
        q=r["review"]["packet"];ctx=_context(turns,r["revision"])
        if i==0:
            expected=prepare(ctx,specs=q["specs"],reviewer=q["reviewer"],scope="synthetic")
        else:
            expected=revise(_context(turns,r["revision"]-1),ctx,chain[i-1]["receipt"],
                outcomes=q["outcomes"],new_specs=q["specs"],reviewer=q["reviewer"],scope="synthetic")
        if expected!=r["receipt"]:raise ValueError("Native Plan replay differs from saved review")
        store_private(scene_factory(),expected,scope="synthetic")
    return len(chain)


def guidance(store,context,*,expected_head):
    """Bounded private conditional guidance; never supplied to Astra.

    A lagging plan is not silently treated as up-to-date. It must first
    be reconciled in revision order; retain it privately without forcing
    its outcomes into a newly approved scene.
    """
    from integrations.adventure_narrative_context import checked_context
    p=checked_context(context)
    with store.db() as c:
        c.execute("BEGIN")
        chain=records(c)
        if not chain:return None
        row=c.execute("SELECT revision,pair_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
        if row is None or row["pair_digest"]!=expected_head or row["revision"]!=len(p["prior"]):
            raise Conflict("Arc guidance belongs to another published head")
        audit(c,p["prior"])
        r=chain[-1]
    if r["revision"]!=len(p["prior"]):
        return {"record_hash":r["hash"],"status":"reconciliation_due",
                "reviewed_revision":r["revision"],"pending":[]}
    plan=r["receipt"]["packet"]["plan"];conditions=plan["meta"]["conditions"]
    pending=[t for t in plan["tasks"] if t["status"]=="pending"]
    selected=[]
    for t in pending[:8]:
        candidate={"id":t["id"],"description":t["description"],"type":t["type"],
                   "tension":t["tension"],"pacing":t["pacing"],**conditions[t["id"]]}
        if len(sealed([*selected,candidate]))>24000:break
        selected.append(candidate)
    return {"record_hash":r["hash"],"status":"conditional_only","reviewed_revision":r["revision"],
            "pending":selected,"total_pending":len(pending),"omitted":len(pending)-len(selected)}


def historical_anchor_refs(c):
    """Project only historical source references from the last reviewed plan.

    The conditional plan, task descriptions, conditions, alternatives and
    resolution judgments NEVER cross into shared Astra. A lagging plan may
    still point to a real past event but does not establish an unresolved
    obligation. The receiving history selector matches exact ID/hash
    against approved viewer-visible sources and current participants.
    No plan replay, model call, or world change.
    """
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='native_arc_reviews'").fetchone():
        return []
    row=c.execute("SELECT receipt_json FROM native_arc_reviews ORDER BY revision DESC LIMIT 1").fetchone()
    if row is None:return []
    receipt=_checked(json.loads(row["receipt_json"]))
    if (receipt["scope"]!="synthetic" or receipt["world_changed"] is not False
        or receipt["publication_allowed"] is not False):
        raise ValueError("Invalid private arc source")
    plan=receipt["plan"]
    return select_pending_anchor_refs(plan)


def select_pending_anchor_refs(plan):
    """Round-robin pending beats: old unresolved arcs get a recall slot.

    Keep oldest pending beat order and the latest anchor within each beat.
    Only exact historical references leave this function, never the plans.
    """
    groups=[sorted(plan["meta"]["conditions"][t["id"]]["anchors"],
                   key=lambda a:a["id"],reverse=True)
            for t in plan["tasks"] if t["status"]=="pending"]
    refs=[];seen=set()
    for depth in range(max(map(len,groups),default=0)):
        for group in groups:
            if depth>=len(group):continue
            anchor=group[depth]
            if anchor["id"] in seen:continue
            refs.append({"id":anchor["id"],"hash":anchor["hash"]})
            seen.add(anchor["id"])
            if len(refs)==12:return refs
    return refs
