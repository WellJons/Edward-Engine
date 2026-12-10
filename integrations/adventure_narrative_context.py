"""Bounded viewer-only continuation packet from a sealed approved session.

No world save, arbitrary history text, private knowledge, or model draft is
accepted into this projection. Native Talemate perspective history performs
budget selection in the isolated renderer.
"""
from __future__ import annotations

import copy
from core.turns import digest
from integrations.adventure_talemate_scene import checked_turn
from integrations.adventure_talemate_checkpoint import _session_turns,validate_session,MAX_SESSION_TURNS
from integrations.adventure_turn_review import validate_approval


def export_context(candidate,approval,*,base):
    r=validate_approval(candidate,approval,base)
    prior=validate_session(base)["turns"] if base is not None else []
    packet=copy.deepcopy({"scope":"synthetic","turn":r["turn"],"prior":prior})
    result={"packet":packet,"hash":digest(packet)}
    checked_context(result)
    return result


def checked_context(envelope):
    if (not isinstance(envelope,dict) or set(envelope)!={"packet","hash"}
        or digest(envelope["packet"])!=envelope["hash"]):
        raise ValueError("Narrative context integrity mismatch")
    p=envelope["packet"]
    if (not isinstance(p,dict) or set(p)!={"scope","turn","prior"}
        or p["scope"]!="synthetic" or not isinstance(p["prior"],list)
        or len(p["prior"])>=MAX_SESSION_TURNS):
        raise ValueError("Invalid bounded viewer narrative context")
    _session_turns([*p["prior"],p["turn"]])
    return p


def populate_history(scene,prior):
    """Reuse native exact source archive and original time/perspective APIs.

    Detached read-only scene has only prior approved visible sources. Its
    history is never the active renderer scene or an independent save.
    """
    from integrations.adventure_talemate_checkpoint import (
        archive_reviewed_source,_append_entries,_time_message,
    )
    from talemate.scene_message import TimePassageMessage
    from talemate.knowledge.perspectives import set_source_perspectives
    if not prior:
        return
    packets=_session_turns(prior)
    archive_reviewed_source(scene,prior[0],scope="synthetic")
    for i,p in enumerate(packets[1:],1):
        previous=packets[i-1]
        if p["minute"]>previous["minute"]:
            text=_time_message(previous,p)
            msg=TimePassageMessage(message=text,ts=(p["minute"]-previous["minute"])*60,
                source="edward-adventure",present=[p["viewer"]])
            scene.insert_message_at(len(scene.history),msg)
            set_source_perspectives(scene,"message",msg.id,
                [{"audience":[p["viewer"]],"status":"ready","text":text}])
        _append_entries(scene,prior[i],p)
