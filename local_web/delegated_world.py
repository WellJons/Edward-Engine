"""Explicit synthetic delegation for bounded, fully enumerated world deltas.

The first baseline is manually reviewed. Every changed JSON value in the
subsequent native checkpoint is supplied to a second local reviewer, together
with the actual journal and full prior visible history. No silent truncation:
large or uncertain turns remain at the existing trusted review gate.
This is model-assisted synthetic rehearsal, not proof of semantic correctness.
"""
import json
from core.turns import digest,canonical_json
from local_web.jobs import Jobs,sealed
from local_web.store import Conflict,now
from local_web.world_review_queue import WorldQueue,pending
from local_web.world_review import RULES,evidence,validate_report
from integrations.adventure_talemate_checkpoint import validate_session,native_journal

PREFIX="Delegated synthetic world delta "
DDL="""CREATE TABLE IF NOT EXISTS native_world_delegations(
    request_id TEXT NOT NULL REFERENCES native_jobs(request_id),
    candidate_hash TEXT NOT NULL,primary_hash TEXT NOT NULL,material_hash TEXT NOT NULL,
    profile TEXT NOT NULL,stage TEXT NOT NULL,report TEXT,updated_at TEXT NOT NULL,
    PRIMARY KEY(request_id,candidate_hash)
);"""
MAX_CHARS=100000
MAX_CHANGES=600

class CoverageRequired(ValueError):pass

def changes(before,after):
    result=[]
    def walk(a,b,path):
        if type(a)==type(b) and canonical_json(a)==canonical_json(b):return
        if isinstance(a,dict) and isinstance(b,dict):
            for key in sorted(set(a)|set(b)):
                if key in a and key in b:walk(a[key],b[key],path+[key])
                else:add(path+[key],key in a,a.get(key),key in b,b.get(key))
        else:add(path,True,a,True,b)
    def add(path,has_before,before,has_after,after):
        result.append({"path":path,"before_present":has_before,"before":before,
            "after_present":has_after,"after":after})
        if len(result)>MAX_CHANGES:raise CoverageRequired("Too many native changes")
    walk(before,after,[])
    return result

def material(candidate,base):
    if base is None:raise CoverageRequired("Initial baseline requires trusted review")
    p=evidence(candidate,base)["packet"]
    saved=validate_session(base)
    before,_=native_journal(saved["world"]);after,_=native_journal(candidate["packet"]["world"])
    # Full changed JSON values, including private agent/GM components.
    # Arrays remain atomic so no deleted/rewritten elements are hidden.
    value={"scope":"synthetic","candidate":candidate["sha256"],"base":base["sha256"],
           "world":candidate["packet"]["world"]["sha256"],"action":p["action"],
           "viewer":p["viewer"],"minute_before":p["minute_before"],"minute_after":p["minute_after"],
           "journal":p["journal"],"selectable":p["selectable"],"prior":saved["turns"],
           "changes":changes(before,after),"rules":RULES}
    if len(canonical_json(value))>MAX_CHARS:raise CoverageRequired("Full delta/history exceeds review budget")
    return {"packet":value,"hash":digest(value)}

def profile(value):
    from local_web.delegated_review import _profile
    return _profile(value)

def validate_response(m,response):
    p=m["packet"]
    if digest(p)!=m["hash"] or not isinstance(response,dict) or set(response)!={"material_hash","criteria","changes","visibility","boundary"} or response["material_hash"]!=m["hash"]:
        raise ValueError("Changed or incomplete world delegation")
    def judgment(item):
        if (not isinstance(item,dict) or set(item)!={"verdict","reason"}
            or item["verdict"] not in ("pass","fail","uncertain")
            or not isinstance(item["reason"],str) or not 15<=len(item["reason"].strip())<=2000):
            raise ValueError("Explicit world judgment required")
        return item["verdict"]=="pass"
    criteria=response["criteria"]
    if not isinstance(criteria,dict) or set(criteria)!=set(RULES):raise ValueError("Missing world rules")
    passed=all([judgment(x) for x in criteria.values()])
    reviews=response["changes"]
    if not isinstance(reviews,list) or len(reviews)!=len(p["changes"]):raise ValueError("Missing exact delta judgments")
    seen=set()
    for item in reviews:
        if not isinstance(item,dict) or set(item)!={"index","verdict","reason"}:raise ValueError("Invalid change judgment")
        i=item["index"]
        if type(i) is not int or not 0<=i<len(reviews) or i in seen:raise ValueError("Unknown or duplicate delta index")
        seen.add(i);passed=judgment({k:item[k] for k in ("verdict","reason")}) and passed
    allowed={x["entry"]["id"]:x["hash"] for x in p["selectable"]}
    visible=[];seen=set()
    if not isinstance(response["visibility"],list):raise ValueError("Missing visibility")
    for item in response["visibility"]:
        if not isinstance(item,dict) or set(item)!={"id","hash","verdict","reason"}:raise ValueError("Invalid visibility judgment")
        i=item["id"]
        if type(i) is not int or i in seen or i not in allowed or item["hash"]!=allowed[i] or item["verdict"] not in ("visible","private","uncertain") or not isinstance(item["reason"],str) or not 15<=len(item["reason"].strip())<=2000:raise ValueError("Invalid visibility evidence")
        seen.add(i)
        if item["verdict"]=="visible":visible.append({"id":i,"hash":allowed[i]})
        if item["verdict"]=="uncertain":passed=False
    if seen!=set(allowed):raise ValueError("Incomplete visibility")
    boundary=response["boundary"]
    if p["action"] is not None:
        if boundary is not None:raise ValueError("Human turn cannot have autonomous boundary")
    elif boundary not in ("continue_world","player_decision"):raise ValueError("Unsupported autonomous control boundary")
    return {"passed":passed and bool(visible),"visible":sorted(visible,key=lambda x:x["id"]),"boundary":boundary}

def assess(m,model):
    from local_web.native_planner import model_json
    return model_json(model,"Independently review every actual changed native value, full prior visible history and journal. "
        "Return material_hash, criteria (each rule: {verdict:pass/fail/uncertain,reason:15+ characters}), "
        "changes (one {index,verdict,reason} per zero-based delta index), visibility (one {id,hash,verdict:visible/private/uncertain,reason} per selectable entry), "
        "boundary (null for human action, otherwise continue_world or player_decision). "
        "Never infer perception from proximity. Stop at real player choice. Reject or mark uncertain if any causal or private state change is unsupported. "
        "Unchanged state is not included; do not claim to know it beyond supplied evidence. No narration or tools.",
        {"material_hash":m["hash"],"evidence":m["packet"]})

def label(primary_hash,report_hash):
    return PREFIX+primary_hash+" / "+report_hash+"; explicit rehearsal opt-in, not human attestation."

def public_status(c):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='native_world_delegations'").fetchone():return None
    job=pending(c)
    if not job:return None
    candidate=json.loads(job["candidate"])
    if not isinstance(candidate,dict) or not isinstance(candidate.get("sha256"),str):return None
    row=c.execute("SELECT stage FROM native_world_delegations WHERE request_id=? AND candidate_hash=?",(job["request_id"],candidate["sha256"])).fetchone()
    return dict(row) if row else None

def require_approval(c,request,candidate,approval,primary):
    e=approval["packet"]["evidence"]
    if not e.startswith(PREFIX):return
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='native_world_delegations'").fetchone():raise Conflict("Missing delegated world proof")
    row=c.execute("SELECT * FROM native_world_delegations WHERE request_id=? AND candidate_hash=?",(request,candidate["sha256"])).fetchone()
    if row is None or row["stage"]!="passed":raise Conflict("Missing passed delegated world proof")
    first=c.execute("SELECT profile FROM native_world_reviews WHERE request_id=? AND candidate_hash=?",(request,candidate["sha256"])).fetchone()
    if first is None or profile(json.loads(first["profile"]))["model_digest"]==profile(json.loads(row["profile"]))["model_digest"]:raise Conflict("Independent world critic artifact required")
    report=json.loads(row["report"]);p=report["packet"]
    if (digest(p)!=report["hash"] or e!=label(primary["hash"],report["hash"])
        or row["primary_hash"]!=primary["hash"] or p["material_hash"]!=row["material_hash"]
        or p["candidate"]!=candidate["sha256"] or p["visible"]!=primary["packet"]["visible"]
        or p["boundary"]!=approval["packet"]["turn"]["packet"].get("boundary")
        or p["profile"]!=json.loads(row["profile"]) or p["response"]["material_hash"]!=row["material_hash"]):
        raise Conflict("Changed delegated world proof")
    # Reconstruct the exact pre-turn base during both approval and archive audit.
    from local_web.archive_storage import unpack
    reference=c.execute("SELECT base_pair FROM native_requests WHERE request_id=?",(request,)).fetchone()
    if reference is None:raise Conflict("Missing delegated request base")
    previous=c.execute("SELECT private_json,bundle_digest FROM native_publications WHERE pair_digest=?",(reference["base_pair"],)).fetchone() if reference["base_pair"] else None
    if reference["base_pair"] and previous is None:raise Conflict("Missing delegated base publication")
    base=unpack(c,previous["private_json"],previous["bundle_digest"])["pair"] if previous else None
    try:
        m=material(candidate,base);v=validate_response(m,p["response"])
    except (ValueError,TypeError,KeyError) as exc:raise Conflict("Delegated world proof no longer validates") from exc
    if m["hash"]!=p["material_hash"] or not v["passed"] or v["visible"]!=p["visible"] or v["boundary"]!=p["boundary"]:
        raise Conflict("Delegated world response differs from exact full delta")

def tick(store,second,*,model_factory):
    job=Jobs(store).current();q=WorldQueue(store);first=q.current()
    if not job or job["stage"]!="world_review" or not first or first["stage"]!="passed":return "idle"
    if not store.quality_required() or not store.world_review_required():return "manual_required"
    try:
        if profile(first["profile"])["model_digest"]==profile(second)["model_digest"]:return "distinct_model_required"
        candidate=job["candidate"];base=store.native_base();primary=first["report"];req=job["request_id"];h=candidate["sha256"]
        if validate_report(evidence(candidate,base),primary["packet"]["response"])!=primary:raise ValueError("Primary report changed")
        try:m=material(candidate,base)
        except CoverageRequired:return "coverage_review_required"
        def exact(c):
            active=pending(c)
            if not active or active["request_id"]!=req or json.loads(active["candidate"])!=candidate:raise Conflict("World changed")
            row=c.execute("SELECT stage,report FROM native_world_reviews WHERE request_id=? AND candidate_hash=?",(req,h)).fetchone()
            if not row or row["stage"]!="passed" or json.loads(row["report"])!=primary:raise Conflict("Primary world changed")
        with store.db() as c:
            c.execute("BEGIN IMMEDIATE");exact(c)
            old=c.execute("SELECT * FROM native_world_delegations WHERE request_id=? AND candidate_hash=?",(req,h)).fetchone()
            if not old:c.execute("INSERT INTO native_world_delegations VALUES(?,?,?,?,?,'assessing',NULL,?)",(req,h,primary["hash"],m["hash"],sealed(second),now()))
            else:old=dict(old)
        def finish(stage,report=None):
            with store.db() as c:
                c.execute("BEGIN IMMEDIATE");exact(c)
                cur=c.execute("UPDATE native_world_delegations SET stage=?,report=?,updated_at=? WHERE request_id=? AND candidate_hash=? AND stage='assessing'",(stage,sealed(report) if report else None,now(),req,h))
                if cur.rowcount!=1:raise Conflict("Delegation changed")
        if old is None:
            try:
                response=assess(m,model_factory());v=validate_response(m,response)
                ok=v["passed"] and v["visible"]==primary["packet"]["visible"]
                p={"candidate":h,"material_hash":m["hash"],"profile":second,"visible":v["visible"],"boundary":v["boundary"],"response":response}
                finish("passed" if ok else "rejected",{"packet":p,"hash":digest(p)})
                return "passed" if ok else "rejected"
            except Conflict:raise
            except Exception:finish("failed");return "failed"
        if old["profile"]!=sealed(second) or old["material_hash"]!=m["hash"] or old["primary_hash"]!=primary["hash"]:return "configuration_mismatch"
        if old["stage"]=="assessing":finish("failed");return "failed"
        if old["stage"]!="passed":return old["stage"]
        report=json.loads(old["report"]);p=report["packet"]
        v=validate_response(m,p["response"])
        if digest(p)!=report["hash"] or not v["passed"] or v["visible"]!=primary["packet"]["visible"] or p["visible"]!=v["visible"] or p["boundary"]!=v["boundary"] or p["profile"]!=second or p["candidate"]!=h or p["material_hash"]!=m["hash"]:raise ValueError("Stored world review changed")
        try:q.accept(req,evidence_text=label(primary["hash"],report["hash"]),expected_candidate=h,expected_report=primary["hash"],boundary=v["boundary"])
        except Conflict:raise
        except ValueError:return "manual_required"
        return "approved"
    except Conflict:return "changed"
