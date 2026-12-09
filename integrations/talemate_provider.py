"""Talemate-side narrative handoff using its native NarratorAgent API.

Run inside an initialized, isolated Talemate session; never connect this
adapter to a shared scene or allow it to commit Edward world state.
"""
from __future__ import annotations

from core.context import ContextError
from core.turns import digest


def make_handoff(*, request_id, revision, passage, visible_event_ids, scope):
    if scope != "synthetic" or not isinstance(request_id, str) or not request_id.startswith("integration-test-"):
        raise ContextError("Talemate live activation is not yet approved")
    if type(revision) is not int or revision < 0:
        raise ContextError("Invalid revision")
    if not isinstance(passage, str) or not passage.strip() or len(passage) > 40000:
        raise ContextError("Invalid approved passage")
    if not isinstance(visible_event_ids, list) or not visible_event_ids or any(
        type(x) is not int for x in visible_event_ids
    ) or len(set(visible_event_ids)) != len(visible_event_ids):
        raise ContextError("Invalid visible event IDs")
    packet = {"scope": scope, "request_id": request_id, "revision": revision,
              "passage": passage, "visible_event_ids": visible_event_ids[:]}
    return {"packet": packet, "hash": digest(packet)}


async def render(handoff, *, narrator, isolated_scene):
    packet = handoff["packet"]
    if digest(packet) != handoff["hash"]:
        raise ContextError("Narrative packet changed")
    validated = make_handoff(**packet)
    if validated["hash"] != handoff["hash"]:
        raise ContextError("Invalid handoff")
    from talemate.agents.narrator import NarratorAgent
    if not isinstance(narrator, NarratorAgent) or narrator.scene is not isolated_scene or isolated_scene is None:
        raise ContextError("Expected native narrator in an explicitly isolated synthetic scene")
    # Native paraphrase returns text without the action_to_narration history write.
    draft = await narrator.paraphrase(packet["passage"])
    if not isinstance(draft, str) or not draft.strip():
        raise ContextError("Empty Talemate draft")
    return {"request_id": packet["request_id"], "revision": packet["revision"],
            "context_hash": handoff["hash"], "draft": draft, "draft_hash": digest(draft),
            "status": "needs_edward_review"}
