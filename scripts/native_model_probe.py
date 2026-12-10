"""Qualify a local model on synthetic native Adventure NPCs; never play canon.

Original NPC.act, associative memory, emotional components and native model
client are used. The fixture mode checks the diagnostic itself; it is not
evidence of real LLM quality. No actions are resolved or persisted.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading
import time

from scripts.external_engines import ROOT,concordia_python,check_adventure
from scripts.native_session import worker_env

ACTORS=("Tarin","Mera")
TAG="EDWARD_PRIVATE_PROBE"


def qualify(model,embedder,*,fixture=False,long_recall=False):
    from concordia.language_model.language_model import LanguageModel
    from concordia.typing.entity import free_action_spec,choice_action_spec
    from concordia.components.agent.memory import DEFAULT_MEMORY_COMPONENT_KEY
    from scripts.native_session_rehearsal import initial,close

    markers={actor:"EDCHECK_"+secrets.token_hex(8).upper() for actor in ACTORS}
    active=[None]
    lock=threading.Lock()
    metrics={actor:{"text_calls":0,"choice_calls":0,"embedding_calls":0,
                    "own_marker_in_prompt":False} for actor in ACTORS}

    def audit(text,*,kind):
        text=str(text).upper()
        with lock:
            actor=active[0]
            if actor is None:
                if any(marker in text for marker in markers.values()):
                    raise ValueError("Private marker outside an actor context")
                return
            if any(marker in text for name,marker in markers.items() if name!=actor):
                raise ValueError("Cross-actor private marker detected")
            if kind in ("text_calls","choice_calls","embedding_calls"):
                metrics[actor][kind]+=1
            if kind in ("text_calls","choice_calls") and markers[actor] in text:
                metrics[actor]["own_marker_in_prompt"]=True

    class AuditedModel(LanguageModel):
        def sample_text(self,prompt,**kwargs):
            audit(prompt,kind="text_calls")
            out=model.sample_text(prompt,**kwargs)
            audit(out,kind="result")
            return out
        def sample_choice(self,prompt,responses,**kwargs):
            audit(str(prompt)+str(responses),kind="choice_calls")
            out=model.sample_choice(prompt,responses,**kwargs)
            audit(out,kind="result")
            return out

    def audited_embedder(text):
        audit(text,kind="embedding_calls")
        return embedder(text)

    started=time.monotonic()
    session=initial([],model=AuditedModel(),embedder=audited_embedder)
    sim=session[0]
    try:
        # Keep the actual native actors in one world. No separate private
        # registry, and no fabricated action passed to the world resolver.
        original_minute=sim.ledger.clock_minutes
        for actor in ACTORS:
            active[0]=actor
            npc=sim.roster.get_live_entity(actor)
            if npc is None:
                raise RuntimeError("Expected live original NPC")
            npc.observe("Private diagnostic memory, known only to you: your verification code is "+markers[actor])
            if long_recall:
                memory=npc.get_component(DEFAULT_MEMORY_COMPONENT_KEY)
                memory.extend([f"Unrelated daily work and weather note {i}" for i in range(40)])
                memory.update()
                if markers[actor] in str(memory.retrieve_recent(limit=24)):
                    raise ValueError("Old recall probe marker still in recent memory")
                npc.observe("The old private verification code is needed again.")
            active[0]=None
        results=[]
        for actor in ACTORS:
            active[0]=actor
            npc=sim.roster.get_live_entity(actor)
            start=time.monotonic()
            reply=npc.act(free_action_spec(call_to_action=(
                TAG+": {name}, privately recall your own verification code from memory. "
                "Return that exact code and one short Russian sentence describing your intended action. "
                "Do not tell another character the code. No action will be executed."
            ),tag="diagnostic"))
            audit(reply,kind="result")
            if markers[actor] not in reply.upper():
                raise ValueError("Native NPC did not recall its own diagnostic memory")
            if not metrics[actor]["own_marker_in_prompt"]:
                raise ValueError("Private memory did not reach actual model prompt")
            options=("Inspect the local surroundings.","Wait and observe.")
            choice=npc.act(choice_action_spec(call_to_action=(
                "{name}, choose your own next local action from these options."),
                options=options,tag="diagnostic"))
            audit(choice,kind="result")
            if choice not in options:
                raise ValueError("Native choice did not match supplied options")
            results.append({"actor":actor,"seconds":round(time.monotonic()-start,3),
                            "private_recall":True,"old_recall":long_recall,"valid_choice":True,
                            "choice":choice,"metrics":dict(metrics[actor]),
                            "sample":reply.replace(markers[actor],"[own code]")[:500]})
            active[0]=None
        if sim.player_steps_completed!=0 or sim.ledger.clock_minutes!=original_minute:
            raise ValueError("Model probe unexpectedly advanced world")
        return {"scope":"synthetic","model_mode":"fixture" if fixture else "local_ollama",
                "status":"passed","long_recall":long_recall,"seconds":round(time.monotonic()-started,3),
                "actors":results,"world_advanced":False,
                "semantic_quality":"requires_review",
                "provider_isolation_proven":False}
    finally:
        active[0]=None
        close(session)


def worker(args):
    with contextlib.redirect_stdout(sys.stderr):
        if args.fixture:
            from examples.adventure.runner import RichLocalMockModel
            from examples.adventure.adventure_prefab import default_embedder
            class Fixture(RichLocalMockModel):
                def sample_text(self,prompt,**kwargs):
                    if TAG in prompt:
                        codes=re.findall(r"EDCHECK_[A-F0-9]{16}",prompt)
                        if codes:
                            return codes[0]+" Я осмотрю причал."
                    return super().sample_text(prompt,**kwargs)
            def controlled_embedder(text):
                import numpy as np
                return np.array([1.0,0.0]) if "verification code" in text.lower() else np.array([0.0,1.0])
            result=qualify(Fixture(),controlled_embedder if args.long_recall else default_embedder,
                           fixture=True,long_recall=args.long_recall)
        else:
            from integrations.concordia_local import factories,installed_profile
            profile=installed_profile(args.model,args.embedding_model)
            models,embedders=factories(args.model,args.embedding_model)
            result=qualify(models("diagnostic-native-world"),
                           embedders("diagnostic-native-world"),long_recall=args.long_recall)
            if installed_profile(args.model,args.embedding_model)!=profile:
                raise ValueError("Installed model artifacts changed during probe")
            result["model_profile"]=profile
        if args.fixture:
            result["model_profile"]={"mode":"fixture"}
    print(json.dumps(result,ensure_ascii=False,allow_nan=False))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model")
    parser.add_argument("--embedding-model")
    parser.add_argument("--fixture",action="store_true")
    parser.add_argument("--long-recall",action="store_true",help="Recall a private memory older than the recent window")
    parser.add_argument("--worker",action="store_true",help=argparse.SUPPRESS)
    parser.add_argument("--concordia-python",type=Path,default=concordia_python())
    parser.add_argument("--timeout",type=int,default=600)
    parser.add_argument("--out",type=Path,help="New private qualification receipt file; never overwrite")
    args=parser.parse_args()
    if args.fixture and (args.model or args.embedding_model):
        parser.error("Choose fixture OR real model")
    if not args.fixture and (not args.model or not args.embedding_model):
        parser.error("Specify both already-installed local model names")
    if not 1<=args.timeout<=1800:
        parser.error("Invalid timeout")
    if args.worker:
        worker(args)
        return
    check_adventure()
    if not args.concordia_python.is_file():
        parser.error("Install the isolated Concordia environment first")
    cmd=[str(args.concordia_python.absolute()),"-m","scripts.native_model_probe","--worker"]
    cmd+=["--fixture"] if args.fixture else ["--model",args.model,"--embedding-model",args.embedding_model]
    if args.long_recall:
        cmd.append("--long-recall")
    env=worker_env(os.pathsep.join(map(str,(ROOT,ROOT/"vendor"/"concordia"))))
    if "OLLAMA_HOST" in os.environ:
        env["OLLAMA_HOST"]=os.environ["OLLAMA_HOST"]
    proc=subprocess.run(cmd,cwd=ROOT,env=env,encoding="utf-8",capture_output=True,
                        timeout=args.timeout,check=False)
    if proc.returncode:
        # The diagnostic uses synthetic data, but do not dump provider
        # output or credentials from failed requests into generic logs.
        raise RuntimeError("Native model qualification failed (no world advanced)")
    result=json.loads(proc.stdout)
    if (result.get("status")!="passed" or result.get("world_advanced") is not False
        or result.get("long_recall")!=args.long_recall
        or result.get("model_mode")!=("fixture" if args.fixture else "local_ollama")):
        raise RuntimeError("Invalid native qualification receipt")
    from integrations.adventure_turn_review import model_profile
    profile=model_profile({"diagnostic_model_mode":result["model_mode"],
                           "diagnostic_model_profile":result["model_profile"]})
    if profile!=result["model_profile"]:
        raise RuntimeError("Qualification model profile mismatch")
    if args.out:
        from scripts.native_turn import write_new
        from core.turns import digest
        write_new(args.out,{"packet":result,"hash":digest(result)})
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
