"""Separate local critic worker; optional bounded Astra prose repair.

Only explicit reviewed inputs/plans are queued. Automatic repair may reuse
the same plan if it still validates; otherwise waits for a new plan.
Neither model can approve a world or publish a scene.
"""
import argparse
import json
from pathlib import Path
import time
from local_web.store import Store,Conflict
from local_web.jobs import Jobs
from local_web.quality_queue import QualityQueue,step,MAX_ATTEMPTS
from local_web.server import process_lock

def repair_astra(store,attempt):
    from integrations.adventure_narrative_context import export_context
    from local_web.astra_narrator import draft_from_context
    row=Jobs(store).current()
    if not row or row["request_id"]!=attempt["request_id"] or row["draft"]!=attempt["original_draft"]:
        raise Conflict("Repair no longer matches pending draft")
    config=row["policy"]
    if config["narrator"]!="astra" or not config["bridge"]:
        raise Conflict("Astra repair not configured")
    p=attempt["report"]["proposal"]["packet"]
    if p["status"]!="model_rejected" or p["publication_allowed"] is not False:
        raise ValueError("Repair requires rejected model proposal")
    ctx=export_context(row["candidate"],row["approval"],base=store.native_base())
    from local_web.source_direction import enabled,saved
    source_plan=saved(store,row["request_id"],ctx) if enabled(store) else None
    return draft_from_context(ctx,bridge=config["bridge"],source_plan=source_plan,style_version=config.get("narrator_style",1),repair={
        "request":row["request_id"],"attempt":attempt["attempt"],
        "failed":p["failed"],"draft":row["draft"]})

def tick(store,profile,*,model_factory,auto_repair=False,repair=repair_astra):
    queue=QualityQueue(store)
    row=queue.current()
    if row is None:return "idle"
    if row["profile"]!=profile:return "configuration_mismatch"
    stage=row["stage"]
    if auto_repair and stage=="rejected" and row["attempt"]<MAX_ATTEMPTS:
        # A world/agency/knowledge error may require a new candidate; a
        # narrator cannot fix missing events. Only style-oriented failures
        # are eligible for automatic repair. Others require explicit review.
        failed=set(row["report"]["proposal"]["packet"]["failed"])
        if failed and failed<={"immersion","variety"}:
            try:queue.request_repair(row["request_id"])
            except Conflict:return "rejected"
            return "repair_pending"
    if auto_repair and stage=="repaired":
        try:
            queue.enqueue(row["request_id"],row["inputs"],row["plan"],profile)
        except (ValueError,TypeError,KeyError):
            return "replan_required"
        return "queued"
    return step(store,profile,model_factory=model_factory,repair=repair if stage=="repair_pending" else None)

def read_private(path):
    if path.stat().st_size>64*1024*1024:raise ValueError("Private input exceeds limit")
    return json.loads(path.read_text(encoding="utf-8-sig"))

def main():
    from integrations.concordia_local import installed_profile,local_endpoint,_tag
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,required=True)
    s=p.add_subparsers(dest="command",required=True)
    q=s.add_parser("enqueue");q.add_argument("--request",required=True)
    q.add_argument("--inputs",required=True,type=Path);q.add_argument("--plan",required=True,type=Path)
    q.add_argument("--model",required=True)
    r=s.add_parser("repair");r.add_argument("--request",required=True)
    e=s.add_parser("export");e.add_argument("--request",required=True);e.add_argument("--out",required=True,type=Path)
    w=s.add_parser("run");w.add_argument("--model",required=True)
    w.add_argument("--auto-repair",action="store_true");w.add_argument("--once",action="store_true")
    a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    paths=[a.data]+[getattr(a,k) for k in ("inputs","plan","out") if hasattr(a,k)]
    if any(v.resolve().is_relative_to(root) for v in paths):p.error("Use private paths outside checkout")
    if not (a.data/"chat.sqlite3").is_file():p.error("Existing rehearsal database required")
    store=Store(a.data/"chat.sqlite3")
    if not store.quality_required():p.error("Strict quality rehearsal required")
    queue=QualityQueue(store)
    if a.command=="repair":
        queue.request_repair(a.request);print("Repair queued; no world changes.");return
    if a.command=="export":
        import os
        from local_web.jobs import sealed
        row=queue.current()
        if row is None or row["request_id"]!=a.request:raise Conflict("Exact pending review required")
        raw=sealed(row).encode("utf-8")
        a.out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"wb") as file:file.write(raw)
        print("Private critic attempt saved; no publication.");return
    profile=installed_profile(a.model,a.model)
    if a.command=="enqueue":
        print(json.dumps({"attempt":queue.enqueue(a.request,read_private(a.inputs),read_private(a.plan),profile)}))
        return
    from concordia.contrib.language_models.ollama.ollama_model import OllamaLanguageModel
    import ollama
    class PinnedCritic:
        def sample_text(self,prompt,**kwargs):
            if installed_profile(a.model,a.model)!=profile:raise ValueError("Critic artifact changed")
            model=OllamaLanguageModel(_tag(a.model),system_message=
                "Act as a critical editor. Return only the requested JSON, not prose.")
            model._client=ollama.Client(host=local_endpoint(),timeout=180)
            result=model.sample_text(prompt,**kwargs)
            if installed_profile(a.model,a.model)!=profile:raise ValueError("Critic artifact changed")
            return result
    with process_lock(a.data/"quality-worker.lock"):
        last=None
        while True:
            status=tick(store,profile,model_factory=PinnedCritic,auto_repair=a.auto_repair)
            if status!=last:print(status,flush=True);last=status
            if a.once:return
            time.sleep(1)

if __name__=="__main__":
    main()
