"""Opt-in synthetic play, not a human or independent semantic review.

Reuse native guard-validated foreground output, without another LLM call.
Local journal projection is a heuristic, not proven perception. This mode
must not import canon or downgrade a strict reviewed timeline.
"""
from core.turns import digest
from local_web.store import Conflict
from local_web.jobs import Jobs

EVIDENCE="Synthetic fast play: native structural validation and local foreground projection only; no human or independent semantic review."

def eligible(store):
    from local_web.source_direction import required
    with store.db() as c:
        if store._quality_required(c) or required(c) or c.execute("SELECT 1 FROM settings WHERE key='world_review_required' AND value='1'").fetchone():
            raise Conflict("Fast play cannot downgrade strict review")
        if c.execute("SELECT 1 FROM native_world_reviews LIMIT 1").fetchone():
            raise Conflict("Fast play cannot replace existing world review")
    previous=store.native_previous()
    if previous and ("quality" in previous or previous["approval"]["packet"]["evidence"]!=EVIDENCE):
        raise Conflict("Fast play requires its own synthetic timeline")

def select(candidate,base):
    from integrations.adventure_turn_review import validate_candidate,ledger,model_profile
    from integrations.adventure_talemate_scene import _entry
    p=validate_candidate(candidate,base)
    w,log=ledger(p["world"])
    if p["action"] is None or p.get("preparation") is not None or model_profile(w)["mode"]!="astra_shared_synthetic":
        raise ValueError("Fast play only supports explicit Astra synthetic player actions")
    action=_entry([e for e in log if e["kind"]=="player_action"][-1])
    selected={}
    has_scene=False
    for item in p["entries"]:
        e=item["entry"]
        if e["location_id"]!=action["location_id"] or e["id"]<=action["id"]:continue
        if e["kind"]=="scene_resolution" and e["actor"] in (w["player"],"GameMaster"):
            has_scene=True
        elif e["kind"]!="npc_resolution" or e["actor"] in (w["player"],"GameMaster"):
            continue
        selected[e["id"]]=item["hash"]
    if not has_scene:raise ValueError("No direct foreground result")
    return selected

def approve_pending(store,row):
    from integrations.adventure_turn_review import approve
    eligible(store)
    if row["stage"]!="world_review" or not (row["policy"] or {}).get("astra_world"):
        raise Conflict("Expected Astra synthetic world proposal")
    base=store.native_base()
    selected=select(row["candidate"],base)
    receipt=approve(row["candidate"],base=base,reviewed_hashes=selected,
        world_hash=row["candidate"]["packet"]["world"]["sha256"],evidence=EVIDENCE,scope="synthetic")
    Jobs(store).approve(row["request_id"],receipt)

def exact_draft(context):
    from integrations.adventure_narrative_context import checked_context
    from integrations.adventure_talemate_scene import action_text
    p=checked_context(context);t=p["turn"]["packet"]
    return {"scope":"synthetic","run_id":t["run_id"],"revision":t["revision"],
        "context_hash":p["turn"]["hash"],"player_action":action_text(t),
        "history_hash":digest(p["prior"]),
        "blocks":[{"id":e["id"],"kind":e["kind"],"text":e["text"],"verbatim":e["kind"]=="npc_resolution"} for e in t["consequences"]],
        "status":"needs_review","world_changed":False,"history_committed":False}
