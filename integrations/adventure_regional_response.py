"""Let an already active native NPC consider a *delivered* regional report.

Reuses Concordia's original Transport, addressed observation, native
Adventure actor/StoryDirector and checkpoint. This is not a new diplomacy
AI, global news feed, or proof that a sender's claim is true.
"""
from __future__ import annotations

import copy
import json
import re
from core.turns import digest

EVIDENCE = re.compile(r"deep-time:fire_and_iron:polity-crises:[0-9a-f]{64}")
TREATY_EVIDENCE = re.compile(r"deep-time:fire_and_iron:civ\.treaties:[0-9]+:[0-9a-f]{64}")
RUN_ID = "integration-test-regional-response"
REVIEW_KIND = "regional_response_review"


def _validated_claim(report):
    """Only recognize this exact existing native historic report format."""
    if (not isinstance(report, dict)
        or type(report.get("message_id")) is not int
        or report["message_id"] <= 0
        or not isinstance(report.get("evidence"), str)
        or not (EVIDENCE.fullmatch(report["evidence"])
                or TREATY_EVIDENCE.fullmatch(report["evidence"]))
        or not isinstance(report.get("claim"), str)
        or len(report["claim"]) > 8000):
        raise ValueError("Not a delivered regional crisis report")
    try:
        claim = json.loads(report["claim"])
    except (ValueError, TypeError) as exc:
        raise ValueError("Invalid reported regional claim") from exc
    if (not isinstance(claim,dict)
        or type(claim.get("macro_cycle")) is not int
        or claim["macro_cycle"]<0):
        raise ValueError("Unrecognized native historical claim")
    if claim.get("kind")=="historical_public_treaty_record":
        if (not TREATY_EVIDENCE.fullmatch(report["evidence"])
            or set(claim)!={"kind","macro_cycle","record"}
            or not isinstance(claim["record"],dict)
            or set(claim["record"])!={"treaties","embargoes","breaches","caps","kinds"}):
            raise ValueError("Invalid original public treaty claim")
        public=claim["record"]
        if (not isinstance(public["treaties"],list)
            or not isinstance(public["embargoes"],list)
            or not isinstance(public["breaches"],dict)
            or not isinstance(public["caps"],dict)
            or not isinstance(public["kinds"],dict)
            or any(not isinstance(item,dict) or set(item)-{"parties","ticks_left","kind"}
                   for item in public["treaties"])):
            raise ValueError("Unrecognized native public treaty projection")
        # A published treaty report never includes an unpublished proposal.
        if "pending" in report["claim"].lower():
            raise ValueError("Private pending treaties cannot be advertised as public")
        return claim
    if (not EVIDENCE.fullmatch(report["evidence"])
        or set(claim) != {"kind", "macro_cycle", "polity", "crises"}
        or claim["kind"] != "historical_polity_crisis_report"
        or not isinstance(claim["polity"], str)
        or not 1 <= len(claim["polity"]) <= 120
        or not isinstance(claim["crises"], list)
        or not 1 <= len(claim["crises"]) <= 8):
        raise ValueError("Unrecognized regional report shape")
    for crisis in claim["crises"]:
        if (not isinstance(crisis, dict)
            or set(crisis) != {"kind", "title", "detail", "turns", "where"}
            or crisis["kind"] not in ("famine", "unrest")
            or not isinstance(crisis["title"], str) or not crisis["title"].strip()
            or not isinstance(crisis["detail"], str) or not crisis["detail"].strip()
            or type(crisis["turns"]) not in (int, type(None))
            or (type(crisis["turns"]) is int and crisis["turns"] < 0)
            or (crisis["where"] is not None and not isinstance(crisis["where"], dict))):
            raise ValueError("Invalid native crisis projection")
    return claim


def _consumed_key(recipient, actor, report):
    return "edward.regional.response." + digest({
        "recipient": recipient, "actor": actor,
        "message_id": report["message_id"], "evidence": report["evidence"]})


def opportunities(session, *, scope, actor_filter=None):
    """Only mapped active recipients; no guess based on co-location or rumor.

    Transport keeps only 32 recent reports. Old received claims that drop
    out of its digest cannot be read from the private world state to recreate
    a missing NPC memory.
    """
    from integrations.adventure_physical import deceased
    if scope != "synthetic":
        raise ValueError("Regional response is not enabled for canon")
    sim, _, _, notice, _ = session
    world = sim.ledger
    with world.lock:
        facts = world.to_dict()["world_facts"]
        found = []
        for recipient, actor in sorted(notice._recipient_entities.items()):
            if actor_filter is not None and actor!=actor_filter:continue
            npc = world.get_npc(actor)
            if (npc is None or actor == world.player_name
                or deceased(world, actor)
                or npc.tier.value not in ("hot", "warm")
                or npc.location_id.startswith("edward_transit_")
                or (npc.tier.value == "hot") != (npc.location_id == world.player_location_id)
                or sim.roster.get_live_entity(actor) is None):
                continue
            for line in notice.received(recipient).splitlines():
                if not line.startswith("- "):
                    continue
                try:
                    report = json.loads(line[2:])
                    claim = _validated_claim(report)
                except (ValueError, TypeError, KeyError):
                    continue
                key = _consumed_key(recipient, actor, report)
                if key in facts:
                    continue
                found.append({"recipient": recipient, "actor": actor,
                              "message_id": report["message_id"],
                              "report_hash": digest(report),
                              "polity": claim.get("polity", "published_treaties"),
                              "report_kind": claim["kind"]})
        # News is subject to real delivery order; it cannot starve urgent
        # on-scene NPC initiative in the parent agenda.
        return sorted(found, key=lambda x: (x["message_id"], x["recipient"]))[:4]


def respond_in_session(session, *, recipient, message_id, report_hash, reviewer, scope):
    """Use one actual addressed report in the existing stopped native fork.

    The caller owns rollback/publication; this helper does not snapshot,
    restore or call an additional model to interpret the report. The same
    native actor makes its one ordinary decision with the historical claim.
    """
    from integrations.adventure_talemate_knowledge import export_received_report
    from integrations.adventure_turn_review import advance_world_step
    from integrations.adventure_emotions import SALIENT_TAG
    if (scope!="synthetic" or not isinstance(reviewer,str) or not reviewer.strip()
        or len(reviewer)>500):
        raise ValueError("Expected bounded synthetic report response")
    sim, _, _, notice, _ = session
    with sim.ledger.lock:
        actor_filter=notice.recipient_entity(recipient)
        offered = [x for x in opportunities(session, scope=scope,actor_filter=actor_filter)
                   if x["recipient"] == recipient and x["message_id"] == message_id
                   and x["report_hash"] == report_hash]
        if len(offered) != 1:
            raise ValueError("Expected one currently eligible addressed report")
        actor = offered[0]["actor"]
        packet = export_received_report(
            notice, run_id=RUN_ID, recipient=recipient,
            message_id=message_id, scope=scope)["packet"]
        if packet["actor"] != actor or digest(packet["report"]) != report_hash:
            raise ValueError("Delivered report changed")
        report = packet["report"]
        claim = _validated_claim(report)
        key = _consumed_key(recipient, actor, report)
        if key in sim.ledger.to_dict()["world_facts"]:
            raise ValueError("Report already considered")
        message = (f"{SALIENT_TAG} personally received a report attributed to "
                   f"{report['from']} at world minute {packet['minute']}; "
                   f"sent at {report['sent_minute']}. Historical, unverified claim "
                   f"about {claim.get('polity', 'published treaties and sanctions')}; "
                   f"not direct observation or present fact: "
                   + report["claim"])
        sim.observation_queue.add(actor, message[:8500], ())
    step = advance_world_step(sim, actor=actor, regional_initiative=True, scope=scope)
    with sim.ledger.lock:
        w = sim.ledger
        w.set_world_fact(key, str(message_id))
        w.append_narrative_entry(
            kind=REVIEW_KIND, actor=actor,
            text=json.dumps({"recipient": recipient, "actor": actor,
                             "message_id": message_id, "report_hash": report_hash,
                             "minute": w.clock_minutes, "reviewer": reviewer},
                            ensure_ascii=False, sort_keys=True),
            location_id=w.get_npc(actor).location_id)
    return step


def stage(base, *, recipient, message_id, report_hash, reviewer, scope, factory=None):
    """Propose one actual native NPC initiative from a uniquely delivered report.

    Receipt consumption exists only in the candidate fork; if review rejects
    this NPC's behavior, the original checkpoint still has an unread report.
    No script chooses the NPC's attitude, vote, order or response.
    """
    from integrations.adventure_checkpoint import restore
    from integrations.adventure_talemate_knowledge import export_received_report
    from integrations.adventure_turn_review import (
        model_profile, advance_world_step, stage_autonomous)
    from integrations.adventure_emotions import SALIENT_TAG
    from scripts.native_session_rehearsal import snapshot, close, factory as fixture_factory
    if (scope != "synthetic" or not isinstance(reviewer, str)
        or not 10 <= len(reviewer.strip()) <= 500
        or type(message_id) is not int or message_id <= 0
        or not isinstance(report_hash, str) or len(report_hash) != 64):
        raise ValueError("Independent regional response review required")
    if model_profile(base["packet"]) != {"mode": "fixture"}:
        raise ValueError("Only a fixture native checkpoint may be staged")
    session = restore(copy.deepcopy(base),
                      factory=factory or (lambda: fixture_factory([])), scope=scope)
    try:
        sim, _, _, notice, _ = session
        step=respond_in_session(session,recipient=recipient,message_id=message_id,
            report_hash=report_hash,reviewer=reviewer,scope=scope)
        actor=step["actor"]
        candidate = stage_autonomous(snapshot(session), base=base, scope=scope)
        return {"packet": {"scope": scope, "base": base["sha256"],
                           "candidate": candidate, "step": step, "actor": actor,
                           "status": "candidate_needs_director_review",
                           "publication_allowed": False},
                "hash": digest({"scope": scope, "base": base["sha256"],
                                "candidate": candidate, "step": step, "actor": actor,
                                "status": "candidate_needs_director_review",
                                "publication_allowed": False})}
    finally:
        close(session)
