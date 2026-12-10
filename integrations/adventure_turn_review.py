"""Synthetic stopped-turn approval, not another simulation or story engine.

The candidate is director-private. No consequence is approved by selection
of its journal kind alone. The trusted reviewer explicitly approves the
whole candidate world and individual viewer-visible source entries.
"""
from __future__ import annotations

import copy
import re
from integrations.adventure_checkpoint import validate,_digest
from integrations.adventure_talemate_checkpoint import (
    validate_session,_match_world,_match_session_world,archive_reviewed_source,
    append_reviewed_source,pair_session_checkpoint,
)
from integrations.adventure_talemate_scene import _entry,_KINDS,_reviewed_log_turn
from core.turns import digest

RUN="integration-test-native-session"


def ledger(checkpoint):
    p=validate(checkpoint)
    gm=p["native_adventure"]["game_masters"]
    found=[m["components"]["context_components"]["__world_ledger__"]
           for m in gm.values() if "__world_ledger__" in m["components"]["context_components"]]
    if len(found)!=1 or found[0]["clock_minutes"]!=p["minute"] or found[0]["player_name"]!=p["player"]:
        raise ValueError("Invalid native world boundary")
    return p,found[0]["narrative_log"]


def _seal(p):
    p=copy.deepcopy(p)
    return {"packet":p,"sha256":_digest(p)}


def model_profile(world_packet):
    mode=world_packet.get("diagnostic_model_mode","fixture")
    p=world_packet.get("diagnostic_model_profile")
    if mode=="fixture" and (p is None or p=={"mode":"fixture"}):
        return {"mode":"fixture"}
    if (mode!="local_ollama" or not isinstance(p,dict)
        or set(p)!={"mode","endpoint","model","model_digest","embedding_model","embedding_digest"}
        or p["mode"]!=mode
        or any(not isinstance(p[k],str) or not p[k] for k in p)
        or not re.fullmatch(r"https?://(?:localhost|127\.0\.0\.1|\[::1\]):[0-9]{1,5}",p["endpoint"])
        or any(not re.fullmatch(r"[a-f0-9]{64}",p[k]) for k in ("model_digest","embedding_digest"))):
        raise ValueError("Missing or invalid saved model profile; explicit migration required")
    return p


def stage(world,*,base,action,scope):
    if scope!="synthetic" or not isinstance(action,str) or not action.strip() or len(action)>16000:
        raise ValueError("Expected explicit synthetic human action")
    previous=validate_session(base) if base is not None else None
    p,log=ledger(world)
    profile=model_profile(p)
    actions=[_entry(e) for e in log if e["kind"]=="player_action"]
    history=[t["packet"]["action"] for t in previous["turns"]] if previous else []
    if (len(actions)!=len(history)+1 or actions[:-1]!=history
        or actions[-1]["text"]!=action or actions[-1]["actor"]!=p["player"]
        or len(actions)>8):
        raise ValueError("Candidate must contain exactly one new chosen human action")
    if previous:
        old,old_log=ledger(previous["world"])
        if (p["player"]!=old["player"] or p["minute"]<old["minute"] or log[:len(old_log)]!=old_log
            or profile!=model_profile(old)):
            raise ValueError("Candidate changed approved world journal")
    latest=actions[-1]
    choices=[_entry(e) for e in log if e["id"]>latest["id"] and e["kind"] in _KINDS]
    if not choices or len(choices)>32:
        raise ValueError("No bounded candidate consequences to review")
    return _seal({"scope":scope,"base":base["sha256"] if base else None,
        "revision":len(actions),"world":world,"action":action,
        "entries":[{"entry":e,"hash":digest(e)} for e in choices]})


def validate_candidate(candidate,base):
    if (not isinstance(candidate,dict) or set(candidate)!={"packet","sha256"}
        or _digest(candidate["packet"])!=candidate["sha256"]):
        raise ValueError("Candidate integrity mismatch")
    p=candidate["packet"]
    expected=stage(p["world"],base=base,action=p["action"],scope=p["scope"])
    if expected!=candidate:
        raise ValueError("Candidate does not match approved base or native journal")
    return p


def approve(candidate,*,base,reviewed_hashes,world_hash,evidence,scope):
    """Trusted director review; explicit entire world plus selected visible entries.

    The hash proves exact reviewed bytes, not semantic correctness. No claim
    that choosing entries makes every hidden world delta valid.
    """
    if scope!="synthetic" or not isinstance(evidence,str) or not evidence.strip() or len(evidence)>2000:
        raise ValueError("Explicit synthetic review evidence required")
    p=validate_candidate(candidate,base)
    if world_hash!=p["world"]["sha256"]:
        raise ValueError("Entire candidate world must be explicitly reviewed")
    w,log=ledger(p["world"])
    a=[e for e in log if e["kind"]=="player_action"][-1]
    turn=_reviewed_log_turn(log,viewer=w["player"],minute=w["minute"],
        revision=p["revision"],run_id=RUN,action_id=a["id"],
        reviewed_hashes=reviewed_hashes,scope=scope)
    _match_world(p["world"],turn)
    previous=validate_session(base)["turns"] if base else []
    _match_session_world(p["world"],[*previous,turn])
    return _seal({"scope":scope,"candidate":candidate["sha256"],
                  "world":world_hash,"base":p["base"],"turn":turn,"evidence":evidence})


def validate_approval(candidate,approval,base):
    if (not isinstance(approval,dict) or set(approval)!={"packet","sha256"}
        or _digest(approval["packet"])!=approval["sha256"]):
        raise ValueError("Approval integrity mismatch")
    r=approval["packet"]
    selected={e["id"]:digest(e) for e in r["turn"]["packet"]["consequences"]}
    if approve(candidate,base=base,reviewed_hashes=selected,world_hash=r["world"],
               evidence=r["evidence"],scope=r["scope"])!=approval:
        raise ValueError("Approval belongs to a different candidate")
    return r


def archive_candidate(scene,candidate,approval,*,base,scope):
    """Caller supplies an isolated fresh/restored native Talemate scene.

    Result is a new pair; neither old pair nor candidate is modified.
    Failed scene mutations must be discarded by caller.
    """
    if scope!="synthetic":
        raise ValueError("Canonical archive not approved")
    r=validate_approval(candidate,approval,base)
    w=candidate["packet"]["world"]
    previous=validate_session(base)["turns"] if base else []
    if previous:
        if [m.id for m in scene.history]!=[m["id"] for m in base["packet"]["native_scene"]["history"]]:
            raise ValueError("Restored scene message identities differ from approved base")
        append_reviewed_source(scene,previous,r["turn"],world_checkpoint=w,scope=scope)
    else:
        archive_reviewed_source(scene,r["turn"],scope=scope)
    return pair_session_checkpoint(w,[*previous,r["turn"]],scene,scope=scope)
