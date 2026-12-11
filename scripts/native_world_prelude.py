"""Bounded independently reviewed REMOTE native world step before the next Ed turn.

No duplicate sim, hidden Astra inputs or fake player "wait". Only existing
Concordia WARM remote initiative via adventure_agenda. A pending world
proposal NEVER changes the authoritative paired HEAD; if the next real
human action is approved, this exact reviewed original world becomes its
pre-action base and is committed together with it.

Stage and review use separate commands. This is synthetic/fixture-only.
Local visible autonomous events require a separately reviewed player-view
archive, so this initial seam deliberately supports ONLY remote steps.
"""
from __future__ import annotations

import copy
from pathlib import Path

from core import native_session_store as store
from core.turns import digest

KIND="remote_initiative"


def _file(root,req,kind):
    if kind not in ("world-candidate","world-approval","world-rejection"):
        raise ValueError("Invalid native world stage")
    return store._safe_root(root)/"pending"/(store.request_id(req)+"."+kind+".json")


def _read(root,req,kind):
    p=_file(root,req,kind)
    return store._read(p) if p.is_file() else None


def _head(root):
    head=store.current(root)
    if head is None:
        raise ValueError("Complete the first human player turn before remote world progression")
    return head


def _old_world(root):
    h=_head(root)
    return h,h["pair"]["packet"]["world"]


def _safe_brief(agenda):
    p=agenda["packet"]
    return {"scope":"synthetic","status":p["status"],"boundary":p["boundary"],
            "base_sha256":p["base"],"agenda_hash":agenda["hash"],
            "options":[{"id":x["id"],"kind":x["kind"]}
                       for x in p["options"] if x["kind"]==KIND],
            "publication_allowed":False}


def discover(root):
    """Private local CLI preview; no raw NPC knowledge or world leaked."""
    from integrations.adventure_agenda import discover as native_discover
    with store.locked(root) as directory:
        _,world=_old_world(directory)
        agenda=native_discover(world,boundary="continue_world",scope="synthetic")
        return _safe_brief(agenda)


def _candidate(raw,head,req):
    from integrations.adventure_turn_review import stage_autonomous,approve_autonomous
    from integrations.adventure_talemate_checkpoint import native_journal,match_journal_extension
    if (not isinstance(raw,dict)
        or set(raw)!={"schema","scope","request","base_commit","choice",
                      "agenda_hash","proposal","sha256"}
        or raw["schema"]!=1 or raw["scope"]!="synthetic"
        or raw["request"]!=req or raw["base_commit"]!=head["commit"]
        or digest({k:v for k,v in raw.items() if k!="sha256"})!=raw["sha256"]):
        raise ValueError("Changed or stale remote world candidate")
    proposal=raw["proposal"]
    if (not isinstance(proposal,dict) or set(proposal)!={"packet","hash"}
        or digest(proposal["packet"])!=proposal["hash"]):
        raise ValueError("Invalid original native stage envelope")
    p=proposal["packet"]
    if (p["kind"]!=KIND or p["choice"]!=raw["choice"]
        or p["base"]!=head["pair"]["packet"]["world"]["sha256"]
        or p["agenda_hash"]!=raw["agenda_hash"]
        or p["status"]!="candidate_needs_director_review"
        or p["publication_allowed"] is not False):
        raise ValueError("Native candidate detached from original agenda offer")
    result=p["result"]
    if not isinstance(result,dict) or set(result)!={"step","candidate"}:
        raise ValueError("Only native remote actor step may change this world")
    staged=result["candidate"]
    if (staged!=stage_autonomous(staged["packet"]["world"],
                                 base=head["pair"]["packet"]["world"],scope="synthetic")
        or staged["packet"]["entries"]):
        raise ValueError("Remote world change is stale or could be locally observed")
    # Require original uninterrupted remote journal; no Ed action invented.
    old,old_log=native_journal(head["pair"]["packet"]["world"])
    new,new_log=native_journal(staged["packet"]["world"])
    added=match_journal_extension(old_log,new_log)
    if any(e["kind"]=="player_action" for e in added):
        raise ValueError("Remote native world step cannot act as Ed")
    if result["step"].get("human_steps")!=0:
        raise ValueError("Remote NPC advanced the human player turn count")
    return staged


def _verify(root,req,*,required):
    head=_head(root)
    raw=_read(root,req,"world-candidate")
    approval=_read(root,req,"world-approval")
    rejection=_read(root,req,"world-rejection")
    if raw is None:
        if required or approval is not None or rejection is not None:
            raise ValueError("No matching remote world stage")
        return None
    staged=_candidate(raw,head,req)
    if rejection is not None:
        packet={"schema":1,"scope":"synthetic","request":req,
                "candidate_hash":raw["sha256"],"base_commit":head["commit"],
                "decision":"reject","evidence":rejection.get("evidence")}
        if (approval is not None or not isinstance(rejection,dict)
            or set(rejection)!=set(packet)|{"sha256"}
            or any(rejection.get(k)!=v for k,v in packet.items())
            or rejection.get("sha256")!=digest(packet)):
            raise ValueError("Changed or conflicting autonomous world rejection")
        if required:
            raise ValueError("Independently rejected remote step cannot be approved")
        return None
    if approval is None:
        # Never quietly ignore a previously staged autonomous event and
        # replay the next human turn against the earlier world. A pending
        # review must explicitly finish or be rejected by an operator.
        raise ValueError("Remote NPC world step awaits independent review")
    from integrations.adventure_turn_review import approve_autonomous
    a=approval
    if (not isinstance(a,dict)
        or set(a)!={"schema","scope","request","candidate_hash",
                    "base_commit","approval","sha256"}
        or a["schema"]!=1 or a["scope"]!="synthetic"
        or a["request"]!=req or a["candidate_hash"]!=raw["sha256"]
        or a["base_commit"]!=head["commit"]
        or digest({k:v for k,v in a.items() if k!="sha256"})!=a["sha256"]):
        raise ValueError("Tampered or stale autonomous world approval")
    ap=a["approval"]
    if (not isinstance(ap,dict) or set(ap)!={"packet","sha256"}
        or digest(ap["packet"])!=ap["sha256"]):
        raise ValueError("Invalid original autonomous review")
    decision=ap["packet"]
    expected=approve_autonomous(staged,base=head["pair"]["packet"]["world"],
        world_hash=staged["packet"]["world"]["sha256"],reviewed_hashes={},
        boundary="continue_world",evidence=decision["evidence"],scope="synthetic")
    if expected!=ap or decision["visible"]:
        raise ValueError("Remote stage review was forged or grants unseen knowledge")
    return {"base_commit":head["commit"],
            "candidate":raw,"approval":a,
            "world":copy.deepcopy(staged["packet"]["world"])}


def verified(root,req):
    """Optional reviewed remote step; first human turn has no prior world."""
    req=store.request_id(req)
    if store.current(root) is None:
        if (_read(root,req,"world-candidate") is not None
            or _read(root,req,"world-approval") is not None):
            raise ValueError("A remote initiative cannot precede the initial Ed turn")
        return None
    return _verify(root,req,required=False)


def stage(root,req,choice,*,reviewer):
    """Stage offered WARM actor decision; immutable and not published."""
    from integrations.adventure_agenda import discover as native_discover,stage as native_stage
    req=store.request_id(req)
    if not isinstance(choice,str) or len(choice)!=64 or any(c not in "0123456789abcdef" for c in choice):
        raise ValueError("Expected exact offered native option ID")
    if not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>256:
        raise ValueError("Independent reviewer identity required")
    with store.locked(root) as directory:
        head,world=_old_world(directory)
        if store.lookup(directory,req):
            raise ValueError("Request already committed")
        if store.read_pending(directory,req,"candidate") is not None:
            raise ValueError("Human turn already proposed for this request")
        if _read(directory,req,"world-rejection") is not None:
            raise ValueError("This remote request was already independently rejected")
        prior=_read(directory,req,"world-candidate")
        if prior is not None:
            if prior["choice"]!=choice:
                raise ValueError("Remote world stage already bound to another choice")
            selected=_candidate(prior,head,req)
            return {"scope":"synthetic","status":"needs_world_review","request":req,
                    "candidate_hash":prior["sha256"],
                    "world_sha256":selected["packet"]["world"]["sha256"],
                    "publication_allowed":False}
        agenda=native_discover(world,boundary="continue_world",scope="synthetic")
        offered=[x for x in agenda["packet"]["options"]
                 if x["id"]==choice and x["kind"]==KIND]
        if len(offered)!=1:
            raise ValueError("Only an explicitly offered remote NPC initiative can be staged")
        staged=native_stage(world,agenda,choice=choice,reviewer=reviewer,
                            scope="synthetic")
        raw={"schema":1,"scope":"synthetic","request":req,
             "base_commit":head["commit"],"choice":choice,
             "agenda_hash":agenda["hash"],"proposal":staged}
        raw["sha256"]=digest(raw)
        selected=_candidate(raw,head,req)
        store._atomic_json(_file(directory,req,"world-candidate"),raw,immutable=True)
        return {"scope":"synthetic","status":"needs_world_review","request":req,
                "candidate_hash":raw["sha256"],
                "world_sha256":selected["packet"]["world"]["sha256"],
                "publication_allowed":False}


def inspect(root,req):
    """Trusted local director-only evidence for ONE original staged NPC step.

    Event text may include remote secrets: never put this report in a
    user-facing readout or the SHARED Astra bridge. No world mutation.
    """
    from integrations.adventure_talemate_checkpoint import (
        native_journal,match_journal_extension)
    req=store.request_id(req)
    with store.locked(root) as directory:
        head,base=_old_world(directory)
        raw=_read(directory,req,"world-candidate")
        if raw is None:
            raise ValueError("No matching staged native world step")
        staged=_candidate(raw,head,req)
        world=staged["packet"]["world"]
        old,old_log=native_journal(base)
        new,new_log=native_journal(world)
        added=match_journal_extension(old_log,new_log)
        return {"scope":"synthetic","status":"private_world_review_only",
                "request":req,"candidate_hash":raw["sha256"],
                "world_sha256":world["sha256"],"actor":raw["proposal"][
                    "packet"]["result"]["step"]["actor"],
                "minute_before":old["minute"],"minute_after":new["minute"],
                "events":[{"id":e["id"],"kind":e["kind"],
                           "actor":e["actor"],"location_id":e.get("location_id"),
                           "text":e["text"]} for e in added],
                "source":"original_native_ledger","private":True,
                "publication_allowed":False}


def review(root,req,*,world_hash,evidence):
    """Independent reviewed remote world delta awaits next REAL player action."""
    from integrations.adventure_turn_review import approve_autonomous
    req=store.request_id(req)
    if (not isinstance(world_hash,str) or len(world_hash)!=64
        or any(c not in "0123456789abcdef" for c in world_hash)
        or not isinstance(evidence,str) or not 25<=len(evidence.strip())<=2000):
        raise ValueError("Exact reviewed world and independent evidence required")
    with store.locked(root) as directory:
        head,world=_old_world(directory)
        raw=_read(directory,req,"world-candidate")
        if raw is None:
            raise ValueError("Remote world stage must precede review")
        if _read(directory,req,"world-rejection") is not None:
            raise ValueError("Rejected remote world cannot be approved later")
        staged=_candidate(raw,head,req)
        if staged["packet"]["world"]["sha256"]!=world_hash:
            raise ValueError("Reviewed world differs from native remote candidate")
        approved=approve_autonomous(staged,base=world,world_hash=world_hash,
            reviewed_hashes={},boundary="continue_world",
            evidence=evidence,scope="synthetic")
        record={"schema":1,"scope":"synthetic","request":req,
                "candidate_hash":raw["sha256"],"base_commit":head["commit"],
                "approval":approved}
        record["sha256"]=digest(record)
        prior=_read(directory,req,"world-approval")
        if prior is not None and prior!=record:
            raise ValueError("Original remote world approval is immutable")
        if prior is None:
            store._atomic_json(_file(directory,req,"world-approval"),
                               record,immutable=True)
        _verify(directory,req,required=True)
        return {"scope":"synthetic","status":"reviewed_remote_world_ready",
                "request":req,"world_sha256":world_hash,
                "publication_allowed":False}

def reject(root,req,*,evidence):
    """Independently reject a staged NPC step; next real Ed action uses HEAD.

    Rejection is an immutable causally bound decision, not a deletion of
    historical evidence. No world mutation and no Astra notification.
    """
    req=store.request_id(req)
    if not isinstance(evidence,str) or not 25<=len(evidence.strip())<=2000:
        raise ValueError("Independent reason for rejecting the exact native result required")
    with store.locked(root) as directory:
        head,_=_old_world(directory)
        raw=_read(directory,req,"world-candidate")
        if raw is None:
            raise ValueError("No staged NPC step to reject")
        _candidate(raw,head,req)
        if _read(directory,req,"world-approval") is not None:
            raise ValueError("Cannot reject an already approved NPC step")
        packet={"schema":1,"scope":"synthetic","request":req,
                "candidate_hash":raw["sha256"],"base_commit":head["commit"],
                "decision":"reject","evidence":evidence}
        record={**packet,"sha256":digest(packet)}
        prior=_read(directory,req,"world-rejection")
        if prior is not None and prior!=record:
            raise ValueError("Cannot silently change an independently rejected NPC step")
        if prior is None:
            store._atomic_json(_file(directory,req,"world-rejection"),
                               record,immutable=True)
        if verified(directory,req) is not None:
            raise ValueError("Rejected remote step unexpectedly changes player world")
        return {"scope":"synthetic","status":"remote_world_rejected",
                "request":req,"candidate_hash":raw["sha256"],
                "publication_allowed":False}
