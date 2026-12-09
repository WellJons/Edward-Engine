"""Director-side transport to the separately installed native Concordia worker.

No DB access, no implicit retries, and no credentials inherited from the
director. An unvalidated worker response never becomes a world effect.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

from core.agents import validate_proposal
from core.context import ContextError
from core.turns import canonical_json, digest


def validate_round(contexts, result):
    if not isinstance(result, dict) or set(result) != {
        "revision", "decisions", "world_changed", "action_executed", "scope"
    }:
        raise ContextError("Unexpected native worker response")
    if result["world_changed"] is not False or result["action_executed"] is not False or result["scope"] != "synthetic":
        raise ContextError("Worker is not authorized to execute world actions")
    if type(result["revision"]) is not int:
        raise ContextError("Invalid worker revision")
    decisions = result["decisions"]
    if not isinstance(decisions, list) or len(decisions) != len(contexts):
        raise ContextError("Worker omitted or added actors")
    validated = []
    for context, decision in zip(contexts, decisions):
        if not isinstance(decision, dict) or set(decision) != {"actor", "revision", "proposal"}:
            raise ContextError("Invalid worker decision")
        if type(decision["revision"]) is not int or decision["revision"] != result["revision"]:
            raise ContextError("Worker decision revision mismatch")
        if context["packet"]["own_state"]["revision"] != result["revision"]:
            raise ContextError("Stale worker decision")
        proposal = validate_proposal({"actor": decision["actor"],
                                      "context_hash": context["hash"],
                                      "proposal": decision["proposal"]}, context)
        if proposal != decision:
            raise ContextError("Worker decision changed during validation")
        validated.append(proposal)
    return {**result, "decisions": validated}


def invoke_concordia(root, contexts, *, model, embedding_model, timeout=600):
    root = Path(root).resolve()
    if not isinstance(contexts, list) or not 1 <= len(contexts) <= 12:
        raise ContextError("Invalid actor batch")
    identities = set()
    revisions = set()
    for context in contexts:
        packet = context["packet"]
        actor = packet.get("actor")
        if (packet.get("scope") != "private_actor" or not isinstance(actor, str)
                or not actor.startswith("integration-test-") or actor in identities
                or digest(packet) != context["hash"]):
            raise ContextError("Only intact synthetic actor contexts are allowed")
        identities.add(actor)
        revisions.add(packet["own_state"]["revision"])
    if len(revisions) != 1:
        raise ContextError("Round mixes revisions")
    payload = canonical_json(contexts)
    if len(payload) > 1000000:
        raise ContextError("Round exceeds worker budget")
    result = _invoke_worker(root, payload, model=model, embedding_model=embedding_model,
                            timeout=timeout, dialogue=False)
    return validate_round(contexts, result)


def invoke_concordia_dialogue(root, context, *, model, embedding_model, timeout=600):
    from integrations.concordia_dialogue import checked_context
    from core.dialogue import validate_dialogue
    checked_context(context)
    result = _invoke_worker(Path(root).resolve(), canonical_json(context), model=model,
                            embedding_model=embedding_model, timeout=timeout, dialogue=True)
    validate_dialogue(result, context)
    return result


def _invoke_worker(root, payload, *, model, embedding_model, timeout, dialogue):
    if not isinstance(model, str) or not model.strip() or not isinstance(embedding_model, str) or not embedding_model.strip():
        raise ContextError("Both model names are required")
    if type(timeout) is not int or not 1 <= timeout <= 1800:
        raise ContextError("Invalid worker timeout")
    python = root / ".venv-concordia" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    worker = root / "scripts" / "concordia_round.py"
    if not python.is_file() or not worker.is_file():
        raise ContextError("Native Concordia environment not installed")
    # Explicit environment allowlist. Do not pass DB/Notion credentials or
    # provider API tokens through this boundary.
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
               "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "LANG", "LC_ALL",
               "OLLAMA_HOST"}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    env["PYTHONUTF8"] = "1"
    try:
        command = [str(python), str(worker), "--model", model,
                   "--embedding-model", embedding_model]
        if dialogue:
            command.append("--dialogue")
        proc = subprocess.run(command,
                              input=payload, cwd=root, env=env, encoding="utf-8",
                              capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise ContextError("Native worker timed out; no automatic retry or world change") from exc
    if proc.returncode != 0:
        # Child stderr may contain private model prompts. Do not expose it
        # through public logs or the director's generic exception handler.
        raise ContextError("Native worker failed; no world change")
    if len(proc.stdout) > 1000000:
        raise ContextError("Native worker output exceeds limit")
    try:
        result = json.loads(proc.stdout)
    except ValueError as exc:
        raise ContextError("Native worker returned malformed JSON") from exc
    return result
