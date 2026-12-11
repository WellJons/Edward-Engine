"""Persistent PRIVATE macro-political change detection from original Deep Time.

The upstream civilization treaty ledger remains authoritative. Edward does
not mint treaties, elections, wars, sanctions or another polity simulation.
Only a synchronized native *public* civ.treaties publication is observed.
The technical receipt is NOT itself permission to tell Ed or any NPC.
"""
from __future__ import annotations

import copy
import json
from core.turns import digest

STATE_KEY="edward.macro.treaty.record_hash"
RECEIPT_KIND="native_macro_treaty_review"
FIELDS=("treaties","embargoes","breaches","caps","kinds")


def _publication(macro):
    """Read exactly what original Deep Time published, no private actor plans."""
    if not macro.treaties_enabled:
        return None
    macro._require_active()
    if macro.cycle!=macro.due_cycle():
        raise ValueError("Original macro cycle is not synchronized")
    bus=macro._context.bus
    msg=bus.latest("civ.treaties")
    tick=bus.latest("world.tick")
    if (msg is None or tick is None
        or msg.source!="civilization" or tick.source!="world"
        or json.loads(tick.payload).get("tick")!=macro.cycle):
        raise ValueError("Missing original current native treaty publication")
    try:
        actual=json.loads(msg.payload)
        selected={k:actual[k] for k in FIELDS}
        # Only the native public projection; future offers and private
        # intentions are excluded by the source publication itself.
        if (not all(isinstance(selected[k],list) for k in ("treaties","embargoes"))
            or not isinstance(selected["breaches"],(list,dict))
            or not isinstance(selected["caps"],(list,dict))
            or not isinstance(selected["kinds"],(list,dict))):
            raise ValueError("Malformed native treaty publication")
        result=digest(selected)
    except (ValueError,TypeError,KeyError) as exc:
        raise ValueError("Invalid native public treaty projection") from exc
    return {"cycle":macro.cycle,"source_seq":msg.seq,
            "record_hash":result,
            "counts":{"treaties":len(selected["treaties"]),
                      "embargoes":len(selected["embargoes"]),
                      "breaches":len(selected["breaches"])}}


def scan_session(session, *, scope):
    """Offer a real change in native macro treaties, not an imaginary pact."""
    from integrations.adventure_macro import MacroBinding
    if (scope!="synthetic" or len(session)!=5
        or not isinstance(session[4],MacroBinding)):
        raise ValueError("Native synthetic macro treaty profile required")
    sim,_,_,_,macro=session
    w=sim.ledger
    with w.lock:
        if macro.world is not w:
            raise ValueError("Mismatched original macro treaty world")
        current=_publication(macro)
        if current is None:
            return None
        facts=w.to_dict()["world_facts"]
        before=facts.get(STATE_KEY)
        if before is not None and (not isinstance(before,str) or len(before)!=64):
            raise ValueError("Invalid retained macro treaty state")
        # A previously retained technical receipt must match the fact when
        # still present; when original 2000-entry log rolls over, the
        # checkpointed fact remains the compact native state marker.
        for entry in reversed(w.get_narrative_log()):
            if entry["kind"]!=RECEIPT_KIND:
                continue
            if entry["actor"]!="StoryDirector":
                raise ValueError("Native macro treaty receipt authority mismatch")
            historical=json.loads(entry["text"])
            if before!=historical.get("record_hash"):
                raise ValueError("Retained treaty fact and original journal disagree")
            break
        if before==current["record_hash"]:
            return None
        packet={"scope":scope,"cycle":current["cycle"],
                "source_seq":current["source_seq"],
                "record_hash":current["record_hash"],
                "previous_hash":before,"counts":current["counts"],
                "status":"private_macro_change","publication_allowed":False}
        return {"packet":packet,"hash":digest(packet)}


def stage(base, offer, *, reviewer, scope, factory=None):
    """Stage only a hashed technical observation on a disposable Adventure fork."""
    from integrations.adventure_checkpoint import restore
    from integrations.adventure_turn_review import model_profile
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    if (scope!="synthetic" or model_profile(base["packet"])!={"mode":"fixture"}
        or not isinstance(reviewer,str) or not 10<=len(reviewer.strip())<=500
        or not isinstance(offer,dict)):
        raise ValueError("Independent review of real native macro publication required")
    session=restore(copy.deepcopy(base),
        factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        w=session[0].ledger
        with w.lock:
            current=scan_session(session,scope=scope)
            if current is None or offer!=current:
                raise ValueError("Original treaty publication was changed or already reviewed")
            info=current["packet"]
            receipt={"cycle":info["cycle"],"source_seq":info["source_seq"],
                "record_hash":info["record_hash"],
                "previous_hash":info["previous_hash"],
                "counts":copy.deepcopy(info["counts"]),
                "minute":w.clock_minutes,"reviewer":reviewer}
            w.set_world_fact(STATE_KEY,info["record_hash"])
            w.append_narrative_entry(kind=RECEIPT_KIND,actor="StoryDirector",
                location_id="offscreen_macro:treaties",
                text=json.dumps(receipt,sort_keys=True,ensure_ascii=False))
        packet={"scope":scope,"base":base["sha256"],
                "world":snapshot(session),"receipt":receipt,
                "status":"candidate_needs_director_review",
                "publication_allowed":False}
        return {"packet":packet,"hash":digest(packet)}
    finally:
        close(session)
