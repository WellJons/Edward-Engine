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
    if (not isinstance(plan,dict) or set(plan)!={"context_hash","mode","beats"}
        or plan["context_hash"]!=context["hash"] or plan["mode"] not in MODES
        or not isinstance(plan["beats"],list)):
        raise ValueError("Invalid source-only direction")
    ids=[e["id"] for e in p["turn"]["packet"]["consequences"]]
    if len(plan["beats"])!=len(ids):raise ValueError("Incomplete source direction")
    for i,b in zip(ids,plan["beats"]):
        if (not isinstance(b,dict) or set(b)!={"id","emphasis"} or type(b["id"]) is not int
            or b["id"]!=i or not isinstance(b["emphasis"],str) or b["emphasis"] not in EMPHASIS):
            raise ValueError("Unknown, reordered or unsafe editorial beat")
    return plan

def propose(context,*,model):
    from local_web.native_planner import model_json
    p=checked_context(context)
    # Exact visible source only. No private quality brief, world state or
    # future events. Keep older history bounded with explicit coverage.
    plan=model_json(model,
        "Plan editorial emphasis BEFORE prose. Return exactly context_hash, mode, beats. "
        "Copy the hash. Choose mode from allowed_modes. Each beat is exactly "
        "{id,emphasis}, one for every current event in order. Choose emphasis from allowed_emphasis. "
        "Never invent events, character states or facts. Labels guide style only. "
        "Use neutral if unsure. No free text, no narration, no approval.",
        {"context_hash":context["hash"],"current":p["turn"],"prior":p["prior"][-3:],
         "prior_truncated":len(p["prior"])>3,"allowed_modes":sorted(MODES),
         "allowed_emphasis":list(EMPHASIS)})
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
    if not row or row["stage"]!="ready":raise Conflict("Source direction is not ready")
    if row["context_hash"]!=context["hash"]:raise Conflict("Source direction belongs to another context")
    return validate(context,json.loads(row["plan"]))

def ready(c,request,approval):
    """Atomic gate before drafting. Exact turn approval is immutable here."""
    if not required(c):return
    row=_row(c,request)
    if not row or row["stage"]!="ready" or row["approval_hash"]!=approval["sha256"]:
        raise Conflict("Exact source direction required before drafting")

def tick(store,profile,*,model_factory):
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
            plan=propose(ctx,model=model_factory())
            stage="ready"
        except Exception:
            plan=None;stage="failed"
        with store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            pending=_job(c)
            if not pending or pending["request_id"]!=req or pending["approval"]!=sealed(job["approval"]):
                raise Conflict("Approved source changed during planning")
            cur=c.execute("""UPDATE native_source_directions SET stage=?,plan=?,updated_at=?
                WHERE request_id=? AND context_hash=? AND stage='planning'""",
                (stage,sealed(plan) if plan is not None else None,now(),req,h))
            if cur.rowcount!=1:raise Conflict("Source direction already completed")
        return stage
    except Conflict:return "changed"
