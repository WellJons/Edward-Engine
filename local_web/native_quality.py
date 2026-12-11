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
    if not isinstance(plan,dict) or set(plan)!={"direction","continuity"}:
        raise ValueError("Exact direction and continuity plan required")
    proposal=propose_model_assessment(context,brief,row["draft"],model=model,scope="synthetic",**plan)
    # Detect cancellation, competing publication or replacement during inference.
    current,_,fresh=pending_context(store,request,inputs)
    if current!=row or fresh!=brief:
        raise Conflict("Pending narrative changed during review")
    return {"brief":brief,"proposal":proposal}


def reviewed_pending(store,request,inputs,judgment):
    row,context,brief=pending_context(store,request,inputs)
    receipt=review(context,brief,row["draft"],**judgment)
    return {"brief":brief,"receipt":receipt}
