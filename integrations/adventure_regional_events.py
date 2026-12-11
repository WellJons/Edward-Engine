"""Private regional crisis transitions from Concordia Deep Time's own simulation.

This is a journal adapter, not a second economy, politics engine or clock.
A native crisis may begin, change or disappear without an observation by Ed.
The reviewed technical journal remains inaccessible to player narration.
"""
from __future__ import annotations

import copy
import json
from core.turns import digest

KIND = "regional_crisis_review"
PREFIX = "edward.regional.crisis."


def _state_key(polity, event_id):
    # Global facts may be exported to other systems: never store source detail
    # or the polity's readable name there, only opaque identifiers and hashes.
    return PREFIX + digest(polity)[:20] + "." + event_id


def _previous(world, polities):
    """Recover compact state even after the 2000-entry native log rolls over.

    Facts hold status+fingerprint, not the event content. The private journal
    carries detail while retained. A sealed world checkpoint authenticates
    facts; local journal receipts are additionally checked when present.
    """
    codes = {digest(p)[:20]: p for p in polities}
    if len(codes) != len(polities):
        raise ValueError("Ambiguous regional polity identities")
    latest = {}
    facts = world.to_dict()["world_facts"]
    for key, value in facts.items():
        if not key.startswith(PREFIX):
            continue
        tail = key[len(PREFIX):]
        code, sep, event_id = tail.partition(".")
        if (not sep or code not in codes or len(event_id) != 64
            or any(c not in "0123456789abcdef" for c in event_id)
            or not isinstance(value, str) or ":" not in value):
            raise ValueError("Malformed regional crisis state")
        status, fingerprint = value.split(":", 1)
        if (status not in ("active", "resolved") or len(fingerprint) != 64
            or any(c not in "0123456789abcdef" for c in fingerprint)
            or event_id in latest):
            raise ValueError("Duplicate or invalid regional event state")
        latest[event_id] = {"event_id": event_id, "polity": codes[code],
                            "status": status, "fingerprint": fingerprint,
                            "crisis": None}
    for entry in world.get_narrative_log():
        if entry["kind"] != KIND:
            continue
        if entry["actor"] != "StoryDirector":
            raise ValueError("Regional receipt has an unexpected author")
        receipt = json.loads(entry["text"])
        if (not isinstance(receipt, dict) or set(receipt) != {
            "event_id", "polity", "status", "fingerprint", "source_hash",
            "crisis", "minute", "reviewer"}
            or receipt["status"] not in ("active", "resolved")
            or not isinstance(receipt["reviewer"], str)
            or not receipt["reviewer"].strip()
            or not isinstance(receipt["crisis"], (dict, type(None)))):
            raise ValueError("Invalid retained regional receipt")
        if receipt["crisis"] is not None:
            crisis = receipt["crisis"]
            if receipt["event_id"] != digest({"polity": receipt["polity"],
                    "kind": crisis["kind"], "where": crisis["where"]}):
                raise ValueError("Regional receipt identity mismatch")
        prior = latest.get(receipt["event_id"])
        if prior is None or prior["polity"] != receipt["polity"]:
            raise ValueError("Regional receipt has no native state fact")
        if (prior["status"] == receipt["status"]
            and prior["fingerprint"] == receipt["fingerprint"]):
            prior["crisis"] = copy.deepcopy(receipt["crisis"])
    return latest


def scan_session(session, *, scope):
    """Inspect synchronized native macro observations, without changing state."""
    if scope != "synthetic":
        raise ValueError("Canonical regional event discovery is disabled")
    sim, _, _, _, macro = session
    world = sim.ledger
    with world.lock:
        if macro is None or macro.world is not world or macro.cycle != macro.due_cycle():
            raise ValueError("Expected synchronized native macro world")
        polities = sorted(macro._context.planet.civ.polities)
        if len(polities) > 64:
            raise ValueError("Regional diagnostic exceeds reviewed polity budget")
        previous = _previous(world, polities)
        reports = {polity: macro.polity_crisis_review(polity, scope=scope)
                   for polity in polities}
        active = {}
        for polity, report in reports.items():
            packet = report["packet"]
            if (packet["scope"] != scope or packet["polity"] != polity
                or packet["minute"] != world.clock_minutes
                or report["hash"] != digest(packet)):
                raise ValueError("Inconsistent native regional crisis report")
            for crisis in packet["crises"]:
                if (not isinstance(crisis, dict)
                    or set(crisis) != {"kind", "title", "detail", "turns", "where"}
                    or crisis["kind"] not in ("famine", "unrest")):
                    raise ValueError("Unsupported native regional observation")
                event_id = digest({"polity": polity, "kind": crisis["kind"],
                                   "where": crisis["where"]})
                fingerprint = digest({"polity": polity, "crisis": {
                    k: v for k, v in crisis.items() if k != "turns"}})
                if event_id in active:
                    raise ValueError("Ambiguous duplicate native regional crisis")
                active[event_id] = {"event_id": event_id, "polity": polity,
                    "status": "active", "fingerprint": fingerprint,
                    "source_hash": report["hash"], "crisis": copy.deepcopy(crisis)}
        changes = []
        for event_id, candidate in active.items():
            old = previous.get(event_id)
            if (old is None or old["status"] != "active"
                or old["fingerprint"] != candidate["fingerprint"]):
                changes.append(candidate)
        for event_id, old in previous.items():
            if old["status"] == "active" and event_id not in active:
                report = reports.get(old["polity"])
                if report is None:
                    raise ValueError("Historical regional polity no longer mapped")
                changes.append({"event_id": event_id, "polity": old["polity"],
                    "status": "resolved", "fingerprint": old["fingerprint"],
                    "source_hash": report["hash"], "crisis": copy.deepcopy(old["crisis"])})
        if len(changes) > 24:
            raise ValueError("Review regional changes in smaller bounded groups")
        return sorted(changes, key=lambda x: (x["polity"], x["event_id"], x["status"]))


def prepare(base, *, scope, factory=None):
    """Return exact private native changes on a disposable restored checkpoint."""
    from integrations.adventure_checkpoint import restore
    from integrations.adventure_turn_review import model_profile
    from scripts.native_session_rehearsal import close, factory as fixture_factory
    if scope != "synthetic" or model_profile(base["packet"]) != {"mode": "fixture"}:
        raise ValueError("Only fixture checkpoint review is qualified")
    session = restore(copy.deepcopy(base), factory=factory or (lambda: fixture_factory([])), scope=scope)
    try:
        events = scan_session(session, scope=scope)
        packet = {"scope": scope, "base": base["sha256"], "events": events,
                  "status": "review_required", "publication_allowed": False}
        return {"packet": packet, "hash": digest(packet)}
    finally:
        close(session)


def stage(base, prepared, *, event_id, reviewer, scope, factory=None):
    """Stage one independently reviewed transition in the native private ledger.

    This is still a candidate, not an automatically accepted story event.
    A later authorized courier is required before anybody can learn it.
    """
    from integrations.adventure_checkpoint import restore
    from scripts.native_session_rehearsal import close, snapshot, factory as fixture_factory
    if (scope != "synthetic" or not isinstance(reviewer, str)
        or not 10 <= len(reviewer.strip()) <= 500):
        raise ValueError("Specific independent regional review required")
    expected = prepare(base, scope=scope, factory=factory)
    if prepared != expected:
        raise ValueError("Stale or changed regional evidence")
    matching = [e for e in expected["packet"]["events"] if e["event_id"] == event_id]
    if len(matching) != 1:
        raise ValueError("Expected one exact discovered regional transition")
    chosen = matching[0]
    session = restore(copy.deepcopy(base), factory=factory or (lambda: fixture_factory([])), scope=scope)
    try:
        sim = session[0]
        world = sim.ledger
        with world.lock:
            if chosen not in scan_session(session, scope=scope):
                raise ValueError("Regional native observation changed before staging")
            receipt = copy.deepcopy(chosen) | {"minute": world.clock_minutes, "reviewer": reviewer}
            world.set_world_fact(_state_key(chosen["polity"], event_id),
                                 chosen["status"] + ":" + chosen["fingerprint"])
            world.append_narrative_entry(kind=KIND, actor="StoryDirector",
                text=json.dumps(receipt, ensure_ascii=False, sort_keys=True),
                location_id="offscreen_macro:" + chosen["polity"])
        packet = {"scope": scope, "base": base["sha256"],
                  "world": snapshot(session), "receipt": receipt,
                  "status": "candidate_needs_director_review", "publication_allowed": False}
        return {"packet": packet, "hash": digest(packet)}
    finally:
        close(session)
