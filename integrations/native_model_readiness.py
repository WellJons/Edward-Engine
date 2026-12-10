"""Private native-model qualification gate; no canonical activation.

Two actual probe receipts on identical installed artifacts are required.
Independent semantic review is explicit and not inferred from a hash or
a marker match. No external provider isolation claim, no model pull.
"""
from core.turns import digest
from integrations.adventure_turn_review import model_profile

def _probe(receipt,long_recall):
    if (not isinstance(receipt,dict) or set(receipt)!={"packet","hash"}
        or digest(receipt["packet"])!=receipt["hash"]):
        raise ValueError("Exact sealed native probe receipt required")
    p=receipt["packet"]
    if (p["scope"]!="synthetic" or p["status"]!="passed"
        or p["long_recall"] is not long_recall or p["world_advanced"] is not False
        or p["semantic_quality"]!="requires_review" or p["provider_isolation_proven"] is not False):
        raise ValueError("Expected bounded completed native probe")
    profile=model_profile({"diagnostic_model_mode":p["model_mode"],
        "diagnostic_model_profile":p["model_profile"]})
    if profile["mode"]!="local_ollama":
        raise ValueError("Fixture results cannot qualify a real model")
    if (not isinstance(p["actors"],list) or [a["actor"] for a in p["actors"]]!=["Tarin","Mera"]
        or any(a["private_recall"] is not True or a["old_recall"] is not long_recall
            or a["valid_choice"] is not True or not a["metrics"]["own_marker_in_prompt"]
            or not isinstance(a["sample"],str) or not a["sample"].strip()
            for a in p["actors"])):
        raise ValueError("Native actor recall/choice checks incomplete")
    return profile

def review_probes(recent,long,*,review,scope):
    """Review actual samples, then bind result to exact installed artifacts.

    Only memory/choice qualification; not an approval of narrative quality,
    world autonomy, provider isolation, or canon migration.
    """
    if scope!="synthetic":
        raise ValueError("Canonical activation disabled")
    a,b=_probe(recent,False),_probe(long,True)
    if a!=b:
        raise ValueError("Model or embedding artifacts differ between probes")
    if (not isinstance(review,dict) or set(review)!={"recent_hash","long_hash","reviewer","accepted","evidence"}
        or review["recent_hash"]!=recent["hash"] or review["long_hash"]!=long["hash"]
        or review["accepted"] is not True or not isinstance(review["reviewer"],str)
        or not review["reviewer"].strip() or len(review["reviewer"])>256
        or not isinstance(review["evidence"],str) or not review["evidence"].strip()
        or len(review["evidence"])>2000):
        raise ValueError("Independent review of both exact probe samples required")
    packet={"scope":scope,"profile":a,"recent":recent["hash"],"long":long["hash"],
        "review_hash":digest(review),"status":"native_memory_and_choice_reviewed",
        "semantic_story_quality_proven":False,"provider_isolation_proven":False,
        "canonical_activation_allowed":False}
    return {"packet":packet,"hash":digest(packet)}
