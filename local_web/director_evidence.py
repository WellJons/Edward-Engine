"""Read-only evidence inventory for native rehearsal director planning.

Uses original approved turns, individual native salience receipts, and prior
quality receipts. No co-location inference, invented emotional change, new
NPC memory or canonical mutation. Director-only, never sent to Astra.
"""
import json
from core.turns import digest
from integrations.adventure_narrative_context import checked_context
from integrations.adventure_talemate_checkpoint import native_journal,validate_session
from integrations.adventure_talemate_scene import _entry
from integrations.adventure_scene_quality import turning_points_from_world
from integrations.adventure_emotions import SALIENT_KINDS
from integrations.adventure_turn_review import _native_ledger


def inventory(context,world,history):
    c=checked_context(context)
    turn=c["turn"]["packet"]
    current={e["id"]:e for e in turn["consequences"]}
    prior={e["id"]:e for t in c["prior"] for e in
           [t["packet"]["action"],*t["packet"]["consequences"]]}
    p,log=native_journal(world)
    points=turning_points_from_world(context,world)
    if len(history)!=len(c["prior"]):
        raise ValueError("Exact prior quality history required")
    old_profiles={};old_performance={};old_motifs={};old_points={}
    for i,bundle in enumerate(history):
        saved=validate_session(bundle["pair"])
        if saved["turns"]!=c["prior"][:i+1] or "quality" not in bundle:
            raise ValueError("Prior quality history differs")
        q=bundle["quality"];b=q["brief"]["packet"];r=q["receipt"]["packet"]
        if (digest(b)!=q["brief"]["hash"] or digest(r)!=q["receipt"]["hash"]
            or r["status"]!="quality_approved" or r["brief_hash"]!=q["brief"]["hash"]
            or b["turn_hash"]!=c["prior"][i]["hash"]):
            raise ValueError("Invalid archived quality evidence")
        for w in b["witnesses"]:
            old_profiles[w["actor"]]=w
        for w in r["witness_performance"]:
            old_performance[w["actor"]]=w
        for m in b["motifs"]:
            old_motifs[m["id"]]=m
        for point in b["turning_points"]:
            old_points[(point["viewer"],point["source_id"])]=point
    # Current witnesses must have a personal receipt or be the actor of a
    # reviewed NPC resolution. Being in the same room proves nothing.
    known={}
    for e in current.values():
        if e["kind"]=="npc_resolution" and e["actor"]!=turn["viewer"]:
            known.setdefault(e["actor"],set()).add(e["id"])
    for r in points:
        if r["viewer"]==turn["viewer"]:raise ValueError("Unexpected player witness receipt")
        known.setdefault(r["viewer"],set()).add(r["source_id"])
    # Recover prior personal receipts from retained journal and earlier
    # approved brief, not from another person's account or location.
    for e in log:
        if e["kind"]!="salience_review":continue
        r=json.loads(e["text"])
        source=prior.get(r["source_id"])
        if source is None or r["viewer"] not in known:continue
        if (set(r)!={"viewer","source_id","source_hash","kind","evidence"}
            or r["viewer"]!=e["actor"] or r["source_hash"]!=digest(source)
            or r["kind"] not in SALIENT_KINDS or e["id"]<=source["id"]
            or any(e[k]!=source[k] for k in ("location_id","clock","tick"))):
            raise ValueError("Invalid historical personal perception")
        point={k:r[k] for k in ("viewer","source_id","source_hash","kind")}
        point.update(receipt_id=e["id"],receipt_hash=digest(_entry(e)))
        key=(r["viewer"],r["source_id"])
        if key in old_points and old_points[key]!=point:
            raise ValueError("Historical perception receipt changed")
        old_points[key]=point
    actors=[]
    records=_native_ledger(p)["npcs"]
    for actor,ids in sorted(known.items()):
        rec=records.get(actor)
        if not isinstance(rec,dict) or rec.get("name")!=actor:
            raise ValueError("Witness lacks actual native identity")
        profile=old_profiles.get(actor)
        personal={i for i,e in prior.items() if e["kind"]=="npc_resolution" and e["actor"]==actor}
        personal.update(i for a,i in old_points if a==actor)
        if profile:
            personal.update(int(i) for i in profile["personal_scenes"])
            personal.update(int(m["source_id"]) for m in profile["presence_memory"])
        if not personal<=set(prior):raise ValueError("Prior witness source absent")
        actors.append({"actor":actor,"known_events":sorted(ids),
            "prior_personal_sources":[prior[i] for i in sorted(personal)],
            "prior_turning_points":[v for (a,i),v in sorted(old_points.items()) if a==actor],
            "prior_profile":profile,"prior_performance":old_performance.get(actor),
            "native_identity":{k:rec[k] for k in ("name","traits","role_summary") if k in rec}})
    packet={"scope":"director_only","context_hash":context["hash"],"world_hash":world["sha256"],
        "current":list(current.values()),"prior_sources":list(prior.values()),
        "witnesses":actors,"turning_points":points,"previous_motifs":list(old_motifs.values()),
        "requires_semantic_selection":True}
    return {"packet":packet,"hash":digest(packet)}


def validate_inputs(inputs,evidence):
    """Reject invented perception references; relevance still needs review."""
    if digest(evidence["packet"])!=evidence["hash"]:raise ValueError("Changed evidence inventory")
    p=evidence["packet"];actors={a["actor"]:a for a in p["witnesses"]}
    rows=inputs["witnesses"]
    if {w["actor"] for w in rows}!=set(actors) or len(rows)!=len(actors):
        raise ValueError("Confirmed witness omitted or invented")
    for w in rows:
        a=actors[w["actor"]]
        if set(w["known_events"])!=set(a["known_events"]):
            raise ValueError("Witness current knowledge differs from evidence")
        allowed={str(e["id"]) for e in a["prior_personal_sources"]}
        if not set(w["personal_scenes"])<=allowed or any(m["source_id"] not in allowed for m in w["presence_memory"]):
            raise ValueError("Unconfirmed prior personal perception")
        old=a["prior_profile"]
        if old:
            # Persistent memories cannot disappear simply because a model
            # omitted them. Changes require a future explicit reviewed update.
            if any(m not in w["presence_memory"] for m in old["presence_memory"]):
                raise ValueError("Persistent witness memory omitted or changed")
    return inputs
