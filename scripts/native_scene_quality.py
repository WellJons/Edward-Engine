"""Director-side synthetic saga quality workflow, using existing native files.

This is not a model reviewer. Supply a trusted explicit assessment of the
actual draft and its source; rejected scenes cannot be published here.
All private inputs and receipts remain director-side.
"""
import argparse
import json
from integrations.adventure_scene_quality import (prepare,prepare_next,review,readout,
    turning_points_from_world,propose_model_assessment)
from scripts.native_turn import read,write_new


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("prepare")
    p.add_argument("--context",required=True)
    p.add_argument("--inputs",required=True,help="Witnesses, motifs, previous pressure and recent modes")
    p.add_argument("--previous-context")
    p.add_argument("--previous-brief")
    p.add_argument("--previous-receipt")
    p.add_argument("--world",help="Private approved native world checkpoint for exact turning-point receipts")
    p.add_argument("--out",required=True)
    r=sub.add_parser("review")
    for field in ("context","brief","draft","assessment","out"):
        r.add_argument("--"+field,required=True)
    m=sub.add_parser("model-assess",help="Read-only critic in separate local native model process")
    for field in ("context","brief","draft","plan","model","out"):
        m.add_argument("--"+field,required=True)
    s=sub.add_parser("readout")
    for field in ("pair","context","brief","receipt","out"):
        s.add_argument("--"+field,required=True)
    a=parser.parse_args()
    context=read(a.context)
    if a.command=="prepare":
        inputs=read(a.inputs)
        points=turning_points_from_world(context,read(a.world)) if a.world else []
        previous=[a.previous_context,a.previous_brief,a.previous_receipt]
        if any(previous):
            if not all(previous) or set(inputs)!={"witnesses","motifs"}:
                parser.error("Continuation needs all prior review files and only new witness/motif inputs")
            result=prepare_next(context,previous_context=read(previous[0]),
                previous_brief=read(previous[1]),previous_receipt=read(previous[2]),
                turning_points=points,**inputs)
        else:
            if set(inputs)!={"witnesses","motifs","previous_pressure","recent_modes"}:
                parser.error("Explicit bootstrap direction inputs required")
            if context["packet"]["prior"]:
                parser.error("Existing history requires the prior quality review for continuation")
            result=prepare(context,turning_points=points,**inputs)
        status="director_brief"
    elif a.command=="review":
        result=review(context,read(a.brief),read(a.draft),**read(a.assessment))
        status=result.get("status",result.get("packet",{}).get("status"))
    elif a.command=="model-assess":
        from integrations.concordia_local import installed_profile,local_endpoint,_tag
        from concordia.contrib.language_models.ollama.ollama_model import OllamaLanguageModel
        import ollama
        # The critic does not need an embedding model. Verify the one
        # installed artifact before and after the read-only request.
        profile=installed_profile(a.model,a.model)
        model=OllamaLanguageModel(_tag(a.model),system_message=
            "Act as a critical editor. Return only the requested JSON, not prose.")
        model._client=ollama.Client(host=local_endpoint(),timeout=180)
        plan=read(a.plan)
        if set(plan)!={"direction","continuity"}:
            raise ValueError("Expected reviewed direction and continuity plan")
        result=propose_model_assessment(context,read(a.brief),read(a.draft),
            model=model,scope="synthetic",**plan)
        if installed_profile(a.model,a.model)!=profile:
            raise ValueError("Local critic artifact changed during review")
        status=result["packet"]["status"]
    else:
        result=readout(read(a.pair),context,read(a.brief),read(a.receipt))
        status=result["status"]
    write_new(a.out,result)
    print(json.dumps({"status":status},ensure_ascii=False))


if __name__=="__main__":
    main()
