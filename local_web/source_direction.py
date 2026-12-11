"""Optional source-only dramatic direction before Astra generates prose.

Only fixed editorial labels cross the narrator boundary. Neither private
world state nor free-form local planner text is exported. Direction is
not semantic approval; all existing world/quality gates remain mandatory.
"""
import json
from core.turns import digest
from core.direction import MODES
from integrations.adventure_narrative_context import checked_context,export_context
from local_web.jobs import Jobs,sealed
from local_web.store import Conflict,now

EMPHASIS={
    "neutral":"Передай событие непосредственно, без лишних выводов.",
    "sensory":"Выдели уже подтверждённые чувственные детали, не добавляя новых.",
    "consequence":"Подчеркни подтверждённое последствие и его значение в пределах источника.",
    "interaction":"Выдели наблюдаемое взаимодействие; не добавляй реплик, жестов или мыслей.",
    "tension":"Сохрани напряжение и неопределённость источника, не придумывая угроз.",
    "quiet":"Не форсируй поворот; сохрани естественную паузу и точность источника.",
}

def validate(context,plan):
    p=checked_context(context)
    if (not isinstance(plan,dict) or set(plan)-{"history"}!={"context_hash","mode","beats"}
        or plan["context_hash"]!=context["hash"] or plan["mode"] not in MODES
        or not isinstance(plan["beats"],list)):
        raise ValueError("Invalid source-only direction")
    ids=[e["id"] for e in p["turn"]["packet"]["consequences"]]
    if len(plan["beats"])!=len(ids):raise ValueError("Incomplete source direction")
    for i,b in zip(ids,plan["beats"]):
        if (not isinstance(b,dict) or set(b)!={"id","emphasis"} or type(b["id"]) is not int
            or b["id"]!=i or not isinstance(b["emphasis"],str) or b["emphasis"] not in EMPHASIS):
            raise ValueError("Unknown, reordered or unsafe editorial beat")
    if "history" in plan:
        from integrations.adventure_history_selection import validate as validate_history
        validate_history(context,plan["history"])
    return plan

def propose(context,*,model,history=None):
    from local_web.native_planner import model_json
    p=checked_context(context)
    # Exact visible source only. No private quality brief, world state or
    # future events. Keep older history bounded with explicit coverage.
    prior=p["prior"][-3:]
    if history is not None:
        from integrations.adventure_history_selection import material
        prior=material(context,history)
    plan=model_json(model,
        "Plan editorial emphasis BEFORE prose. Return exactly context_hash, mode, beats. "
        "Copy the hash. Choose mode from allowed_modes. Each beat is exactly "
        "{id,emphasis}, one for every current event in order. Choose emphasis from allowed_emphasis. "
        "Never invent events, character states or facts. Labels guide style only. "
        "Use neutral if unsure. No free text, no narration, no approval.",
        {"context_hash":context["hash"],"current":p["turn"],"prior":prior,
         "prior_truncated":(prior.get("represented_sources",prior["selected_sources"])<prior["total_sources"] if history is not None else len(p["prior"])>3),"allowed_modes":sorted(MODES),
         "allowed_emphasis":list(EMPHASIS)})
    if "history" in plan:raise ValueError("Model cannot select or replace native history receipt")
    if history is not None:plan["history"]=history
    return validate(context,plan)

def narrator_hints(context,plan):
    validate(context,plan)
    return {"mode":plan["mode"],"beats":[{"id":b["id"],"instruction":EMPHASIS[b["emphasis"]]} for b in plan["beats"]]}

def _job(c):
    return c.execute("""SELECT j.request_id,j.approval,j.candidate FROM native_jobs j JOIN turns t
        ON t.request_id=j.request_id WHERE j.stage='approved' AND t.channel='chronicles'
        AND t.status='queued'""").fetchone()

def _row(c,request):
    return c.execute("SELECT * FROM native_source_directions WHERE request_id=?",(request,)).fetchone()

def public_status(c):
    job=_job(c)
    if not job:return None
    row=_row(c,job["request_id"])
    return {"stage":row["stage"]} if row else None

def required(c):
    return c.execute("SELECT 1 FROM settings WHERE key='source_direction_required' AND value='1'").fetchone() is not None

def enable(store):
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        if not store._quality_required(c):raise Conflict("Strict quality rehearsal required")
        if required(c):return
        if c.execute("SELECT 1 FROM turns WHERE channel='chronicles' LIMIT 1").fetchone():
            raise Conflict("Source direction requires a fresh Chronicle timeline")
        c.execute("INSERT INTO settings(key,value) VALUES('source_direction_required','1')")

def enabled(store):
    with store.db() as c:return required(c)

def saved(store,request,context):
    with store.db() as c:
        row=_row(c,request)
        config=_history_config(c)
    if not row or row["stage"]!="ready":raise Conflict("Source direction is not ready")
    if row["context_hash"]!=context["hash"]:raise Conflict("Source direction belongs to another context")
    plan=validate(context,json.loads(row["plan"]))
    require_history(plan,config)
    with store.db() as c:
        require_catalog(c,plan)
    return plan

def ready(c,request,approval):
    """Atomic gate before drafting. Exact turn approval is immutable here."""
    if not required(c):return
    row=_row(c,request)
    if not row or row["stage"]!="ready" or row["approval_hash"]!=approval["sha256"]:
        raise Conflict("Exact source direction required before drafting")
    plan=json.loads(row["plan"])
    require_history(plan,_history_config(c))
    require_catalog(c,plan)

def tick(store,profile,*,model_factory,history_selector=None):
    job=Jobs(store).current()
    if not job or job["stage"]!="approved":return "idle"
    req=job["request_id"]
    ctx=export_context(job["candidate"],job["approval"],base=store.native_base())
    ah=job["approval"]["sha256"];h=ctx["hash"]
    try:
        with store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            pending=_job(c)
            if not pending or pending["request_id"]!=req or pending["approval"]!=sealed(job["approval"]):
                raise Conflict("Approved source changed")
            config=_history_config(c)
            if bool(config)!=(history_selector is not None):return "configuration_mismatch"
            row=_row(c,req)
            if row:
                if row["profile"]!=sealed(profile) or row["context_hash"]!=h or row["approval_hash"]!=ah:
                    return "configuration_mismatch"
                if row["stage"]=="planning":
                    c.execute("UPDATE native_source_directions SET stage='failed',updated_at=? WHERE request_id=?",(now(),req))
                    return "failed"
                return row["stage"]
            c.execute("""INSERT INTO native_source_directions
                (request_id,context_hash,approval_hash,profile,stage,updated_at)
                VALUES(?,?,?,?,'planning',?)""",(req,h,ah,sealed(profile),now()))
        try:
            history=history_selector(ctx) if history_selector is not None else None
            plan=propose(ctx,model=model_factory(),history=history) if history is not None else propose(ctx,model=model_factory())
            require_history(plan,config)
            stage="ready"
        except Exception:
            plan=None;stage="failed"
        with store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            pending=_job(c)
            if not pending or pending["request_id"]!=req or pending["approval"]!=sealed(job["approval"]):
                raise Conflict("Approved source changed during planning")
            if stage=="ready":require_catalog(c,plan,exact=True)
            cur=c.execute("""UPDATE native_source_directions SET stage=?,plan=?,updated_at=?
                WHERE request_id=? AND context_hash=? AND stage='planning'""",
                (stage,sealed(plan) if plan is not None else None,now(),req,h))
            if cur.rowcount!=1:raise Conflict("Source direction already completed")
        return stage
    except Conflict:return "changed"


def history_config(python,embedding=None,*,layered=False):
    from pathlib import Path
    path=Path(python).absolute()
    if not path.is_file():raise ValueError("Native Talemate interpreter required")
    if embedding is not None and (not isinstance(embedding,str) or not embedding.strip() or len(embedding)>200):
        raise ValueError("Invalid local history embedding")
    config={"python":str(path),"embedding":embedding}
    if layered:config["layered"]=True
    return config


def _history_config(c):
    row=c.execute("SELECT value FROM settings WHERE key='native_history_config'").fetchone()
    return json.loads(row["value"]) if row else None


def require_history(plan,config):
    if config is None:
        if "history" in plan:raise Conflict("Native history not configured for this timeline")
        return
    method="talemate-"+("layered" if config.get("layered") else "perspective")+("-recall" if config["embedding"] else "")+"-v1"
    if not isinstance(plan.get("history"),dict) or plan["history"]["packet"]["method"]!=method:
        raise Conflict("Exact configured native history selection required")


def require_catalog(c,plan,*,exact=False):
    """Bind all selected summary receipts to the trusted append-only catalog."""
    receipt=plan.get("history",{}).get("packet",{})
    if "summary_catalog" not in receipt:return
    from local_web.reviewed_summary_catalog import records
    current=records(c);used=receipt["summary_catalog"]
    if not isinstance(used,list) or (current if exact else current[:len(used)])!=used:
        raise Conflict("Native history receipt differs from reviewed catalog")


def configure_history(store,config):
    """Persistent explicit opt-in, never silently change prompt policy."""
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT value FROM settings WHERE key='native_history_config'").fetchone()
        if row:
            if json.loads(row["value"])!=config:raise Conflict("Timeline requires original native history configuration")
            return
        if config is None:return
        if not required(c) or c.execute("SELECT 1 FROM turns WHERE channel='chronicles' LIMIT 1").fetchone():
            raise Conflict("Native history requires a fresh strict source-direction timeline")
        c.execute("INSERT INTO settings(key,value) VALUES('native_history_config',?)",(sealed(config),))


def select_history(context,config,*,timeout=180,summaries=None):
    import os
    from pathlib import Path
    import tempfile
    import subprocess
    from scripts.native_session import worker_env
    from integrations.adventure_history_selection import validate as validate_history
    root=Path(__file__).resolve().parents[1]
    if bool(config.get("layered"))!=(summaries is not None):raise Conflict("Exact configured summary catalog required")
    with tempfile.TemporaryDirectory(prefix="edward-history-worker-") as directory:
        folder=Path(directory);inp=folder/"input.json";out=folder/"receipt.json"
        inp.write_text(sealed(context),encoding="utf-8")
        args=[config["python"],"-m","scripts.native_history_selection","--input",str(inp),"--out",str(out)]
        if config["embedding"]:args.extend(["--embedding-model",config["embedding"]])
        if summaries is not None:
            catalog=folder/"summaries.json";catalog.write_text(sealed(summaries),encoding="utf-8")
            args.extend(["--summaries",str(catalog)])
        subprocess.run(args,cwd=root,env=worker_env(root),stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,check=True,timeout=timeout)
        if out.stat().st_size>1024*1024:raise ValueError("History receipt too large")
        result=json.loads(out.read_text(encoding="utf-8"))
    validate_history(context,result)
    require_history({"history":result},config)
    if summaries is not None and result["packet"]["summary_catalog"]!=summaries:
        raise ValueError("Native worker changed reviewed summary catalog")
    return result
