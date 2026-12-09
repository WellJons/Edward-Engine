"""Run real native model proposals and existing DB effects in a rollback transaction.

No canonical actors are activated, no result is published, and even a model
failure rolls back the entire diagnostic. The supplied local model may choose
any supported dialogue action; the scenario does not force an outcome.
"""
from __future__ import annotations

from pathlib import Path

from core.context import ContextError
from integrations.external_process import invoke_concordia_dialogue
from integrations.postgres_context import scalar
from integrations.postgres_native_dialogues import resolve_native_turn, prepare_visible_narration

FIRST = "integration-test-dialogue-merchant"
SECOND = "integration-test-dialogue-guard"
ABSENT = "integration-test-dialogue-absent"
REQUEST = "integration-test-dialogue-turn"
CONVERSATION = "integration-test-dialogue-pair"


def rehearsal(conn, root, world, *, model, embedding_model, timeout=600, turns=4):
    if type(turns) is not int or not 1 <= turns <= 4:
        raise ContextError("Diagnostic supports one to four actual conversation turns")
    if getattr(conn, "autocommit", None) is not False:
        raise ContextError("An explicit non-autocommit transaction is required")
    root = Path(root)
    fixture = (root / "sql" / "fixture_external_dialogue.sql").read_text(encoding="utf-8")
    before = None
    try:
        conn.execute("SET LOCAL statement_timeout = '60s'")
        conn.execute("SET LOCAL lock_timeout = '5s'")
        before = scalar(conn, "SELECT engine.live_story_status(%s)", (world,))
        if before["world"]["mode"] != "sandbox" or before["runtime"]["status"] != "await_player":
            raise ContextError("Unsafe diagnostic checkpoint")
        scalar(conn, "SELECT set_config('edward.diag_world',%s,true)", (world,))
        conn.execute(fixture)
        receipts = []
        actor = FIRST

        def provider(context):
            return invoke_concordia_dialogue(root, context, model=model,
                                            embedding_model=embedding_model, timeout=timeout)

        for _ in range(turns):
            receipt = resolve_native_turn(conn, world, REQUEST, CONVERSATION, actor,
                                          "pair", [FIRST, SECOND], provider=provider)
            receipts.append(receipt)
            if receipt.get("dialogue_status") == "closed":
                break
            actor = receipt.get("next_actor")
            if actor not in (FIRST, SECOND):
                raise ContextError("Unexpected next speaker")
        handoff = prepare_visible_narration(conn, world, FIRST, REQUEST, receipts)
        # A nonparticipant must not be able to obtain these exact receipt reports.
        try:
            prepare_visible_narration(conn, world, ABSENT, REQUEST, receipts)
        except ContextError:
            pass
        else:
            raise ContextError("Private dialogue visible to nonparticipant")
        result = {"mode": "ROLLBACK_NATIVE_DIALOGUE", "resolved_turns": len(receipts),
                  "visible_reports": len(handoff["packet"]["visible_event_ids"]),
                  "private_audience_verified": True,
                  "talemate_handoff_prepared": True, "talemate_called": False,
                  "canonical_write": False, "model_called": True}
    finally:
        conn.rollback()
    conn.execute("SET TRANSACTION READ ONLY")
    try:
        after = scalar(conn, "SELECT engine.live_story_status(%s)", (world,))
    finally:
        conn.rollback()
    if before["world"] != after["world"] or before["runtime"] != after["runtime"]:
        raise ContextError("Canonical checkpoint differs after rollback")
    return result | {"checkpoint_unchanged": True}
