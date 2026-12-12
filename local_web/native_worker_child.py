"""Single disposable native Adventure proposal process, no canonical writes."""
import argparse
import json
from pathlib import Path
from scripts.native_turn import propose,propose_world,propose_astra_world,write_new,NativeProposalRejected
from integrations.adventure_turn_review import WorldContinuationRequiresReview

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",required=True,type=Path);p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    request=json.loads(a.input.read_text(encoding="utf-8"))
    if set(request)-{"preparation","astra_bridge","astra_request","destination","story_context_version","style_profile","arc_anchors","combat_catalog"}!={"action","base","model","embedding_model"}:raise ValueError("Invalid local proposal input")
    if ("astra_bridge" in request)!=("astra_request" in request):raise ValueError("Incomplete Astra request")
    if "story_context_version" in request and (type(request["story_context_version"]) is not int or request["story_context_version"] not in (1,2) or not request.get("astra_bridge")):
        raise ValueError("Invalid story context version")
    if "style_profile" in request:
        from providers.astra.style_feedback import validated_profile
        if not request.get("astra_bridge"):raise ValueError("Style feedback requires Astra")
        validated_profile(request["style_profile"])
    if "arc_anchors" in request:
        from providers.astra.native_storycraft import checked_anchor_refs
        if not request.get("astra_bridge") or not request.get("base"):raise ValueError("Historical source references require an existing Astra story")
        checked_anchor_refs(request["arc_anchors"])
    combat_catalog=()
    if "combat_catalog" in request:
        from integrations.adventure_combat_catalog import decode_catalog
        if request["action"] is None or request.get("story_context_version")!=2 or not request.get("astra_bridge"):
            raise ValueError("Combat catalog requires synthetic player story action")
        combat_catalog=decode_catalog(request["combat_catalog"])
    if "destination" in request:
        from local_web.story_routes import resolve
        if request["action"] is None or not request.get("astra_bridge") or resolve(request["base"],request["action"])["id"]!=request["destination"]:
            raise ValueError("Expected exact explicit Astra route selection")
    if request["action"] is None:
        try:
            if request.get("astra_bridge"):
                if request.get("preparation") is not None or request["model"] is not None or request["embedding_model"] is not None:
                    raise WorldContinuationRequiresReview("specialist_review_required")
                result=propose_astra_world(base=request["base"],astra_bridge=request["astra_bridge"],astra_request=request["astra_request"],style_profile=request.get("style_profile"),arc_anchors=request.get("arc_anchors",()))
            else:
                result=propose_world(base=request["base"],preparation=request.get("preparation"),model_name=request["model"],embedding_model=request["embedding_model"])
        except WorldContinuationRequiresReview as exc:
            # Never include private actor names, agenda details or prompts.
            write_new(a.out,{"proposal_blocked":exc.code});return
    else:
        try:result=propose(request["action"],base=request["base"],model_name=request["model"],embedding_model=request["embedding_model"],preparation=request.get("preparation"),destination=request.get("destination"),story_context_version=request.get("story_context_version",0),style_profile=request.get("style_profile"),arc_anchors=request.get("arc_anchors",()),combat_catalog=combat_catalog,**({"astra_bridge":request["astra_bridge"],"astra_request":request["astra_request"]} if "astra_bridge" in request else {}))
        except NativeProposalRejected as exc:
            write_new(a.out,{"proposal_rejected":exc.code});return
    if request.get("preparation") is not None:
        from integrations.adventure_preparation import verify_native_memory
        verify_native_memory(request["base"],request["preparation"],result["packet"]["world"])
    write_new(a.out,result)

if __name__=="__main__":main()
