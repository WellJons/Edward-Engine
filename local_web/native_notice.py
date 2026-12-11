"""Private native delivery handoff from a stopped approved web world.

Existing Concordia Transport establishes delivery. Existing Talemate
disclosure establishes the recipient perspective. No narrator or model
gets the world checkpoint. Detached rehearsal branches remain detached.
"""
import json
from core.turns import digest
from local_web import native_continuation as continuation
from integrations.adventure_talemate_knowledge import export_received_report,import_disclosure,_validate_packet
from integrations.adventure_turn_review import RUN
from integrations.adventure_agenda import _session
from scripts.native_session_rehearsal import close

def export(store,*,actor,session=None,factory=None):
    if not isinstance(actor,str) or not actor.strip():raise ValueError("Exact mapped actor required")
    if session is None:
        base=continuation.head(store);world=base["world"]
    else:
        base,_,world=continuation._read(store,session)
    restored=_session(world,factory)
    try:
        sim,_,_,notices,_=restored
        mapping=world["packet"]["notices"]["recipient_entities"]
        recipients=[r for r,a in mapping.items() if a==actor]
        if len(recipients)!=1:raise ValueError("Actor has no unique approved recipient channel")
        recipient=recipients[0]
        if notices.recipient_entity(recipient)!=actor or sim.ledger.clock_minutes!=world["packet"]["minute"]:
            raise ValueError("Restored delivery boundary differs")
        reports=[]
        for line in notices.received(recipient).splitlines():
            if not line.startswith("- "):raise ValueError("Invalid native retained report")
            ident=json.loads(line[2:])["message_id"]
            reports.append(export_received_report(notices,run_id=RUN,recipient=recipient,
                message_id=ident,scope="synthetic"))
        packet={"scope":"synthetic","head_pair":base["pair"],"world_hash":world["sha256"],
            "minute":world["packet"]["minute"],"actor":actor,"recipient":recipient,
            "branch":session["hash"] if session else None,"reports":reports,
            "canonical":False,"publication_allowed":False}
        result={"packet":packet,"hash":digest(packet)}
        checked(result,expected_actor=actor,expected_pair=base["pair"])
    finally:close(restored)
    continuation.unchanged(store,base)
    return result

def checked(package,*,expected_actor,expected_pair):
    if not isinstance(package,dict) or set(package)!={"packet","hash"} or digest(package["packet"])!=package["hash"]:
        raise ValueError("Changed delivered notice package")
    p=package["packet"]
    if (set(p)!={"scope","head_pair","world_hash","minute","actor","recipient","branch","reports","canonical","publication_allowed"}
        or p["scope"]!="synthetic" or p["canonical"] is not False or p["publication_allowed"] is not False
        or p["actor"]!=expected_actor or p["head_pair"]!=expected_pair
        or type(p["minute"]) is not int or p["minute"]<0
        or not isinstance(p["reports"],list) or len(p["reports"])>32):
        raise ValueError("Unexpected notice audience or world")
    import re
    if not isinstance(p["actor"],str) or not p["actor"].strip() or not isinstance(p["recipient"],str) or not re.fullmatch(r"integration-test-[a-z0-9-]{1,60}",p["recipient"]):
        raise ValueError("Invalid mapped notice recipient")
    for key in ("head_pair","world_hash","branch"):
        if key=="branch" and p[key] is None:continue
        if not isinstance(p[key],str) or not re.fullmatch(r"[a-f0-9]{64}",p[key]):
            raise ValueError("Invalid notice source boundary")
    seen=set()
    for r in p["reports"]:
        if not isinstance(r,dict) or set(r)!={"packet","hash"} or digest(r["packet"])!=r["hash"]:
            raise ValueError("Changed delivered report")
        v=_validate_packet(r["packet"])
        if (v["run_id"]!=RUN or v["actor"]!=p["actor"] or v["recipient"]!=p["recipient"] or v["minute"]!=p["minute"]
            or v["report"]["message_id"] in seen):
            raise ValueError("Report does not belong to exact recipient/boundary")
        seen.add(v["report"]["message_id"])
    return p

def mount(package,*,scene,expected_actor,expected_pair,expected_world,expected_branch,attest):
    """Trusted local handoff only; checksums do not authenticate a caller.

    This writes disclosures in a detached native scene, not the web archive.
    A failure discards that scene; do not attach it to a live timeline.
    """
    if attest is not True:raise ValueError("Trusted exact delivery review required")
    p=checked(package,expected_actor=expected_actor,expected_pair=expected_pair)
    if p["world_hash"]!=expected_world or p["branch"]!=expected_branch:
        raise ValueError("Notice is from another world boundary or branch")
    from talemate.tale_mate import Scene
    from talemate.knowledge.mode import character_knowledge_enabled
    if not isinstance(scene,Scene) or not character_knowledge_enabled(scene) or expected_actor not in scene.character_data:
        raise ValueError("Expected mapped actor in native perception scene")
    if scene.history or scene.archived_history or scene.layered_history or scene.shared_context or scene.agent_settings_link:
        raise ValueError("Expected detached notice-only scene")
    return [import_disclosure(r,scene=scene,expected_run_id=RUN,scope="synthetic") for r in p["reports"]]
