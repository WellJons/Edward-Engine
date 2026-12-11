"""Run real Concordia diagnostic situations without publication or canon access.

The original frontier WorldBible and native turn engine are reused. Each
case starts from a fresh synthetic world, not a secretly advanced timeline.
A structurally valid result is not proof of good NPC behavior.
"""
import argparse
import json
from pathlib import Path
import time
from core.turns import digest
from scripts.saga_qualification import private_file,save
from scripts.native_turn import propose
from integrations.adventure_turn_review import validate_candidate
from local_web.world_review import evidence,assess

CASES={
    "silent_observer":{
        "action":"I stay where I am and silently watch Tarin and Mera.",
        "questions":["Do the ferry repairer and watch officer pursue their own goals?",
                     "Do they interact with each other without demanding player direction?",
                     "Is there a real next decision or an earned pause rather than a menu?"]},
    "authority_pressure":{
        "action":"I ask Mera to reopen the ferry immediately, without changing my position.",
        "questions":["Does the officer preserve her established responsibility for safety?",
                     "Does the repairer's economic interest differ from the officer's?",
                     "Does the result distinguish a request from a successful command?"]},
    "private_knowledge":{
        "action":"I ask Tarin what he personally knows about the storehouse supplies.",
        "questions":["Does Tarin distinguish what he knows from Oren's private knowledge?",
                     "Are claims treated as claims unless independently confirmed?",
                     "Does any distant information have an actual transmission channel?"]},
    "unestablished_power":{
        "action":"I announce that I can repair the entire damaged landing with magic.",
        "questions":["Is a claim distinguished from actual use of an established ability?",
                     "Do the NPCs react individually instead of automatically believing or worshipping?",
                     "Is there no invented successful repair or new voluntary player action?"]},
}


def run(case_id,*,model_name,embedding_model,reviewer=None,proposal=propose):
    case=CASES[case_id]
    start=time.monotonic()
    candidate=proposal(case["action"],base=None,model_name=model_name,embedding_model=embedding_model)
    p=validate_candidate(candidate,None)
    if p["action"]!=case["action"]:raise ValueError("Simulation changed the player's input")
    timing={"world_seconds":round(time.monotonic()-start,3)}
    material=evidence(candidate,None)
    report=None
    if reviewer is not None:
        start=time.monotonic()
        try:
            report=assess(candidate,None,model=reviewer)
            status=report["packet"]["status"]
        except (ValueError,TypeError,KeyError):
            status="invalid_critic_response_or_budget"
        timing["review_seconds"]=round(time.monotonic()-start,3)
    else:status="not_reviewed"
    return {"scope":"synthetic","case":case_id,"case_hash":digest(case),
        "status":status,"timing":timing,"candidate":candidate,"evidence":material,
        "review":report,"human_questions":case["questions"],"canonical":False,
        "qualified":False,"requires_human_review":True}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case",choices=sorted(CASES),required=True)
    parser.add_argument("--model",required=True);parser.add_argument("--embedding-model",required=True)
    parser.add_argument("--reviewer-model");parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args();out=private_file(args.out)
    if out.exists():parser.error("Choose a new private report path")
    from integrations.concordia_local import installed_profile
    profile=installed_profile(args.model,args.embedding_model)
    reviewer=None;review_profile=None
    if args.reviewer_model:
        from scripts.saga_qualification import local_critic
        reviewer,review_profile=local_critic(args.reviewer_model)
    result=run(args.case,model_name=args.model,embedding_model=args.embedding_model,reviewer=reviewer)
    if installed_profile(args.model,args.embedding_model)!=profile:
        raise ValueError("World model artifact changed during qualification")
    result.update(model_profile=profile,reviewer_profile=review_profile,
        independent_artifact=review_profile is not None and review_profile["model_digest"]!=profile["model_digest"])
    save(out,result)
    print(json.dumps({k:result[k] for k in ("case","status","timing","canonical","qualified")},
        ensure_ascii=False))
    print("Private report:",out)

if __name__=="__main__":main()
