"""Web handoff for the existing native saga quality gate; synthetic only.

Director supplies reviewed witness/continuity inputs. A separate local
critic can propose a verdict, never mint a trusted publication receipt.
"""
from core.turns import digest
from local_web.store import Conflict
from local_web.jobs import Jobs
from integrations.adventure_narrative_context import export_context
from integrations.adventure_scene_quality import (
    prepare,prepare_next,review,readout,turning_points_from_world,
    propose_model_assessment,
)
from integrations.adventure_talemate_checkpoint import validate_session


def previous_context(previous):
    turns=validate_session(previous["pair"])["turns"]
    p={"scope":"synthetic","turn":turns[-1],"prior":turns[:-1]}
    return {"packet":p,"hash":digest(p)}


def build_brief(context,world,inputs,*,previous):
    points=turning_points_from_world(context,world)
    if not isinstance(inputs,dict):
        raise ValueError("Explicit reviewed direction inputs required")
    if previous is None:
        if context["packet"]["prior"] or set(inputs)!={"witnesses","motifs","previous_pressure","recent_modes"}:
            raise ValueError("Quality chain must begin at first turn")
        return prepare(context,turning_points=points,**inputs)
    if "quality" not in previous or set(inputs)!={"witnesses","motifs"}:
        raise ValueError("Quality continuation requires immediate prior quality approval")
    q=previous["quality"]
    return prepare_next(context,previous_context=previous_context(previous),
        previous_brief=q["brief"],previous_receipt=q["receipt"],
        turning_points=points,**inputs)


def validate_quality(bundle,*,base,previous):
    q=bundle["quality"]
    if not isinstance(q,dict) or set(q)!={"brief","receipt"}:
        raise ValueError("Exact saga quality brief and receipt required")
    context=export_context(bundle["candidate"],bundle["approval"],base=base)
    b=q["brief"]["packet"]
    inputs={k:b[k] for k in ("witnesses","motifs")}
    if previous is None:
        inputs.update(previous_pressure=b["previous_pressure"],recent_modes=b["recent_modes"])
    expected=build_brief(context,bundle["candidate"]["packet"]["world"],inputs,previous=previous)
    if expected!=q["brief"]:
        raise ValueError("Changed continuity brief or prior emotional pressure")
    result=readout(bundle["pair"],context,expected,q["receipt"])
    if q["receipt"]["packet"]["native_review"]!=bundle["narrative"]:
        raise ValueError("Quality receipt belongs to a different narrative")
    return result


def pending_context(store,request,inputs):
    row=Jobs(store).current()
    if not row or row["request_id"]!=request or row["stage"]!="narrative_review":
        raise Conflict("Exact job awaiting narrative review required")
    previous=store.native_previous()
    base=previous["pair"] if previous else None
    context=export_context(row["candidate"],row["approval"],base=base)
    brief=build_brief(context,row["candidate"]["packet"]["world"],inputs,previous=previous)
    return row,context,brief


def assess_pending(store,request,inputs,plan,*,model):
    row,context,brief=pending_context(store,request,inputs)
    if not isinstance(plan,dict) or not {"direction","continuity"}<=set(plan):
        raise ValueError("Exact direction and continuity plan required")
    mode=plan["direction"].get("mode") if isinstance(plan["direction"],dict) else None
    required={"direction","continuity"}|({"combat_performance"} if mode=="battle" else set())
    if set(plan)!=required:
        raise ValueError("Battle mode requires its V5 combat performance contract")
    proposal=propose_model_assessment(context,brief,row["draft"],model=model,scope="synthetic",**plan)
    # Detect cancellation, competing publication or replacement during inference.
    current,_,fresh=pending_context(store,request,inputs)
    if current!=row or fresh!=brief:
        raise Conflict("Pending narrative changed during review")
    return {"brief":brief,"proposal":proposal}


def bound_judgment(row,brief,submission):
    """Do not apply a stale assessment to newly generated prose."""
    if (not isinstance(submission,dict) or set(submission)!={"brief_hash","draft_hash","judgment"}
        or submission["brief_hash"]!=brief["hash"]
        or submission["draft_hash"]!=digest(row["draft"])
        or not isinstance(submission["judgment"],dict)):
        raise ValueError("Trusted judgment must bind exact brief and draft")
    return submission["judgment"]


def reviewed_pending(store,request,inputs,judgment):
    row,context,brief=pending_context(store,request,inputs)
    receipt=review(context,brief,row["draft"],**bound_judgment(row,brief,judgment))
    return {"brief":brief,"receipt":receipt}


async def publish_reviewed(store,request,inputs,judgment,*,scene_factory):
    """Trusted local caller supplies explicit semantic judgments, not model proposal."""
    from integrations.adventure_turn_review import archive_candidate
    from integrations.adventure_talemate_checkpoint import restore_native_session,next_segment
    from local_web.native_review import fixture_reference
    from talemate.character import Character
    row,context,brief=pending_context(store,request,inputs)
    receipt=review(context,brief,row["draft"],**bound_judgment(row,brief,judgment))
    if receipt.get("status")=="rejected":
        return {"status":"rejected","failed":receipt["failed"],"canonical":False}
    base=store.native_base()
    turn=row["approval"]["packet"]["turn"]
    scene=scene_factory()
    viewer=turn["packet"]["viewer"]
    _,rollover=next_segment(base)
    if base is None or rollover:
        scene.knowledge_eligibility="perception"
        scene.name="Quality-gated web rehearsal"
        scene.project_name="quality_web_rehearsal"
        scene.character_data={viewer:Character(name=viewer,is_player=True)}
    else:
        await restore_native_session(base,scene=scene,scope="synthetic")
    pair=archive_candidate(scene,row["candidate"],row["approval"],base=base,scope="synthetic")
    bundle={"candidate":row["candidate"],"approval":row["approval"],"pair":pair,
        "narrative":receipt["packet"]["native_review"],"reference":fixture_reference(turn),
        "quality":{"brief":brief,"receipt":receipt}}
    return store.native_publish(request,bundle)


def main():
    import argparse
    import asyncio
    import json
    import os
    from pathlib import Path
    from local_web.store import Store
    from local_web.jobs import sealed
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--request",required=True)
    p.add_argument("--inputs",type=Path,required=True)
    sub=p.add_subparsers(dest="command",required=True)
    prep=sub.add_parser("prepare");prep.add_argument("--out",type=Path,required=True)
    critic=sub.add_parser("critic");critic.add_argument("--plan",type=Path,required=True)
    critic.add_argument("--model",required=True);critic.add_argument("--out",type=Path,required=True)
    pub=sub.add_parser("publish");pub.add_argument("--judgment",type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    paths=[a.data,a.inputs]+[getattr(a,k) for k in ("out","plan","judgment") if hasattr(a,k)]
    if any(v.resolve().is_relative_to(root) for v in paths):p.error("Use private paths outside checkout")
    if not (a.data/"chat.sqlite3").is_file():p.error("Existing rehearsal database required")
    if hasattr(a,"out") and a.out.exists():p.error("Use new output path")
    def load(path):
        if path.stat().st_size>64*1024*1024:raise ValueError("Private input exceeds limit")
        return json.loads(path.read_text(encoding="utf-8-sig"))
    store=Store(a.data/"chat.sqlite3");inputs=load(a.inputs)
    if a.command=="prepare":
        row,context,brief=pending_context(store,a.request,inputs)
        result={"context":context,"brief":brief,"draft":row["draft"],"brief_hash":brief["hash"],"draft_hash":digest(row["draft"])}
    elif a.command=="critic":
        from integrations.concordia_local import installed_profile,local_endpoint,_tag
        from concordia.contrib.language_models.ollama.ollama_model import OllamaLanguageModel
        import ollama
        profile=installed_profile(a.model,a.model)
        model=OllamaLanguageModel(_tag(a.model),system_message=
            "Act as a critical editor. Return only the requested JSON, not prose.")
        model._client=ollama.Client(host=local_endpoint(),timeout=180)
        result=assess_pending(store,a.request,inputs,load(a.plan),model=model)
        if installed_profile(a.model,a.model)!=profile:raise ValueError("Critic artifact changed")
    else:
        from talemate.tale_mate import Scene
        result=asyncio.run(publish_reviewed(store,a.request,inputs,load(a.judgment),scene_factory=Scene))
        print(json.dumps(result,ensure_ascii=False));return
    raw=sealed(result).encode("utf-8")
    a.out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"wb") as file:file.write(raw)
    print("Private quality review artifact saved; no publication.")


if __name__=="__main__":
    main()
