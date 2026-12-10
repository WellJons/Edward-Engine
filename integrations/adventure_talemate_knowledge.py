"""Transfer only delivered native Adventure notices to Talemate disclosures.

A JSON packet crosses the two pinned Python environments. Original
Transport/rolling_digest establishes arrival; original Talemate
add_disclosure/select_character_view owns the perspective. This adapter does
not infer knowledge, invent dialogue, or send an omniscient world snapshot.
"""
from __future__ import annotations

import json
import re

from core.turns import digest

_ID = re.compile(r"integration-test-[a-z0-9-]{1,60}")


def _identity(value):
    return isinstance(value,str) and _ID.fullmatch(value) is not None


def _validate_packet(packet):
    if (not isinstance(packet,dict) or set(packet)!={"scope","run_id","recipient","actor","minute","report"}
        or packet["scope"]!="synthetic" or not _identity(packet["run_id"])
        or not _identity(packet["recipient"])
        or not isinstance(packet["actor"],str) or not packet["actor"].strip()
        or packet["actor"].strip()!=packet["actor"] or packet["actor"].lower()=="all"
        or type(packet["minute"]) is not int or packet["minute"]<0):
        raise ValueError("Invalid synthetic notice handoff")
    report=packet["report"]
    if (not isinstance(report,dict) or set(report)-{"contact"}!={"from","sent_minute","message_id","claim","evidence"}
        or not _identity(report["from"])
        or type(report["sent_minute"]) is not int
        or not 0<=report["sent_minute"]<=packet["minute"]
        or type(report["message_id"]) is not int or report["message_id"]<1
        or not isinstance(report["claim"],str) or not report["claim"].strip() or len(report["claim"])>8000
        or not isinstance(report["evidence"],str) or not report["evidence"].strip() or len(report["evidence"])>256):
        raise ValueError("Invalid delivered report")
    if "contact" in report:
        contact=report["contact"]
        if (not isinstance(contact,dict) or set(contact)!={"dispatch_id","author","courier","place","entrusted_minute","received_minute"}
            or not _identity(contact["dispatch_id"])
            or any(not isinstance(contact[x],str) or not contact[x].strip() or len(contact[x])>256
                   for x in ("author","courier","place"))
            or type(contact["entrusted_minute"]) is not int or type(contact["received_minute"]) is not int
            or not 0<=contact["entrusted_minute"]<=contact["received_minute"]==report["sent_minute"]<=packet["minute"]):
            raise ValueError("Invalid physical contact provenance")
    return packet


def export_received_report(binding, *, run_id, recipient, message_id, scope):
    """Export one actual arrival from the native recipient's retained digest.

    Only the explicitly mapped local actor can acquire it. A missing or
    evicted notice is rejected, not reconstructed from the global bus.
    The trusted caller supplies a unique stable synthetic timeline ID.
    """
    if scope!="synthetic" or not _identity(run_id) or not _identity(recipient) or type(message_id) is not int or message_id<1:
        raise ValueError("Synthetic report identity required")
    from integrations.adventure_transport import NoticeBinding
    if not isinstance(binding,NoticeBinding):
        raise TypeError("Expected original Transport binding")
    with binding.world.lock:
        actor=binding.recipient_entity(recipient)
        if actor is None:
            raise ValueError("Recipient has no approved local actor")
        matches=[]
        # Native rolling_digest uses newline and "- " as its separators.
        # Each rendered report is JSON, including escaped embedded newlines.
        for line in binding.received(recipient).split("\n"):
            if not line:
                continue
            if not line.startswith("- "):
                raise ValueError("Invalid native received digest")
            report=json.loads(line[2:])
            if report["message_id"]==message_id:
                matches.append(report)
        if len(matches)!=1:
            raise ValueError("Report not uniquely delivered to this recipient")
        packet=_validate_packet({"scope":scope,"run_id":run_id,
            "recipient":recipient,"actor":actor,"minute":binding.world.clock_minutes,
            "report":matches[0]})
        return {"packet":packet,"hash":digest(packet)}


def import_disclosure(envelope, *, scene, expected_run_id, scope):
    """Use Talemate's native disclosure API in a trusted isolated scene.

    No LLM required. Keep reported information attributed, not established
    external truth. Caller owns timeline/scene correspondence and coordinates
    persistence. Hash is integrity checking only, not sender authentication.
    """
    if scope!="synthetic" or not _identity(expected_run_id):
        raise ValueError("Canonical disclosure import not approved")
    if (not isinstance(envelope,dict) or set(envelope)!={"packet","hash"}
        or digest(envelope["packet"])!=envelope["hash"]):
        raise ValueError("Notice handoff changed")
    packet=_validate_packet(envelope["packet"])
    if packet["run_id"]!=expected_run_id:
        raise ValueError("Wrong timeline")
    from talemate.tale_mate import Scene
    from talemate.knowledge.mode import character_knowledge_enabled
    from talemate.knowledge.perspectives import add_disclosure
    if not isinstance(scene,Scene) or not character_knowledge_enabled(scene):
        raise ValueError("Expected isolated native Character Perspectives scene")
    actor=packet["actor"]
    if actor not in scene.character_data:
        raise ValueError("Mapped actor not in this scene")
    r=packet["report"]
    origin=f"edward-notice:{packet['run_id']}:{packet['recipient']}:{r['message_id']}"
    text=(f"Received report from {r['from']} (sent at world minute {r['sent_minute']}; "
          f"claim, not independently established fact): {r['claim']}\n"
          f"Source reference: {r['evidence']}")
    if "contact" in r:
        contact=r["contact"]
        text=(f"Report attributed to {contact['author']}, carried by {contact['courier']}, "
              f"entrusted at minute {contact['entrusted_minute']} and handed over at "
              f"{contact['place']} at minute {contact['received_minute']} "
              f"(claim, not independently established fact): {r['claim']}\n"
              f"Source reference: {r['evidence']}; dispatch: {contact['dispatch_id']}")
    previous=[d for d in (scene.knowledge.disclosures if scene.knowledge else ())
              if d.origin==origin]
    if previous:
        if len(previous)!=1 or previous[0].text!=text or previous[0].audience!=(actor,):
            raise ValueError("Conflicting prior disclosure for this report")
        return previous[0]
    # Do not put this into reader narration or shared history. The native
    # acquisition order is the scene's current boundary, not the send time.
    return add_disclosure(scene,text,[actor],origin=origin)
