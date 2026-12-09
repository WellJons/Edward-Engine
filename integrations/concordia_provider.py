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
    return _propose(context, model=model, embedder=embedder, scope=scope)


def propose_planned(context, *, model, embedder, scope, previous=None):
    """Use original planning prefab and carry forward only its private plan."""
    return _propose(context, model=model, embedder=embedder, scope=scope,
                    planning=True, previous=previous)


def _propose(context, *, model, embedder, scope, planning=False, previous=None):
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
    if planning:
        from concordia.prefabs.entity.basic_with_plan import Entity
    else:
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
    if planning and previous is not None:
        if not isinstance(previous, dict) or set(previous) != {"packet", "hash"}:
            raise ContextError("Invalid previous plan")
        saved = previous["packet"]
        if (not isinstance(saved, dict) or set(saved) != {"actor", "revision", "plan"}
            or digest(saved) != previous["hash"] or saved["actor"] != actor
            or type(saved["revision"]) is not int or saved["revision"] >= own["revision"]
            or not isinstance(saved["plan"], str) or not saved["plan"].strip()
            or len(saved["plan"]) > 12000):
            raise ContextError("Previous plan is invalid or belongs to another actor")
        entity.get_component("Plan").set_state({"current_plan": saved["plan"]})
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
        raw = action.strip()
        if planning and raw.startswith(actor + " "):
            raw = raw[len(actor)+1:].strip()
        proposal = json.loads(raw)
    except (ValueError, AttributeError) as exc:
        raise ContextError("Concordia did not return valid JSON; no action executed") from exc
    envelope = {"actor": actor, "context_hash": context["hash"], "proposal": proposal}
    decision = validate_proposal(envelope, context)
    if not planning:
        return decision
    plan = entity.get_component("Plan").get_state()["current_plan"]
    if not isinstance(plan, str) or not plan.strip() or len(plan) > 12000:
        raise ContextError("Invalid native plan")
    record = {"actor": actor, "revision": own["revision"], "plan": plan}
    return {"decision": decision, "private_plan": {"packet": record, "hash": digest(record)},
            "world_changed": False, "action_executed": False}
