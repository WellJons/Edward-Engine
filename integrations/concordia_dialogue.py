"""Native Concordia conversational prefab with Edward's existing action contracts.

Only synthetic participants are enabled. The native model supplies the choice
and utterance; the current database turn, not the model, resolves its effect.
"""
from __future__ import annotations

import json

from core.context import ContextError
from core.dialogue import PAIR, GROUP, dialogue_context, validate_dialogue
from core.turns import canonical_json, digest


def checked_context(context):
    if not isinstance(context, dict) or set(context) != {"packet", "hash"}:
        raise ContextError("Invalid native dialogue context")
    data = context["packet"]
    if not isinstance(data, dict) or data.get("scope") != "private_dialogue":
        raise ContextError("Expected private dialogue packet")
    if digest(data) != context["hash"]:
        raise ContextError("Changed dialogue packet")
    actor = data.get("actor")
    members = data.get("members")
    if (not isinstance(actor, str) or not actor.startswith("integration-test-")
        or not isinstance(members, list) or not all(
            isinstance(a, str) and a.startswith("integration-test-") for a in members
        ) or not isinstance(data.get("conversation"), str)
        or not data["conversation"].startswith("integration-test-")):
        raise ContextError("Only isolated synthetic participants and conversations are enabled")
    packet = data["turn_packet"]
    checked = dialogue_context(packet, actor, data["mode"], members)
    if checked["hash"] != context["hash"]:
        raise ContextError("Dialogue context failed reconstruction")
    own = packet.get("own_context")
    if not isinstance(own, dict) or own.get("id") != actor:
        raise ContextError("Missing or mismatched private profile")
    if len(canonical_json(data)) > 90000:
        raise ContextError("Dialogue exceeds context budget; explicit retrieval required")
    return data


def propose_dialogue(context, *, model, embedder, scope):
    if scope != "synthetic":
        raise ContextError("Native dialogue live activation not approved")
    data = checked_context(context)
    packet = data["turn_packet"]
    actor = data["actor"]
    from concordia.associative_memory.basic_associative_memory import AssociativeMemoryBank
    from concordia.prefabs.entity.conversational import Entity
    from concordia.typing.entity import free_action_spec

    bank = AssociativeMemoryBank(sentence_embedder=embedder)
    entity = Entity(params={"name": actor, "conversation_style": canonical_json(
        packet.get("voice_context") or {}
    )}).build(model=model, memory_bank=bank)
    # Copy before dropping known director-only fields; never mutate the
    # authoritative packet and never send a counterparty's private context.
    own = dict(packet["own_context"])
    own.pop("presence_memory", None)
    if isinstance(own.get("own_profile"), dict):
        own["own_profile"] = {k: v for k, v in own["own_profile"].items()
                              if k != "secret_seed"}
    if isinstance(own.get("canon_grounding"), dict):
        own["canon_grounding"] = {k: v for k, v in own["canon_grounding"].items()
                                  if k != "presence_memory"}
    entity.observe("Your own established profile, goals and knowledge: " + canonical_json(own))
    for key in ("known_opening_cause", "opening_cause", "counterparty", "participants",
                "promises", "pending_offer", "rules", "remaining_turns"):
        if key in packet and packet[key] is not None:
            entity.observe(key + ": " + canonical_json(packet[key]))
    transcript = packet.get("transcript", [])
    if not isinstance(transcript, list):
        raise ContextError("Invalid private transcript")
    for event in transcript:
        entity.observe("Observed dialogue turn: " + canonical_json(event))
    contract = PAIR if data["mode"] == "pair" else GROUP
    available = {name: sorted(fields | {"action"}) for name, fields in contract.items()
                 if name in packet["allowed_actions"]}
    if not available:
        raise ContextError("No available native dialogue actions")
    raw = entity.act(free_action_spec(call_to_action=(
        "EDWARD_DIALOGUE_JSON: As {name}, decide what you personally want to achieve "
        "in this exchange, based on your history, character and current situation. "
        "You may disagree, hesitate, negotiate, decline, or end the conversation. "
        "Speak only for yourself; do not make other characters act or treat an "
        "offer as accepted. Return ONLY a JSON object in one of these action shapes: "
        + canonical_json(available) +
        ". Fields speech and fact must follow the engine rules. Speech in Russian. "
        "Use only known fact IDs, valid participant IDs and actual offer/proposal state. "
        "A free utterance is not a verified fact or a physical world action."
    ), tag="edward_dialogue"))
    if not isinstance(raw, str):
        raise ContextError("Invalid native dialogue output")
    # The upstream conversational prefab prefixes its entity name.
    raw = raw.strip()
    prefix = actor + " "
    if raw.startswith(prefix):
        raw = raw[len(prefix):].strip()
    try:
        proposal = json.loads(raw)
    except ValueError as exc:
        raise ContextError("Native dialogue returned invalid JSON") from exc
    envelope = {"actor": actor, "context_hash": context["hash"], "proposal": proposal}
    validate_dialogue(envelope, context)
    return envelope
