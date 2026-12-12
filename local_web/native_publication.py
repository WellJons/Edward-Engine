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

def prepare_publication(bundle,*,base,action,previous=None):
    from integrations.adventure_turn_review import validate_approval
    from integrations.adventure_talemate_checkpoint import validate_session,validate_segment_extension
    from integrations.adventure_talemate_scene import approved_readout
    required={"candidate","approval","pair","narrative","reference"}
    if not isinstance(bundle,dict) or not required<=set(bundle) or set(bundle)-required-{"quality"}:
        raise ValueError("Exact reviewed native publication bundle required")
    # All source material stays local, including private scene/agent memory.
    raw=encode(bundle)
    if len(raw.encode("utf-8"))>64*1024*1024:
        raise ValueError("Private rehearsal bundle exceeds supported size")
    candidate,approval,pair=(bundle[k] for k in ("candidate","approval","pair"))
    checked=validate_approval(candidate,approval,base)
    data=validate_segment_extension(pair,base)
    old=validate_session(base)["turns"] if base is not None else []
    if (data["world"]!=candidate["packet"]["world"]
        or data["turns"]!=[*old,checked["turn"]]
        or candidate["packet"]["action"]!=action):
        raise ValueError("Native publication does not match the exact queued action and prior save")
    if previous is not None and "quality" in previous and "quality" not in bundle:
        raise ValueError("Cannot downgrade established saga quality chain")
    if "quality" in bundle:
        from local_web.native_quality import validate_quality
        if previous is not None and previous["pair"]!=base:
            raise ValueError("Quality predecessor differs from native base")
        readout=validate_quality(bundle,base=base,previous=previous)
    else:
        readout=approved_readout(pair,bundle["narrative"])
    if readout["player_action"]!=action or readout["scope"]!="synthetic":
        raise ValueError("Narrative readout differs from queued human action")
    ref=bundle["reference"]
    public=world_packet(ref)
    if ref["source"]=="Текущий тестовый мир Concordia":
        from local_web.native_review import fixture_reference
        from local_web.story_routes import scene_reference,PHYSICAL_PROJECTION
        turn=data["turns"][-1]
        version=2 if ref["reviewer"]==PHYSICAL_PROJECTION else 1
        if ref!=scene_reference(pair,turn,fixture_reference(turn),version=version):
            raise ValueError("Story scene projection differs from committed native state")
    if (ref["scope"]!="fixture" or ref["hero"]["name"]!=data["turns"][-1]["packet"]["viewer"]):
        raise ValueError("Native rehearsal requires matching explicitly synthetic public reference")
    # Only reviewed prose blocks, not raw journal/IDs/private checkpoint,
    # are used as chat text. World-reference content still requires trusted
    # semantic review; a hash does not prove that secrets were omitted.
    reply=message("\n\n".join(b["text"] for b in readout["blocks"]))
    return {"bundle_digest":sha256(raw.encode("utf-8")).hexdigest(),"pair_digest":pair["sha256"],
        "revision":readout["revision"],"reply":reply,"world":public,"private_json":raw}
