"""Private native rehearsal publication, not canonical game activation.

Reuse the existing Adventure/Talemate approval and narrative readout.
No provider execution, automatic approval or independent world generator.
"""
import json
from hashlib import sha256
from local_web.store import message
from local_web.world import packet as world_packet

def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)

def prepare_publication(bundle,*,base,action):
    from integrations.adventure_turn_review import validate_approval
    from integrations.adventure_talemate_checkpoint import validate_session
    from integrations.adventure_talemate_scene import approved_readout
    if not isinstance(bundle,dict) or set(bundle)!={"candidate","approval","pair","narrative","reference"}:
        raise ValueError("Exact reviewed native publication bundle required")
    # All source material stays local, including private scene/agent memory.
    raw=encode(bundle)
    if len(raw.encode("utf-8"))>64*1024*1024:
        raise ValueError("Private rehearsal bundle exceeds supported size")
    candidate,approval,pair=(bundle[k] for k in ("candidate","approval","pair"))
    checked=validate_approval(candidate,approval,base)
    data=validate_session(pair)
    old=validate_session(base)["turns"] if base is not None else []
    if (data["world"]!=candidate["packet"]["world"]
        or data["turns"]!=[*old,checked["turn"]]
        or candidate["packet"]["action"]!=action):
        raise ValueError("Native publication does not match the exact queued action and prior save")
    readout=approved_readout(pair,bundle["narrative"])
    if readout["player_action"]!=action or readout["scope"]!="synthetic":
        raise ValueError("Narrative readout differs from queued human action")
    ref=bundle["reference"]
    public=world_packet(ref)
    if (ref["scope"]!="fixture" or ref["hero"]["name"]!=data["turns"][-1]["packet"]["viewer"]):
        raise ValueError("Native rehearsal requires matching explicitly synthetic public reference")
    # Only reviewed prose blocks, not raw journal/IDs/private checkpoint,
    # are used as chat text. World-reference content still requires trusted
    # semantic review; a hash does not prove that secrets were omitted.
    reply=message("\n\n".join(b["text"] for b in readout["blocks"]))
    return {"bundle_digest":sha256(raw.encode("utf-8")).hexdigest(),"pair_digest":pair["sha256"],
        "revision":readout["revision"],"reply":reply,"world":public,"private_json":raw}
