"""Use the upstream Concordia prefab, not a local imitation.

The bridge is deliberately gated to synthetic packets until native-model
isolation and the authoritative live resolver have passed acceptance tests.
"""
from __future__ import annotations

import json

from core.agents import validate_proposal
from core.context import ContextError
from core.turns import canonical_json, digest


def propose(context, *, model, embedder, scope):
    if scope != "synthetic":
        raise ContextError("Concordia live activation is not yet approved")
    packet = context["packet"]
    if not isinstance(packet, dict):
        raise ContextError("Invalid actor packet")
    actor = packet.get("actor")
    if (packet.get("scope") != "private_actor" or
            not isinstance(actor, str) or not actor.startswith("integration-test-") or
            digest(packet) != context["hash"]):
        raise ContextError("Expected an intact synthetic private actor packet")
    if packet["own_state"].get("actor") != actor:
        raise ContextError("Wrong actor packet")
    # Import the actual installed upstream package. One entity, memory bank
    # and model request sequence per decision. Never share other NPC packets.
    from concordia.associative_memory.basic_associative_memory import AssociativeMemoryBank
    from concordia.prefabs.entity.basic import Entity
    from concordia.typing.entity import free_action_spec

    own = packet["own_state"]
    from core.agents import decision_context
    checked = decision_context(actor, own, packet["observations"], packet["confirmed_contacts"])
    if checked["hash"] != context["hash"]:
        raise ContextError("Actor context failed reconstruction")
    bank = AssociativeMemoryBank(sentence_embedder=embedder)
    entity = Entity(params={"name": actor, "goal": str(own.get("goal") or ""),
                            "prefix_entity_name": False,
                            "randomize_choices": False}).build(model=model, memory_bank=bank)
    # Store separate memories in the native associative bank, not a single
    # concatenated biography. Authoritative evidence IDs remain attached.
    summary = {k: v for k, v in own.items() if k not in ("memory", "known_claims")}
    entity.observe("Your own established state: " + canonical_json(summary))
    for key, memory in own["memory"].items():
        entity.observe("Personal memory [" + key + "]: " + canonical_json(memory))
    for claim in own["known_claims"]:
        entity.observe("Known claim: " + canonical_json(claim))
    for observation in packet["observations"]:
        if observation.get("observer") != actor:
            raise ContextError("Observation belongs to another actor")
        entity.observe(canonical_json(observation))
    entity.observe("Confirmed contacts: " + canonical_json(packet["confirmed_contacts"]))
    action = entity.act(free_action_spec(call_to_action=(
        "EDWARD_INTENTION_JSON: As {name}, choose your own next intended action. "
        "Do not invent an outcome, memory, knowledge, or an action for another actor. "
        "Return ONLY one JSON object with action, intent, reason, memory_keys, claim_ids, "
        "and optional target and channel. Use the actual keys/IDs and allowed_intents "
        "in your own state, not inferred hidden information. Intent and reason in Russian. "
        "If you choose communication, use a confirmed contact and established channel. "
        "The world engine alone determines whether the action succeeds."
    ), tag="edward_intention"))
    try:
        proposal = json.loads(action.strip())
    except (ValueError, AttributeError) as exc:
        raise ContextError("Concordia did not return valid JSON; no action executed") from exc
    envelope = {"actor": actor, "context_hash": context["hash"], "proposal": proposal}
    return validate_proposal(envelope, context)
