"""Opt-in second independent local critic for final synthetic scene publication.

The world must already have been independently approved. A second model
reviews the same immutable source, brief, plan and draft, without seeing the
first model's verdict. Operator delegation is explicit; this is not human
attestation, proof of model quality or authority to publish real canon.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import subprocess
import tempfile

from core.turns import digest
from local_web.jobs import Jobs,sealed
from local_web.store import Store,Conflict,now
from local_web.quality_queue import QualityQueue
from local_web.review_console import snapshot,verify_export
from scripts.native_session import worker_env

ROOT=Path(__file__).resolve().parents[1]
PREFIX="Delegated synthetic second-critic review "
DDL="""CREATE TABLE IF NOT EXISTS native_delegated_reviews(
    request_id TEXT NOT NULL REFERENCES native_jobs(request_id),
    export_hash TEXT NOT NULL, primary_hash TEXT NOT NULL,
    draft_hash TEXT NOT NULL, brief_hash TEXT NOT NULL,
    profile TEXT NOT NULL, stage TEXT NOT NULL CHECK(stage IN ('assessing','passed','rejected','failed')),
    report TEXT, updated_at TEXT NOT NULL,
    PRIMARY KEY(request_id,export_hash)
);"""


def _profile(profile):
    from integrations.adventure_turn_review import model_profile
    result=model_profile({"diagnostic_model_mode":"local_ollama","diagnostic_model_profile":profile})
    if result["model_digest"]!=result["embedding_digest"] or result["model"]!=result["embedding_model"]:
        raise ValueError("Expected exact installed final reviewer model profile")
    return result


def independent(package,profile):
    p=package["packet"]
    second=_profile(profile)
    first=_profile(p["profile"])
    if first["model_digest"]==second["model_digest"]:
        raise ValueError("Final reviewer must be a distinct model artifact")
    if p["gate"]!="narrative" or p["scope"]!="synthetic" or p["canonical"] is not False:
        raise ValueError("Delegation is only for a strict synthetic narrative gate")
    return second


def _identity(package,profile):
    p=package["packet"];independent(package,profile)
    return (p["request"],package["hash"],p["report"]["hash"],digest(p["draft"]),p["brief"]["hash"],sealed(profile))


def current(c,package):
    p=package["packet"]
    return c.execute("SELECT * FROM native_delegated_reviews WHERE request_id=? AND export_hash=?",
                     (p["request"],package["hash"])).fetchone()


def public_status(c):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='native_delegated_reviews'").fetchone():return None
    r=c.execute("""SELECT d.stage FROM native_delegated_reviews d
        JOIN native_jobs j ON j.request_id=d.request_id
        JOIN turns t ON t.request_id=j.request_id
        WHERE j.stage='narrative_review' AND t.status='queued'
        ORDER BY d.rowid DESC LIMIT 1""").fetchone()
    return dict(r) if r else None


def claim(store,package,profile):
    p=verify_export(store,package)
    ident=_identity(package,profile)
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        from local_web.quality_queue import active,latest
        j=active(c,p["request"]);q=latest(c,p["request"])
        if (j["draft"]!=sealed(p["draft"]) or q is None or q["stage"]!="passed"
            or q["attempt"]!=p["attempt"] or json.loads(q["report"])["proposal"]!=p["report"]
            or q["profile"]!=sealed(p["profile"])):
            raise Conflict("Primary critic or pending draft changed")
        inserted=c.execute("""INSERT OR IGNORE INTO native_delegated_reviews
            (request_id,export_hash,primary_hash,draft_hash,brief_hash,profile,stage,updated_at)
            VALUES(?,?,?,?,?,?,'assessing',?)""",(*ident,now()))
        if inserted.rowcount!=1:raise Conflict("Independent review already claimed")
        return dict(current(c,package))


def checked_report(package,report):
    p=package["packet"]
    if (not isinstance(report,dict) or set(report)!={"packet","hash"}
        or digest(report["packet"])!=report["hash"]):
        raise ValueError("Changed independent final review")
    q=report["packet"]
    if (set(q)!={"scope","status","brief_hash","draft_hash","assessment","witness_performance","failed","publication_allowed","world_changed"}
        or q["scope"]!="synthetic" or q["brief_hash"]!=p["brief"]["hash"]
        or q["draft_hash"]!=digest(p["draft"])
        or q["publication_allowed"] is not False or q["world_changed"] is not False):
        raise ValueError("Independent review belongs to another scene")
    from integrations.adventure_scene_quality import review
    tested=review(p["context"],p["brief"],p["draft"],**p["plan"],
        assessment=q["assessment"],witness_performance=q["witness_performance"],
        reviewer="Independent synthetic review validation, not publication")
    failed=tested.get("failed",[])
    if failed!=q["failed"] or q["status"]!=("model_rejected" if failed else "model_pass_proposal"):
        raise ValueError("Independent review verdict differs from validated evidence")
    return "rejected" if failed else "passed"


def finish(store,package,profile,stage,report=None):
    if stage not in ("passed","rejected","failed") or (stage!="failed")!=(report is not None):
        raise ValueError("Invalid delegated critic completion")
    if report is not None and checked_report(package,report)!=stage:
        raise ValueError("Independent critic verdict mismatch")
    p=verify_export(store,package);ident=_identity(package,profile)
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        from local_web.quality_queue import active,latest
        j=active(c,p["request"]);q=latest(c,p["request"])
        if (j["draft"]!=sealed(p["draft"]) or q is None or q["stage"]!="passed"
            or q["attempt"]!=p["attempt"] or json.loads(q["report"])["proposal"]!=p["report"]):
            raise Conflict("Pending scene changed during independent review")
        cur=c.execute("""UPDATE native_delegated_reviews SET stage=?,report=?,updated_at=?
            WHERE request_id=? AND export_hash=? AND primary_hash=? AND draft_hash=? AND brief_hash=?
              AND profile=? AND stage='assessing'""",
            (stage,sealed(report) if report else None,now(),*ident))
        if cur.rowcount!=1:raise Conflict("Delegated review no longer pending")


def label(export_hash,report_hash):
    return PREFIX+export_hash+" / "+report_hash+"; explicit rehearsal opt-in; no human attestation."


def require_publishable(c,request,bundle):
    receipt=bundle.get("quality",{}).get("receipt",{}).get("packet",{})
    reviewer=receipt.get("reviewer","")
    if not isinstance(reviewer,str) or not reviewer.startswith(PREFIX):return
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='native_delegated_reviews'").fetchone():
        raise Conflict("Missing delegated final review")
    from local_web.quality_queue import latest
    primary=latest(c,request)
    if primary is None or primary["stage"]!="passed":raise Conflict("Missing primary critic")
    report=json.loads(primary["report"])["proposal"]
    rows=c.execute("SELECT * FROM native_delegated_reviews WHERE request_id=? AND stage='passed'",(request,)).fetchall()
    for row in rows:
        other=json.loads(row["report"]);p=other["packet"]
        if reviewer!=label(row["export_hash"],other["hash"]):continue
        if (digest(p)!=other["hash"] or p.get("status")!="model_pass_proposal" or p.get("failed")
            or p.get("scope")!="synthetic" or p.get("publication_allowed") is not False or p.get("world_changed") is not False
            or row["primary_hash"]!=report["hash"]
            or row["draft_hash"]!=digest(receipt["native_review"]["packet"]["draft"])
            or row["brief_hash"]!=receipt["brief_hash"] or p["draft_hash"]!=row["draft_hash"]
            or p["brief_hash"]!=row["brief_hash"]
            or receipt["assessment"]!=p["assessment"] or receipt["witness_performance"]!=p["witness_performance"]
            or _profile(json.loads(row["profile"]))["model_digest"]==_profile(json.loads(primary["profile"]))["model_digest"]):
            raise Conflict("Delegated publication differs from exact independent review")
        return
    raise Conflict("Missing exact independent final review receipt")


async def tick(store,profile,*,assess,scene_factory):
    job=Jobs(store).current()
    if not job or job["stage"]!="narrative_review":return "idle"
    q=QualityQueue(store).current()
    if not q or q["stage"]!="passed":return "primary_pending"
    if not store.quality_required() or not store.world_review_required():return "strict_review_required"
    try:
        package=snapshot(store,job["request_id"])
        try:independent(package,profile)
        except ValueError:return "distinct_model_required"
        with store.db() as c:
            old=current(c,package)
            old=dict(old) if old else None
        if old is None:
            row=claim(store,package,profile)
            if row["stage"]!="assessing" or row["profile"]!=sealed(profile):return "changed"
            try:
                # Supply no first-critic verdict or private world checkpoint.
                p=package["packet"]
                material={k:p[k] for k in ("context","brief","draft","plan")}
                report=assess(material,profile)
                stage=checked_report(package,report)
            except Conflict:raise
            except Exception:
                finish(store,package,profile,"failed");return "failed"
            finish(store,package,profile,stage,report);return stage
        if old["profile"]!=sealed(profile):return "configuration_mismatch"
        if old["stage"]=="assessing":
            # Interrupted inference never silently repeats.
            finish(store,package,profile,"failed");return "failed"
        if old["stage"]!="passed":return old["stage"]
        p=verify_export(store,package)
        report=json.loads(old["report"])
        if checked_report(package,report)!="passed":raise ValueError("Stored final review not passed")
        from local_web.native_quality import publish_reviewed
        second=report["packet"]
        judgment={"brief_hash":p["brief"]["hash"],"draft_hash":digest(p["draft"]),
            "judgment":p["plan"]|{"assessment":second["assessment"],"witness_performance":second["witness_performance"],
                 "reviewer":label(package["hash"],report["hash"])}}
        result=await publish_reviewed(store,p["request"],p["inputs"],judgment,scene_factory=scene_factory)
        return "published" if result.get("revision") else "review_required"
    except Conflict:return "changed"


def _child(python,*args,timeout):
    env=worker_env(os.pathsep.join(map(str,(ROOT,ROOT/"vendor"/"concordia"))))
    return subprocess.run([str(python),"-m","local_web.delegated_review",*map(str,args)],
        cwd=ROOT,env=env,check=True,timeout=timeout,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)


def local_profile(python,model):
    return _profile(json.loads(_child(python,"profile","--model",model,timeout=30).stdout))


def local_assess(python,material,profile):
    with tempfile.TemporaryDirectory(prefix="edward-final-") as directory:
        inp=Path(directory)/"input.json";out=Path(directory)/"output.json"
        inp.write_text(sealed({"material":material,"profile":profile}),encoding="utf-8")
        _child(python,"assess","--input",inp,"--out",out,timeout=300)
        if out.stat().st_size>512000:raise ValueError("Independent review output exceeds limit")
        return json.loads(out.read_text(encoding="utf-8"))


def assess_child(packet):
    from integrations.concordia_local import installed_profile,local_endpoint,_tag
    from concordia.contrib.language_models.ollama.ollama_model import OllamaLanguageModel
    import ollama
    from integrations.adventure_scene_quality import propose_model_assessment
    if set(packet)!={"material","profile"}:raise ValueError("Invalid independent review input")
    p=packet["material"];profile=_profile(packet["profile"]);tag=profile["model"]
    if set(p)!={"context","brief","draft","plan"} or installed_profile(tag,tag)!=profile:
        raise ValueError("Final reviewer artifacts changed")
    model=OllamaLanguageModel(_tag(tag),system_message="Independently attempt to disprove this exact synthetic scene. Return JSON only.")
    model._client=ollama.Client(host=local_endpoint(),timeout=180)
    report=propose_model_assessment(p["context"],p["brief"],p["draft"],model=model,scope="synthetic",**p["plan"])
    if installed_profile(tag,tag)!=profile:raise ValueError("Final reviewer artifacts changed during inference")
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("profile");p.add_argument("--model",required=True)
    a=sub.add_parser("assess");a.add_argument("--input",required=True,type=Path);a.add_argument("--out",required=True,type=Path)
    w=sub.add_parser("run");w.add_argument("--data",required=True,type=Path)
    w.add_argument("--concordia-python",required=True,type=Path);w.add_argument("--model",required=True)
    w.add_argument("--allow-synthetic-publication",action="store_true",required=True);w.add_argument("--once",action="store_true")
    args=parser.parse_args()
    if args.command=="profile":
        from integrations.concordia_local import installed_profile
        print(json.dumps(_profile(installed_profile(args.model,args.model))));return
    if args.command=="assess":
        if args.input.stat().st_size>64*1024*1024 or args.out.exists():parser.error("Invalid private review paths")
        from local_web.review_console import write_private
        write_private(args.out,assess_child(json.loads(args.input.read_text(encoding="utf-8"))));return
    if args.data.resolve().is_relative_to(ROOT) or not (args.data/"chat.sqlite3").is_file():parser.error("Existing private rehearsal required")
    if not args.concordia_python.is_file():parser.error("Concordia Python not found")
    from local_web.server import process_lock
    from talemate.tale_mate import Scene
    profile=local_profile(args.concordia_python,args.model)
    with process_lock(args.data/"delegated-review.lock"):
        store=Store(args.data/"chat.sqlite3")
        async def loop():
            last=None
            while True:
                status=await tick(store,profile,assess=lambda m,p:local_assess(args.concordia_python,m,p),scene_factory=Scene)
                if status!=last:print(status,flush=True);last=status
                if args.once:return
                await asyncio.sleep(1)
        try:asyncio.run(loop())
        except KeyboardInterrupt:pass

if __name__=="__main__":main()
