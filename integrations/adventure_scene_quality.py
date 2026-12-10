"""Native Talemate publication gate using the existing direction/continuity rules.

Director-private input. Human/trusted semantic reviewer supplies judgments;
hashes and excerpts bind those judgments, not prove literary quality or
independence. No world mutation, extra simulation, or live canon enablement.
"""
from __future__ import annotations

import copy
from core.turns import digest
from core.direction import director_brief,validate_direction
from core.continuity import continuity_brief,validate_continuity
from integrations.adventure_narrative_context import checked_context
from integrations.adventure_talemate_scene import review_draft,approved_readout
from integrations.adventure_talemate_checkpoint import validate_session

CRITERIA={
    "agency":"No new voluntary protagonist action, promise, thought or decision.",
    "knowledge":"Only personally available knowledge; rumors remain claims.",
    "identity":"Established speech mode, voice, behavior and relationships remain distinct.",
    "character_discovery":"Reveal new characters by observable conduct, voice, actions and earned introductions; never expose private traits, goals, hidden power or dossier.",
    "felt_danger":"Serious danger has grounded visible stakes, uncertainty, tactics and consequences; no automatic victory, random nerf, prescribed fear or invented harm.",
    "emotional_debt":"Earned history changes individual reactions; no premature debrief.",
    "event_weight":"Revelations, loss, battles and miracles receive earned scale and consequences.",
    "initiative":"NPCs and institutions have own goals and initiative, not an obedient chorus.",
    "variety":"No repeated quest loop or forced unrelated twist; quiet scenes can be earned.",
    "payoff":"Previously earned motifs and obligations are used when relevant, never invented.",
    "immersion":"Immediate sensory scene and dialogue, not a recap, checklist or abstract exposition.",
    "endpoint":"Stop at a genuine meaningful choice or earned pause, not an arbitrary prompt.",
    "causality":"No invented physical outcome, death, ability, source fact or timeline change.",
}

def _text(x,n=1,m=4000):
    return isinstance(x,str) and n<=len(x.strip())<=m

def _seal(p):
    p=copy.deepcopy(p)
    return {"packet":p,"hash":digest(p)}

def turning_points_from_world(context,world):
    """Select exact private perception receipts for the current visible events.

    Not a narrator input. Never infer that all local NPCs witnessed an event.
    Recompute against the final native save at publication.
    """
    import json
    from integrations.adventure_talemate_checkpoint import native_journal
    from integrations.adventure_talemate_scene import _entry
    from integrations.adventure_emotions import SALIENT_KINDS
    c=checked_context(context)
    turn=c["turn"]["packet"]
    p,log=native_journal(world)
    if p["player"]!=turn["viewer"] or p["minute"]!=turn["minute"]:
        raise ValueError("Turning-point world and scene boundary mismatch")
    sources={e["id"]:e for e in turn["consequences"]}
    actual={e["id"]:e for e in log}
    if any(i not in actual or _entry(actual[i])!=e for i,e in sources.items()):
        raise ValueError("Turning-point scene source absent from native world")
    selected=[]
    seen=set()
    for e in log:
        if e["kind"]!="salience_review":
            continue
        r=json.loads(e["text"])
        if r["source_id"] not in sources:
            continue
        source=sources[r["source_id"]]
        key=(r["source_id"],r["viewer"])
        if (set(r)!={"viewer","source_id","source_hash","kind","evidence"}
            or r["viewer"]!=e["actor"] or r["source_hash"]!=digest(source)
            or r["kind"] not in SALIENT_KINDS or e["id"]<=r["source_id"]
            or e["location_id"]!=source["location_id"] or e["tick"]!=source["tick"]
            or e["clock"]!=source["clock"] or key in seen):
            raise ValueError("Invalid native turning-point receipt")
        seen.add(key)
        selected.append({k:r[k] for k in ("viewer","source_id","source_hash","kind")}
                        |{"receipt_id":e["id"],"receipt_hash":digest(_entry(e))})
    return selected


def prepare(context,*,witnesses,motifs,previous_pressure,recent_modes,turning_points=None):
    """Reuse the existing dramatic contracts on actual approved native sources.

    Witness knowledge and prior-source applicability must be reviewed by the
    caller; a viewer's prior observation alone does not establish NPC knowledge.
    Only retained approved native viewer sources can be referenced here.
    Unseen canonical backstory requires a future reviewed source import.
    """
    c=checked_context(context)
    p=c["turn"]["packet"]
    earlier={str(e["id"]):e for t in c["prior"] for e in
             [t["packet"]["action"],*t["packet"]["consequences"]]}
    events=p["consequences"]
    if not isinstance(witnesses,list) or len(witnesses)>32 or not isinstance(motifs,list) or len(motifs)>32:
        raise ValueError("Explicit bounded witness and motif inputs required")
    normalized=[]
    for w in witnesses:
        if (not isinstance(w,dict) or set(w)!={"actor","known_events","presence_memory",
            "emotional_state","personal_scenes","communication","voice"}
            or w["communication"] not in ("speech","nonverbal","mixed")
            or not _text(w["voice"],3,2000)
            or not isinstance(w["presence_memory"],list)
            or any(not isinstance(m,dict) or not isinstance(m.get("source_id"),str)
                   or m["source_id"] not in earlier for m in w["presence_memory"])
            or not isinstance(w["personal_scenes"],list)
            or any(not isinstance(i,str) or i not in earlier for i in w["personal_scenes"])):
            raise ValueError("Witness continuity requires actual retained sources and communication profile")
        normalized.append({k:v for k,v in w.items() if k not in ("communication","voice")})
    if turning_points is None:
        turning_points=[]
    if not isinstance(turning_points,list) or len(turning_points)>128:
        raise ValueError("Expected bounded reviewed turning points")
    known={w["actor"]:w["known_events"] for w in normalized}
    indexed={e["id"]:e for e in events}
    seen_points=set()
    for r in turning_points:
        if (not isinstance(r,dict) or set(r)!={"viewer","source_id","source_hash","kind","receipt_id","receipt_hash"}
            or type(r["source_id"]) is not int or r["source_id"] not in indexed
            or r["source_hash"]!=digest(indexed[r["source_id"]])
            or r["kind"] not in ("extraordinary","danger","loss","revelation","relationship")
            or type(r["receipt_id"]) is not int or r["receipt_id"]<=r["source_id"]
            or not isinstance(r["receipt_hash"],str) or len(r["receipt_hash"])!=64
            or r["viewer"] not in known or r["source_id"] not in known[r["viewer"]]
            or (r["viewer"],r["source_id"]) in seen_points):
            raise ValueError("Confirmed turning-point witness omitted or source changed")
        seen_points.add((r["viewer"],r["source_id"]))
    expected_speakers={e["actor"] for e in events if e["kind"]=="npc_resolution"}
    if not expected_speakers <= {w["actor"] for w in normalized}:
        raise ValueError("Visible native NPC speaker omitted from witness review")
    for m in motifs:
        if (not isinstance(m,dict) or set(m)!={"id","setup_event","payoff_event"}
            or type(m["setup_event"]) is not int or str(m["setup_event"]) not in earlier):
            raise ValueError("Motif setup absent from retained approved history")
    direction=director_brief({"id":p["run_id"],"revision":p["revision"],"events":events,
                              "earned_motifs":motifs},recent_modes,p["viewer"])
    continuity=continuity_brief(p["run_id"],p["revision"],p["viewer"],events,normalized,
                               previous_pressure,motifs)
    return _seal({"scope":"director_only","context_hash":context["hash"],
        "turn_hash":c["turn"]["hash"],"witnesses":witnesses,"motifs":motifs,
        "previous_pressure":previous_pressure,"recent_modes":recent_modes,
        "direction":direction,"continuity":continuity,"turning_points":turning_points})

def _check_brief(context,brief):
    if not isinstance(brief,dict) or set(brief)!={"packet","hash"}:
        raise ValueError("Missing director brief")
    b=brief["packet"]
    if prepare(context,witnesses=b["witnesses"],motifs=b["motifs"],
        previous_pressure=b["previous_pressure"],recent_modes=b["recent_modes"],
        turning_points=b["turning_points"])!=brief:
        raise ValueError("Changed director brief or source context")
    return b

def review(context,brief,draft,*,direction,continuity,assessment,witness_performance,reviewer):
    """Return a rejection (no publication) or a sealed quality approval.

    A failed criterion must result in revision of draft or native candidate,
    not selection of a different hash or deletion of a witness obligation.
    The reviewer is a trusted caller, not an authenticated independent LLM.
    """
    b=_check_brief(context,brief)
    c=checked_context(context)
    if not _text(reviewer,3,2000):
        raise ValueError("Explicit reviewer attestation required")
    if not isinstance(draft,dict) or draft.get("history_hash")!=digest(c["prior"]):
        raise ValueError("Draft missing exact reviewed history binding")
    native=review_draft(c["turn"],draft,reviewed_hash=digest(draft),
        evidence=reviewer,scope="synthetic")
    blocks={x["id"]:x["text"] for x in draft["blocks"]}
    def excerpt(ref):
        if (not isinstance(ref,dict) or set(ref)!={"id","excerpt"} or type(ref["id"]) is not int
            or ref["id"] not in blocks or not _text(ref["excerpt"],4,1000)
            or ref["excerpt"] not in blocks[ref["id"]]):
            raise ValueError("Assessment must cite exact draft evidence")
    if not isinstance(assessment,dict) or set(assessment)!=set(CRITERIA):
        raise ValueError("Every saga quality criterion requires an explicit judgment")
    failed=[]
    for k,item in assessment.items():
        if (not isinstance(item,dict) or set(item)!={"verdict","reason","evidence"}
            or item["verdict"] not in ("pass","fail") or not _text(item["reason"],15,2000)
            or not isinstance(item["evidence"],list) or not 1<=len(item["evidence"])<=8):
            raise ValueError("Invalid quality assessment")
        for ref in item["evidence"]: excerpt(ref)
        if item["verdict"]=="fail": failed.append(k)
    if not isinstance(witness_performance,list):
        raise ValueError("Missing individual witness review")
    profiles={w["actor"]:w for w in b["witnesses"]}
    seen=set()
    refs=set()
    for w in witness_performance:
        if (not isinstance(w,dict) or set(w)!={"actor","channel","evidence","lasting_effect"}
            or w["actor"] not in profiles or w["actor"] in seen
            or w["channel"] not in ("speech","nonverbal","mixed")
            or not _text(w["lasting_effect"],15,2000)):
            raise ValueError("Invalid individual witness performance")
        seen.add(w["actor"])
        excerpt(w["evidence"])
        q=w["evidence"]["excerpt"].strip()
        if q in refs:
            raise ValueError("Generic reused witness performance")
        refs.add(q)
        mode=profiles[w["actor"]]["communication"]
        if mode!="mixed" and w["channel"] not in (mode,"nonverbal"):
            failed.append("identity")
    if seen!=set(profiles):
        raise ValueError("Omitted witness performance")
    if failed:
        return {"status":"rejected","failed":sorted(set(failed)),"draft_hash":digest(draft),
                "brief_hash":brief["hash"],"world_changed":False}
    directed=validate_direction(direction,b["direction"])
    prose="\n".join(x["text"] for x in draft["blocks"])
    performed=validate_continuity(continuity,b["continuity"],prose)
    if direction["mode"]!=continuity["hook"]["mode"]:
        raise ValueError("Direction and causal hook disagree")
    return _seal({"status":"quality_approved","brief_hash":brief["hash"],
        "native_review":native,"direction":direction,"continuity":continuity,
        "assessment":assessment,"witness_performance":witness_performance,
        "reviewer":reviewer,"performance":performed,"direction_result":directed})

def readout(pair,context,brief,receipt):
    """Saga-facing path; legacy diagnostic receipt alone cannot publish here."""
    saved=validate_session(pair)
    c=checked_context(context)
    if saved["turns"]!=[*c["prior"],c["turn"]]:
        raise ValueError("Saga context does not match approved native session")
    b=_check_brief(context,brief)
    if b["turning_points"]!=turning_points_from_world(context,saved["world"]):
        raise ValueError("Omitted or changed actual turning-point witnesses")
    if (not isinstance(receipt,dict) or set(receipt)!={"packet","hash"}
        or digest(receipt["packet"])!=receipt["hash"]):
        raise ValueError("Saga quality approval required")
    r=receipt["packet"]
    if r.get("status")!="quality_approved":
        raise ValueError("Saga quality approval required")
    native=r["native_review"]
    expected=review(context,brief,native["packet"]["draft"],
        direction=r["direction"],continuity=r["continuity"],assessment=r["assessment"],
        witness_performance=r["witness_performance"],reviewer=r["reviewer"])
    if expected!=receipt:
        raise ValueError("Changed saga quality approval")
    # Only existing viewer readout, never director-private review material.
    return approved_readout(pair,native)|{"quality_reviewed":True}


def prepare_next(context,*,previous_context,previous_brief,previous_receipt,witnesses,motifs,
                 turning_points=None):
    """Derive the next scene's pressure/modes from an exact prior approval.

    Previous emotional momentum must not be reset just because the next
    request runs in a fresh process. Relevant witnesses/motifs are selected
    from evidence for the new scene; not every old obligation is payable now.
    """
    now=checked_context(context)
    old=checked_context(previous_context)
    if now["prior"]!=[*old["prior"],old["turn"]]:
        raise ValueError("Previous quality review is not the immediate approved predecessor")
    if (not isinstance(previous_receipt,dict) or set(previous_receipt)!={"packet","hash"}
        or digest(previous_receipt["packet"])!=previous_receipt["hash"]
        or previous_receipt["packet"].get("status")!="quality_approved"):
        raise ValueError("Prior quality approval required")
    r=previous_receipt["packet"]
    expected=review(previous_context,previous_brief,r["native_review"]["packet"]["draft"],
        direction=r["direction"],continuity=r["continuity"],assessment=r["assessment"],
        witness_performance=r["witness_performance"],reviewer=r["reviewer"])
    if expected!=previous_receipt:
        raise ValueError("Changed prior quality approval")
    modes=[*previous_brief["packet"]["recent_modes"],r["direction"]["mode"]][-5:]
    return prepare(context,witnesses=witnesses,motifs=motifs,
        previous_pressure=r["continuity"]["exit_pressure"],recent_modes=modes,
        turning_points=turning_points)
