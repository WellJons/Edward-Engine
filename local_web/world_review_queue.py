"""Durable opt-in world critic. Only a trusted local acceptance can approve."""
import json
from core.turns import digest
from local_web.jobs import Jobs,sealed
from local_web.store import Conflict,now

MAX_WORLD_RETRIES=2


def pending(c):
    return c.execute("""SELECT j.request_id,j.candidate FROM native_jobs j JOIN turns t
        ON t.request_id=j.request_id WHERE j.stage='world_review'
        AND t.channel='chronicles' AND t.status='queued'""").fetchone()


def public_world_review(c):
    job=pending(c)
    if not job:return None
    # Public progress must remain readable for old diagnostic fixtures,
    # including malformed/unvalidated candidates. No approval is implied.
    try:
        candidate=json.loads(job["candidate"])
        h=candidate.get("sha256") if isinstance(candidate,dict) else None
    except (ValueError,TypeError):
        return None
    if not isinstance(h,str):return None
    r=c.execute("SELECT stage FROM native_world_reviews WHERE request_id=? AND candidate_hash=?",
        (job["request_id"],h)).fetchone()
    return dict(r) if r else None


def require_approval(c,request,candidate,approval):
    """Called under the same write transaction as the native stage change."""
    required=c.execute("SELECT 1 FROM settings WHERE key='world_review_required' AND value='1'").fetchone()
    r=c.execute("SELECT stage,report FROM native_world_reviews WHERE request_id=? AND candidate_hash=?",
        (request,candidate["sha256"])).fetchone()
    if not required and r is None:
        from local_web.delegated_world import PREFIX
        if approval.get("packet",{}).get("evidence","").startswith(PREFIX):raise Conflict("Missing primary world review")
        return
    if r is None or r["stage"]!="passed":raise Conflict("World critic has not passed this candidate")
    report=json.loads(r["report"]);p=report["packet"]
    selected=[{"id":e["id"],"hash":digest(e)} for e in approval["packet"]["turn"]["packet"]["consequences"]]
    if (digest(p)!=report["hash"] or p["status"]!="world_pass_proposal"
        or p["candidate_hash"]!=candidate["sha256"] or p["world_hash"]!=candidate["packet"]["world"]["sha256"]
        or p["base"]!=candidate["packet"]["base"] or p["visible"]!=selected
        or p["publication_allowed"] is not False):
        raise Conflict("Trusted approval differs from exact world critic proposal")
    from local_web.delegated_world import require_approval as require_delegated
    require_delegated(c,request,candidate,approval,report)


class WorldQueue:
    def __init__(self,store):self.store=store
    def current(self):
        with self.store.db() as c:
            job=pending(c)
            if not job:return None
            row=c.execute("SELECT * FROM native_world_reviews WHERE request_id=? AND candidate_hash=?",
                (job["request_id"],json.loads(job["candidate"])["sha256"])).fetchone()
        if not row:return None
        result=dict(row)
        for k in ("profile","report"):
            if result[k] is not None:result[k]=json.loads(result[k])
        return result

    def begin(self,request,h,profile):
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            job=pending(c)
            if not job or job["request_id"]!=request or json.loads(job["candidate"])["sha256"]!=h:
                raise Conflict("Pending world changed")
            cur=c.execute("""INSERT OR IGNORE INTO native_world_reviews
                (request_id,candidate_hash,stage,profile,updated_at) VALUES(?,?,'assessing',?,?)""",
                (request,h,sealed(profile),now()))
            return cur.rowcount==1

    def finish(self,request,h,stage,report=None):
        if stage not in ("passed","rejected","failed") or (stage!="failed")!=(report is not None):
            raise ValueError("Invalid world review completion")
        if report is not None:
            p=report["packet"]
            if (digest(p)!=report["hash"] or p["candidate_hash"]!=h
                or p["status"]!=("world_pass_proposal" if stage=="passed" else "world_rejected")
                or p["publication_allowed"] is not False or p["world_changed"] is not False):
                raise ValueError("Invalid world proposal")
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            job=pending(c)
            if not job or job["request_id"]!=request or json.loads(job["candidate"])["sha256"]!=h:
                raise Conflict("World changed during review")
            cur=c.execute("""UPDATE native_world_reviews SET stage=?,report=?,updated_at=?
                WHERE request_id=? AND candidate_hash=? AND stage='assessing'""",
                (stage,sealed(report) if report is not None else None,now(),request,h))
            if cur.rowcount!=1:raise Conflict("World review already completed")

    def retry(self,request,*,candidate_hash,reason):
        """Explicitly discard a rejected speculative branch, never change the action.

        Re-run the original native engine from the original approved base.
        This is not a request to force another outcome or repair private facts.
        """
        if not isinstance(reason,str) or not 15<=len(reason.strip())<=2000:
            raise ValueError("Trusted reason for recalculation required")
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            job=pending(c)
            if not job or job["request_id"]!=request:raise Conflict("Exact rejected world required")
            candidate=json.loads(job["candidate"])
            if candidate["sha256"]!=candidate_hash:raise Conflict("Rejected candidate changed")
            review=c.execute("SELECT stage,report FROM native_world_reviews WHERE request_id=? AND candidate_hash=?",
                (request,candidate_hash)).fetchone()
            if not review or review["stage"] not in ("rejected","failed"):
                raise Conflict("Only rejected or failed world review may be retried")
            n=c.execute("SELECT COUNT(*) AS n FROM native_world_retries WHERE request_id=?",(request,)).fetchone()["n"]
            if n>=MAX_WORLD_RETRIES:raise Conflict("World recalculation limit reached")
            base=c.execute("SELECT base_pair FROM native_requests WHERE request_id=?",(request,)).fetchone()
            head=c.execute("SELECT pair_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
            if not base or base["base_pair"]!=(head["pair_digest"] if head else None):
                raise Conflict("Original approved world base changed")
            c.execute("""INSERT INTO native_world_retries
                (request_id,attempt,candidate_hash,candidate,report,review_stage,reason,created_at)
                VALUES(?,?,?,?,?,?,?,?)""",
                (request,n+1,candidate_hash,job["candidate"],review["report"],review["stage"],reason,now()))
            cur=c.execute("""UPDATE native_jobs SET stage='retry_proposal',candidate=NULL,approval=NULL,
                draft=NULL,error_code=NULL,updated_at=? WHERE request_id=? AND stage='world_review'""",(now(),request))
            if cur.rowcount!=1:raise Conflict("Pending world changed")
            return n+1

    def retry_history(self,request):
        with self.store.db() as c:
            rows=c.execute("SELECT * FROM native_world_retries WHERE request_id=? ORDER BY attempt",(request,)).fetchall()
        return [dict(r)|{"candidate":json.loads(r["candidate"]),"report":json.loads(r["report"]) if r["report"] else None} for r in rows]

    def accept(self,request,*,evidence_text,expected_candidate=None,expected_report=None,boundary=None):
        """Trust comes from the local caller, not from the model."""
        from local_web.world_review import evidence,validate_report
        from integrations.adventure_turn_review import approve
        job=Jobs(self.store).current();r=self.current()
        if not job or not r or r["request_id"]!=request or r["stage"]!="passed" or job["request_id"]!=request:
            raise Conflict("No exact passed world review")
        base=self.store.native_base();candidate=job["candidate"];report=r["report"]
        if ((expected_candidate is not None and candidate["sha256"]!=expected_candidate)
            or (expected_report is not None and report["hash"]!=expected_report)):
            raise Conflict("Reviewed world packet no longer matches the operator decision")
        if validate_report(evidence(candidate,base),report["packet"]["response"])!=report:
            raise ValueError("World report no longer matches evidence")
        receipt=approve(candidate,base=base,
            reviewed_hashes={x["id"]:x["hash"] for x in report["packet"]["visible"]},
            world_hash=candidate["packet"]["world"]["sha256"],evidence=evidence_text,scope="synthetic",**({"boundary":boundary} if boundary is not None else {}))
        Jobs(self.store).approve(request,receipt)
        return receipt


def tick(store,profile,*,model_factory):
    from local_web.world_review import assess
    job=Jobs(store).current()
    if not job or job["stage"]!="world_review":return "idle"
    req=job["request_id"];candidate=job["candidate"];h=candidate["sha256"]
    q=WorldQueue(store);old=q.current()
    try:
        if old:
            if old["profile"]!=profile:return "configuration_mismatch"
            if old["stage"]=="assessing":
                q.finish(req,h,"failed");return "failed"
            return old["stage"]
        if not q.begin(req,h,profile):return "changed"
        try:
            report=assess(candidate,store.native_base(),model=model_factory())
        except Conflict:raise
        except Exception:
            q.finish(req,h,"failed");return "failed"
        stage="passed" if report["packet"]["status"]=="world_pass_proposal" else "rejected"
        q.finish(req,h,stage,report)
        return stage
    except Conflict:return "changed"


def main():
    import argparse
    import os
    from pathlib import Path
    import time
    from local_web.store import Store
    from local_web.server import process_lock
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,required=True)
    s=p.add_subparsers(dest="command",required=True)
    w=s.add_parser("run");w.add_argument("--model",required=True);w.add_argument("--once",action="store_true");w.add_argument("--delegate-model",help="Explicit synthetic opt-in for independent complete bounded delta review")
    x=s.add_parser("export");x.add_argument("--request",required=True);x.add_argument("--out",type=Path,required=True)
    a=s.add_parser("accept");a.add_argument("--request",required=True);a.add_argument("--evidence",required=True);a.add_argument("--boundary",choices=("continue_world","player_decision"))
    retry=s.add_parser("retry");retry.add_argument("--request",required=True);retry.add_argument("--candidate-hash",required=True);retry.add_argument("--reason",required=True)
    history=s.add_parser("history");history.add_argument("--request",required=True);history.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    if args.data.resolve().is_relative_to(root) or (hasattr(args,"out") and args.out.resolve().is_relative_to(root)):
        p.error("Use private paths outside checkout")
    if not (args.data/"chat.sqlite3").is_file():p.error("Existing rehearsal database required")
    store=Store(args.data/"chat.sqlite3")
    if not store.world_review_required():p.error("World review mode required")
    queue=WorldQueue(store)
    if args.command=="accept":
        queue.accept(args.request,evidence_text=args.evidence,**({"boundary":args.boundary} if args.boundary is not None else {}))
        print("Trusted world approval stored. Narrator can proceed.");return
    if args.command=="retry":
        attempt=queue.retry(args.request,candidate_hash=args.candidate_hash,reason=args.reason)
        print(json.dumps({"retry":attempt,"canonical":False}));return
    if args.command in ("export","history"):
        if args.command=="history":
            row=queue.retry_history(args.request)
        else:
            row=queue.current()
            if not row or row["request_id"]!=args.request:raise Conflict("No exact world review")
        raw=sealed(row).encode("utf-8")
        args.out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        fd=os.open(args.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"wb") as file:file.write(raw)
        print("Private report exported.");return
    from integrations.concordia_local import installed_profile,local_endpoint,_tag
    from concordia.contrib.language_models.ollama.ollama_model import OllamaLanguageModel
    import ollama
    profile=installed_profile(args.model,args.model)
    second=installed_profile(args.delegate_model,args.delegate_model) if args.delegate_model else None
    if second and second["model_digest"]==profile["model_digest"]:p.error("Delegated world reviewer must use distinct installed weights")
    class Reviewer:
        def sample_text(self,prompt,**kwargs):
            if installed_profile(args.model,args.model)!=profile:raise ValueError("World critic model changed")
            model=OllamaLanguageModel(_tag(args.model),system_message="Review exact private world evidence. Return JSON only.")
            model._client=ollama.Client(host=local_endpoint(),timeout=180)
            result=model.sample_text(prompt,**kwargs)
            if installed_profile(args.model,args.model)!=profile:raise ValueError("World critic model changed")
            return result
    class SecondReviewer:
        def sample_text(self,prompt,**kwargs):
            tag=args.delegate_model
            if installed_profile(tag,tag)!=second:raise ValueError("Second world critic artifact changed")
            model=OllamaLanguageModel(_tag(tag),system_message="Independently review all supplied native changes. Return JSON only.")
            model._client=ollama.Client(host=local_endpoint(),timeout=180)
            result=model.sample_text(prompt,**kwargs)
            if installed_profile(tag,tag)!=second:raise ValueError("Second world critic artifact changed")
            return result
    with process_lock(args.data/"world-review-worker.lock"):
        last=None
        while True:
            status=tick(store,profile,model_factory=Reviewer)
            if second and status=="passed":
                from local_web.delegated_world import tick as delegate
                status=delegate(store,second,model_factory=SecondReviewer)
            if status!=last:print(status,flush=True);last=status
            if args.once:return
            time.sleep(1)

if __name__=="__main__":main()
