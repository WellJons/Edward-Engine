"""Durable opt-in local planner; one automatic proposal per exact draft.

Plans remain proposals until trusted acceptance or explicit synthetic
opt-in to validated critic enqueue. No automatic world or narrative
approval. Interrupted inference is never silently repeated.
"""
import json
from core.turns import digest
from local_web.jobs import Jobs,sealed
from local_web.store import Conflict,now


def pending(c):
    return c.execute("""SELECT j.request_id,j.draft FROM native_jobs j JOIN turns t
        ON t.request_id=j.request_id WHERE j.stage='narrative_review'
        AND t.channel='chronicles' AND t.status='queued'""").fetchone()


def public_planner(c):
    job=pending(c)
    if not job:return None
    h=digest(json.loads(job["draft"]))
    row=c.execute("SELECT stage FROM native_planner_jobs WHERE request_id=? AND draft_hash=?",
        (job["request_id"],h)).fetchone()
    return dict(row) if row else None


class PlannerQueue:
    def __init__(self,store):self.store=store
    def current(self):
        with self.store.db() as c:
            job=pending(c)
            if not job:return None
            h=digest(json.loads(job["draft"]))
            row=c.execute("SELECT * FROM native_planner_jobs WHERE request_id=? AND draft_hash=?",
                (job["request_id"],h)).fetchone()
        if not row:return None
        result=dict(row)
        for k in ("profile","proposal"):
            if result[k] is not None:result[k]=json.loads(result[k])
        return result

    def begin(self,request,draft_hash,profile):
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            job=pending(c)
            if not job or job["request_id"]!=request or digest(json.loads(job["draft"]))!=draft_hash:
                raise Conflict("Pending draft changed")
            if c.execute("SELECT 1 FROM native_quality_attempts WHERE request_id=? AND stage NOT IN ('repaired','failed')",
                         (request,)).fetchone():
                raise Conflict("Critic already has an active reviewed plan")
            cur=c.execute("""INSERT OR IGNORE INTO native_planner_jobs
                (request_id,draft_hash,stage,profile,updated_at) VALUES(?,?,'planning',?,?)""",
                (request,draft_hash,sealed(profile),now()))
            return cur.rowcount==1

    def finish(self,request,draft_hash,stage,proposal=None):
        if stage not in ("ready","failed") or (stage=="ready")!=(proposal is not None):
            raise ValueError("Invalid planner completion")
        if proposal is not None:
            p=proposal["packet"]
            if (digest(p)!=proposal["hash"] or p["request"]!=request
                or p["draft_hash"]!=draft_hash or p["status"]!="plan_proposal"
                or p["publication_allowed"] is not False or p["world_changed"] is not False):
                raise ValueError("Planner proposal belongs to another draft")
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            job=pending(c)
            if not job or job["request_id"]!=request or digest(json.loads(job["draft"]))!=draft_hash:
                raise Conflict("Pending draft changed during planning")
            cur=c.execute("""UPDATE native_planner_jobs SET stage=?,proposal=?,updated_at=?
                WHERE request_id=? AND draft_hash=? AND stage='planning'""",
                (stage,sealed(proposal) if proposal is not None else None,now(),request,draft_hash))
            if cur.rowcount!=1:raise Conflict("Planner task already completed")


def tick(store,profile,*,model_factory,history_selector=None,auto_plan_profile=None):
    from local_web.native_planner import propose
    from local_web.quality_queue import QualityQueue
    if not store.quality_required():raise Conflict("Strict quality rehearsal required")
    job=Jobs(store).current()
    if job and job["stage"]=="approved":
        from local_web.source_direction import enabled,tick as source_tick
        if enabled(store):return "source_"+source_tick(store,profile,model_factory=model_factory,history_selector=history_selector)
    if not job or job["stage"]!="narrative_review":return "idle"
    attempt=QualityQueue(store).current()
    if attempt and attempt["stage"]!="repaired":return "critic_active"
    queue=PlannerQueue(store);old=queue.current()
    req=job["request_id"];h=digest(job["draft"])
    try:
        if old:
            if old["profile"]!=profile:return "configuration_mismatch"
            if old["stage"]=="planning":
                queue.finish(req,h,"failed")
                return "failed"
            if old["stage"]=="ready" and auto_plan_profile is not None:
                # Explicit synthetic opt-in: the exact validated plan can
                # enter the separate critic queue, but cannot approve prose.
                from local_web.native_planner import accept
                try:accept(store,req,old["proposal"],profile=auto_plan_profile)
                except Conflict:raise
                except (ValueError,TypeError,KeyError):return "plan_review_required"
                return "critic_queued"
            return old["stage"]
        if not queue.begin(req,h,profile):return "changed"
        try:
            proposal=propose(store,req,model=model_factory())
        except Conflict:raise
        except Exception:
            queue.finish(req,h,"failed");return "failed"
        queue.finish(req,h,"ready",proposal)
        return "ready"
    except Conflict:return "changed"


def main():
    import argparse
    from pathlib import Path
    import time
    from local_web.store import Store
    from local_web.server import process_lock
    from integrations.concordia_local import installed_profile,local_endpoint,_tag
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--model",required=True)
    p.add_argument("--once",action="store_true")
    p.add_argument("--auto-plan-critic",help="Explicit synthetic opt-in: enqueue structurally validated plans for this installed critic")
    p.add_argument("--history-python",type=Path)
    p.add_argument("--history-embedding")
    p.add_argument("--history-layered",action="store_true")
    args=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    if args.data.resolve().is_relative_to(root):p.error("Use private data outside checkout")
    if not (args.data/"chat.sqlite3").is_file():p.error("Existing rehearsal database required")
    store=Store(args.data/"chat.sqlite3")
    if not store.quality_required():p.error("Strict quality rehearsal required")
    from local_web.source_direction import history_config,configure_history,select_history
    if (args.history_embedding or args.history_layered) and not args.history_python:p.error("History options need Talemate interpreter")
    config=history_config(args.history_python,args.history_embedding,layered=args.history_layered) if args.history_python else None
    configure_history(store,config)
    from local_web.reviewed_summary_catalog import for_context
    def select_configured(ctx):
        catalog=for_context(store,ctx) if config.get("layered") else None
        return select_history(ctx,config,summaries=catalog)
    selector=select_configured if config else None
    profile=installed_profile(args.model,args.model)
    auto_plan_profile=installed_profile(args.auto_plan_critic,args.auto_plan_critic) if args.auto_plan_critic else None
    from concordia.contrib.language_models.ollama.ollama_model import OllamaLanguageModel
    import ollama
    class Planner:
        def sample_text(self,prompt,**kwargs):
            if installed_profile(args.model,args.model)!=profile:raise ValueError("Planner model changed")
            model=OllamaLanguageModel(_tag(args.model),system_message="Prepare evidence-bound private direction. Return JSON only.")
            model._client=ollama.Client(host=local_endpoint(),timeout=180)
            result=model.sample_text(prompt,**kwargs)
            if installed_profile(args.model,args.model)!=profile:raise ValueError("Planner model changed")
            return result
    with process_lock(args.data/"planner-worker.lock"):
        last=None
        while True:
            status=tick(store,profile,model_factory=Planner,history_selector=selector,auto_plan_profile=auto_plan_profile)
            if status!=last:print(status,flush=True);last=status
            if args.once:return
            time.sleep(1)

if __name__=="__main__":main()
