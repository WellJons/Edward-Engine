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


def _previous(world):
    """Rebuild reviewed regional states from retained native ledger receipts."""
    latest = {}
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
            or not isinstance(receipt["polity"], str)
            or not isinstance(receipt["reviewer"], str)
            or not receipt["reviewer"].strip()
            or receipt["event_id"] != digest({"polity": receipt["polity"],
                "kind": receipt["crisis"]["kind"], "where": receipt["crisis"]["where"]})):
            raise ValueError("Invalid retained regional receipt")
        latest[receipt["event_id"]] = receipt
    facts = world.to_dict()["world_facts"]
    for event_id, receipt in latest.items():
        if facts.get(PREFIX + event_id) != digest(receipt):
            raise ValueError("Regional event journal and native facts disagree")
    if any(key.startswith(PREFIX) and key[len(PREFIX):] not in latest for key in facts):
        raise ValueError("Unpaired regional crisis fact")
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
        previous = _previous(world)
        polities = sorted(macro._context.planet.civ.polities)
        if len(polities) > 64:
            raise ValueError("Regional diagnostic exceeds reviewed polity budget")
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
            world.set_world_fact(PREFIX + event_id, digest(receipt))
            world.append_narrative_entry(kind=KIND, actor="StoryDirector",
                text=json.dumps(receipt, ensure_ascii=False, sort_keys=True),
                location_id="offscreen_macro:" + chosen["polity"])
        packet = {"scope": scope, "base": base["sha256"],
                  "world": snapshot(session), "receipt": receipt,
                  "status": "candidate_needs_director_review", "publication_allowed": False}
        return {"packet": packet, "hash": digest(packet)}
    finally:
        close(session)
