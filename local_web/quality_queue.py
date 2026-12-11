"""Durable semantic critic and bounded narrative repair for strict rehearsal.

No automatic world approval or trusted semantic receipt. Review attempts are
private SQLite records. The only repair permitted is an alternate draft for
the SAME approved sources, never a new simulation.
"""
import json
from core.turns import digest
from local_web.store import Conflict,now
from local_web.jobs import Jobs,sealed

MAX_ATTEMPTS=3

def latest(c,request):
    return c.execute("SELECT * FROM native_quality_attempts WHERE request_id=? ORDER BY attempt DESC LIMIT 1",(request,)).fetchone()

def public_quality(c):
    row=c.execute("""SELECT q.stage,q.attempt FROM native_quality_attempts q
        JOIN turns t ON t.request_id=q.request_id
        WHERE t.channel='chronicles' AND t.status='queued'
        ORDER BY q.attempt DESC LIMIT 1""").fetchone()
    return dict(row) if row else None

def require_publishable(c,request,bundle):
    row=latest(c,request)
    if row is None:return
    if row["stage"]!="passed":
        raise Conflict("Queued semantic review has not passed")
    quality=bundle.get("quality",{})
    draft=bundle.get("narrative",{}).get("packet",{}).get("draft")
    plan=json.loads(row["plan"])
    receipt=quality.get("receipt",{}).get("packet",{})
    if (draft!=json.loads(row["original_draft"])
        or quality.get("brief",{}).get("hash")!=row["brief_hash"]
        or receipt.get("direction")!=plan["direction"]
        or receipt.get("continuity")!=plan["continuity"]):
        raise Conflict("Publication differs from queued critic review")

def active(c,request):
    row=c.execute("""SELECT j.* FROM native_jobs j JOIN turns t
        ON t.request_id=j.request_id WHERE j.request_id=? AND
        j.stage='narrative_review' AND t.status='queued'""",(request,)).fetchone()
    if row is None:raise Conflict("Exact pending narrative required")
    return row

def matches(c,request,attempt,stage):
    job=active(c,request);row=latest(c,request)
    if (row is None or row["attempt"]!=attempt or row["stage"]!=stage
        or job["draft"]!=row["original_draft"]):
        raise Conflict("Review attempt no longer matches pending draft")
    return job,row

class QualityQueue:
    def __init__(self,store):self.store=store

    def current(self):
        job=Jobs(self.store).current()
        if job is None:return None
        with self.store.db() as c:
            row=latest(c,job["request_id"])
            if row is None:return None
            result=dict(row)
        for key in ("original_draft","inputs","plan","profile","report","repaired_draft"):
            if result[key] is not None:result[key]=json.loads(result[key])
        return result

    def enqueue(self,request,inputs,plan,profile,*,expected_draft=None,expected_brief=None):
        from local_web.native_quality import pending_context
        from core.direction import validate_direction
        from core.continuity import validate_continuity
        if not self.store.quality_required():raise Conflict("Strict quality rehearsal required")
        row,context,brief=pending_context(self.store,request,inputs)
        if ((expected_draft is not None and digest(row["draft"])!=expected_draft)
            or (expected_brief is not None and brief["hash"]!=expected_brief)):
            raise Conflict("Reviewed planning packet no longer matches the pending draft")
        if not isinstance(plan,dict) or set(plan)!={"direction","continuity"}:
            raise ValueError("Exact direction and continuity plan required")
        validate_direction(plan["direction"],brief["packet"]["direction"])
        validate_continuity(plan["continuity"],brief["packet"]["continuity"],
            "\n".join(b["text"] for b in row["draft"]["blocks"]))
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            job=active(c,request)
            if job["draft"]!=sealed(row["draft"]):raise Conflict("Draft changed before enqueue")
            old=latest(c,request)
            if old and old["stage"]=="queued" and (
                old["inputs"],old["plan"],old["profile"],old["brief_hash"],old["original_draft"]
                )==(sealed(inputs),sealed(plan),sealed(profile),brief["hash"],job["draft"]):
                return old["attempt"]
            if old and (old["stage"] not in ("repaired","failed")
                or (old["stage"]=="failed" and old["report"] is not None)):
                raise Conflict("Finish existing critic attempt before enqueue; failed repair cannot recycle rejected prose")
            attempt=old["attempt"]+1 if old else 1
            if attempt>MAX_ATTEMPTS:raise Conflict("Semantic attempt limit reached; retain pending turn")
            c.execute("""INSERT INTO native_quality_attempts
                (request_id,attempt,stage,original_draft,brief_hash,inputs,plan,profile,updated_at)
                VALUES(?,?,'queued',?,?,?,?,?,?)""",
                (request,attempt,job["draft"],brief["hash"],sealed(inputs),sealed(plan),sealed(profile),now()))
        return attempt

    def transition(self,request,attempt,expected,new,*,report=None):
        allowed={"queued":{"assessing"},"assessing":{"passed","rejected","failed"},
                 "rejected":{"repair_pending"},"repair_pending":{"failed"}}
        if new not in allowed.get(expected,set()):raise ValueError("Invalid quality transition")
        if (new in ("passed","rejected"))!=(report is not None):raise ValueError("Exact critic report required")
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            matches(c,request,attempt,expected)
            if report is None:
                c.execute("UPDATE native_quality_attempts SET stage=?,updated_at=? WHERE request_id=? AND attempt=?",
                    (new,now(),request,attempt))
            else:
                c.execute("UPDATE native_quality_attempts SET stage=?,report=?,updated_at=? WHERE request_id=? AND attempt=?",
                    (new,sealed(report),now(),request,attempt))

    def request_repair(self,request):
        row=self.current()
        if not row or row["request_id"]!=request or row["stage"]!="rejected":
            raise Conflict("Only rejected draft may be repaired")
        if row["attempt"]>=MAX_ATTEMPTS:raise Conflict("Semantic attempt limit reached")
        job=Jobs(self.store).current()
        if not job or job["request_id"]!=request:raise Conflict("Pending request changed")
        policy=job["policy"]
        if policy["narrator"]!="astra" or not policy["bridge"]:
            raise Conflict("Repair requires explicitly configured Astra bridge")
        self.transition(request,row["attempt"],"rejected","repair_pending")

    def complete_repair(self,request,attempt,draft):
        from integrations.adventure_narrative_context import export_context
        from integrations.adventure_talemate_scene import review_draft
        row=Jobs(self.store).current()
        if not row or row["request_id"]!=request:raise Conflict("Pending request changed")
        ctx=export_context(row["candidate"],row["approval"],base=self.store.native_base())
        p=ctx["packet"]
        if draft.get("history_hash")!=digest(p["prior"]):
            raise ValueError("Repair changed prior history")
        review_draft(p["turn"],draft,reviewed_hash=digest(draft),
            evidence="Repair input structure only; not semantic approval",scope="synthetic")
        if draft==row["draft"]:raise ValueError("Repair did not change rejected draft")
        raw=sealed(draft)
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            job,old=matches(c,request,attempt,"repair_pending")
            if job["draft"]!=sealed(row["draft"]):raise Conflict("Draft changed during repair")
            c.execute("UPDATE native_jobs SET draft=?,updated_at=? WHERE request_id=?",
                (raw,now(),request))
            c.execute("""UPDATE native_quality_attempts SET stage='repaired',repaired_draft=?,updated_at=?
                WHERE request_id=? AND attempt=?""",(raw,now(),request,attempt))

def step(store,profile,*,model_factory,repair=None):
    """Advance one stage; interrupted local inference is not silently repeated."""
    from local_web.native_quality import assess_pending
    from providers.astra.client import ProviderPending
    queue=QualityQueue(store);row=queue.current()
    if row is None:return "idle"
    req=row["request_id"];attempt=row["attempt"];stage=row["stage"]
    if row["profile"]!=profile:return "configuration_mismatch"
    try:
        if stage=="assessing":
            queue.transition(req,attempt,"assessing","failed")
            return "failed"
        if stage=="queued":
            queue.transition(req,attempt,"queued","assessing")
            try:
                report=assess_pending(store,req,row["inputs"],row["plan"],model=model_factory())
                p=report["proposal"]["packet"]
                if (report["brief"]["hash"]!=row["brief_hash"] or p["draft_hash"]!=digest(row["original_draft"])
                    or p["publication_allowed"] is not False or p["world_changed"] is not False
                    or p["status"] not in ("model_rejected","model_pass_proposal")):
                    raise ValueError("Unexpected critic proposal")
                target="rejected" if p["status"]=="model_rejected" else "passed"
            except Conflict:raise
            except Exception:
                queue.transition(req,attempt,"assessing","failed");return "failed"
            queue.transition(req,attempt,"assessing",target,report=report)
            return target
        if stage=="repair_pending":
            if repair is None:return stage
            try:
                draft=repair(store,row)
                queue.complete_repair(req,attempt,draft)
            except ProviderPending:return stage
            except Conflict:raise
            except Exception:
                queue.transition(req,attempt,stage,"failed");return "failed"
            return "repaired"
        return stage
    except Conflict:return "changed"
