"""Orchestrate one native proposal through the existing PostgreSQL resolver.

No commit or narrative publication occurs here. The caller owns the outer
transaction, and an isolated diagnostic is currently the only enabled mode.
"""
from __future__ import annotations

from core.context import ContextError
from integrations.concordia_dialogue import checked_context
from integrations.postgres_context import scalar
from integrations.postgres_dialogues import load_turn, submit_npc_turn
from integrations.talemate_provider import make_visible_handoff


def resolve_native_turn(conn, world, request, conversation, actor, mode, members, *, provider):
    # Refuse real actors before reading their packets or invoking the model.
    if (not isinstance(conversation, str) or not conversation.startswith("integration-test-")
        or not isinstance(actor, str) or not actor.startswith("integration-test-")
        or not isinstance(members, list) or not all(
            isinstance(a, str) and a.startswith("integration-test-") for a in members
        ) or not isinstance(request, str) or not request.startswith("integration-test-")):
        raise ContextError("Only isolated synthetic dialogue turns are enabled")
    row = conn.execute("SELECT status,active_request FROM engine.live_story_runtime WHERE world=%s",
                       (world,)).fetchone()
    if not row or tuple(row) != ("turn_open", request):
        raise ContextError("No active diagnostic world turn")
    context = load_turn(conn, world, conversation, actor, mode, members)
    checked_context(context)
    response = provider(context)
    # Existing resolver takes the world lock, validates the proposal,
    # revision, turn number, contact, resources and known facts.
    result = submit_npc_turn(conn, world, request, response, context)
    if result.get("status") not in ("committed", "already_committed") or type(result.get("event")) is not int:
        raise ContextError("Engine did not confirm a resolved dialogue action")
    return result


def prepare_visible_narration(conn, world, viewer, request_id, receipts):
    if (not isinstance(viewer, str) or not viewer.startswith("integration-test-")
        or not isinstance(request_id, str) or not request_id.startswith("integration-test-")
        or not isinstance(receipts, list) or not receipts):
        raise ContextError("Only synthetic viewer narration is enabled")
    if any(not isinstance(r, dict) or r.get("status") not in ("committed", "already_committed")
           or type(r.get("event")) is not int or r["event"] < 1 for r in receipts):
        raise ContextError("Narration requires actual action receipts")
    ids = [r["event"] for r in receipts]
    if len(ids) != len(set(ids)):
        raise ContextError("Duplicate event receipts")
    packet = scalar(conn, "SELECT engine.scene_packet(%s,%s,%s)",
                    (world, viewer, min(ids)-1))
    return make_visible_handoff(request_id=request_id, viewer=viewer,
                                scene_packet=packet, event_ids=ids, scope="synthetic")
