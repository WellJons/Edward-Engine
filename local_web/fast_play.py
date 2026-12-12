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

def story_predecessor(previous):
    """One explicit world-only continuation in an existing synthetic story."""
    from integrations.adventure_talemate_checkpoint import validate_session
    from integrations.adventure_turn_review import model_profile
    if not previous or "quality" in previous or previous["approval"]["packet"]["evidence"]!=EVIDENCE:
        raise Conflict("Автономное продолжение требует тестовой истории Astra")
    p=validate_session(previous["pair"])
    if model_profile(p["world"]["packet"])["mode"]!="astra_shared_synthetic":
        raise Conflict("Автономное продолжение требует мира Astra")
    from integrations.adventure_story_combat import pending_counter
    if pending_counter(p["world"]["packet"]) or p["turns"][-1]["packet"].get("boundary")=="player_decision":
        raise Conflict("Сейчас требуется решение Эда")
    return p


def select(candidate,base,*,world_only=False):
    from integrations.adventure_turn_review import validate_candidate,ledger,model_profile
    from integrations.adventure_talemate_scene import _entry
    p=validate_candidate(candidate,base)
    w,log=ledger(p["world"])
    if p.get("preparation") is not None or model_profile(w)["mode"]!="astra_shared_synthetic":
        raise ValueError("Fast play only supports Astra synthetic world")
    if p["action"] is None:
        if not world_only or base is None:raise ValueError("Explicit synthetic world command required")
        # stage_world_turn has already restricted these entries to current
        # local autonomous events and verified no human action/state change.
        # Only native NPC resolutions are selected here.
        chosen={x["entry"]["id"]:x["hash"] for x in p["entries"]
                if x["entry"]["kind"]=="npc_resolution" and x["entry"]["actor"]!=w["player"]}
        if not chosen:raise ValueError("No visible local NPC result")
        return chosen
    if world_only:raise ValueError("World command must not invent human input")
    action=_entry([e for e in log if e["kind"]=="player_action"][-1])
    selected={}
    has_scene=False
    destination=None
    # Arrival is accepted only with the explicit player-selected open leg
    # from the saved predecessor and actual native arrival/time evidence.
    if base is not None:
        from local_web.story_routes import resolve
        from integrations.adventure_turn_review import _native_ledger
        route=resolve(base,p["action"])
        if route is not None:
            dest=route["id"]
            current=_native_ledger(w)["player_location_id"]
            arrivals=[x["entry"] for x in p["entries"]
                      if x["entry"]["kind"]=="arrival" and x["entry"]["actor"]=="New Location"]
            if current!=action["location_id"]:
                if (current!=dest or len(arrivals)!=1 or arrivals[0]["location_id"]!=dest
                    or w["minute"]-base["packet"]["world"]["packet"]["minute"]<route["minutes"]):
                    raise ValueError("Arrival differs from approved route")
                destination=dest
            elif arrivals:
                raise ValueError("Arrival without actual movement")
    for item in p["entries"]:
        e=item["entry"]
        if e["id"]<=action["id"] or e["location_id"] not in (action["location_id"],destination):continue
        if destination is not None and e["kind"]=="arrival" and e["actor"]=="New Location" and e["location_id"]==destination:
            has_scene=True
        elif e["kind"]=="scene_resolution" and e["actor"] in (w["player"],"GameMaster"):
            has_scene=True
        elif e["kind"]!="npc_resolution" or e["actor"] in (w["player"],"GameMaster") or (destination is not None and e["location_id"]!=destination):
            continue
        selected[e["id"]]=item["hash"]
    if not has_scene:
        # Upstream FastSceneResolver deliberately omits its scene_resolution
        # on pure conversational actions with no physical delta. Preserve the
        # actual local NPC answer rather than invent a GM paragraph or stop
        # on world_review. Do not mask an existing but nonlocal GM result.
        has_gm_result=any(x["entry"]["kind"]=="scene_resolution" for x in p["entries"])
        if has_gm_result or not selected:
            raise ValueError("No direct foreground result")
    return selected

def approve_pending(store,row):
    from integrations.adventure_turn_review import approve
    eligible(store)
    if row["stage"]!="world_review" or not (row["policy"] or {}).get("astra_world"):
        raise Conflict("Expected Astra synthetic world proposal")
    base=store.native_base()
    world_only=row.get("command")=="continue_world"
    if world_only:
        if not row["policy"].get("astra_story_play"):raise Conflict("Story play required")
        story_predecessor(store.native_previous())
    selected=select(row["candidate"],base,world_only=world_only)
    receipt=approve(row["candidate"],base=base,reviewed_hashes=selected,
        world_hash=row["candidate"]["packet"]["world"]["sha256"],evidence=EVIDENCE,scope="synthetic",
        boundary="player_decision" if world_only else None)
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
