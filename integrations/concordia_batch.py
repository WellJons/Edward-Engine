"""Independent NPC decisions via native Concordia in a bounded round.

Only intentions are returned; neither a proposal nor a successful native
model call commits an event. A later round must get fresh observations from
Edward. Never feed unexecuted decisions to other agents as observations.
"""
from __future__ import annotations

from core.agents import decision_context
from core.context import ContextError
from core.turns import digest
from integrations.concordia_provider import propose


def run_round(contexts, *, model_factory, embedder_factory, scope):
    if scope != "synthetic":
        raise ContextError("Native round not enabled for canonical actors")
    if not isinstance(contexts, list) or not 1 <= len(contexts) <= 12:
        raise ContextError("Round must contain one to twelve private contexts")
    ids = set()
    revisions = set()
    for context in contexts:
        packet = context["packet"]
        actor = packet.get("actor")
        if (packet.get("scope") != "private_actor" or not isinstance(actor, str)
                or not actor.startswith("integration-test-") or actor in ids
                or digest(packet) != context["hash"]):
            raise ContextError("Invalid or duplicate actor in round")
        checked = decision_context(actor, packet["own_state"],
                                   packet["observations"], packet["confirmed_contacts"])
        if checked["hash"] != context["hash"]:
            raise ContextError("Invalid private context")
        ids.add(actor)
        revisions.add(packet["own_state"]["revision"])
    if len(revisions) != 1:
        raise ContextError("Actors must share an authoritative world revision")
    decisions = []
    models = []
    embedders = []
    for context in contexts:
        actor = context["packet"]["actor"]
        # Never pass another actor's packet or the list of decisions to a model.
        model = model_factory(actor)
        embedder = embedder_factory(actor)
        if any(model is previous for previous in models) or any(
                embedder is previous for previous in embedders):
            raise ContextError("Separate model and embedding clients required per actor")
        models.append(model)
        embedders.append(embedder)
        decisions.append(propose(context, model=model, embedder=embedder, scope=scope))
    return {"revision": next(iter(revisions)), "decisions": decisions,
            "world_changed": False, "action_executed": False, "scope": scope}
