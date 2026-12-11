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


def qualify(model,embedder,*,fixture=False,long_recall=False,progress=None):
    from concordia.language_model.language_model import LanguageModel
    from concordia.typing.entity import free_action_spec,choice_action_spec
    from concordia.components.agent.memory import DEFAULT_MEMORY_COMPONENT_KEY
    from scripts.native_session_rehearsal import initial,close

    markers={actor:"EDCHECK_"+secrets.token_hex(8).upper() for actor in ACTORS}
    active=[None]
    lock=threading.Lock()
    metrics={actor:{"text_calls":0,"choice_calls":0,"embedding_calls":0,
                    "own_marker_in_prompt":False} for actor in ACTORS}

    def emit(event):
        if progress is not None:progress(event)

    def timed(kind,call):
        # Never log prompts, responses, private memory, or provider exceptions.
        actor=active[0] or "initialization"
        start=time.monotonic()
        emit(f"{actor} {kind} start")
        try:
            result=call()
        except BaseException:
            emit(f"{actor} {kind} failed {time.monotonic()-start:.3f}s")
            raise
        emit(f"{actor} {kind} done {time.monotonic()-start:.3f}s")
        return result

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
            out=timed("text",lambda:model.sample_text(prompt,**kwargs))
            audit(out,kind="result")
            return out
        def sample_choice(self,prompt,responses,**kwargs):
            audit(str(prompt)+str(responses),kind="choice_calls")
            out=timed("choice",lambda:model.sample_choice(prompt,responses,**kwargs))
            audit(out,kind="result")
            return out

    def audited_embedder(text):
        audit(text,kind="embedding_calls")
        return timed("embedding",lambda:embedder(text))

    started=time.monotonic()
    emit("initialization start")
    session=initial([],model=AuditedModel(),embedder=audited_embedder)
    emit(f"initialization done {time.monotonic()-started:.3f}s")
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
            emit(f"{actor} free action start")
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
            emit(f"{actor} free action done {time.monotonic()-start:.3f}s")
            options=("Inspect the local surroundings.","Wait and observe.")
            emit(f"{actor} choice action start")
            choice=npc.act(choice_action_spec(call_to_action=(
                "{name}, choose your own next local action from these options."),
                options=options,tag="diagnostic"))
            audit(choice,kind="result")
            if choice not in options:
                raise ValueError("Native choice did not match supplied options")
            emit(f"{actor} choice action done")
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
        emit("cleanup start")
        close(session)
        emit("cleanup done")


def worker(args):
    with contextlib.ExitStack() as stack:
        stack.enter_context(contextlib.redirect_stdout(sys.stderr))
        progress=None
        if args.progress_file:
            log=stack.enter_context(args.progress_file.open("x",encoding="utf-8",buffering=1))
            write_lock=threading.Lock()
            started=time.monotonic()
            def progress(event):
                with write_lock:
                    print(f"{time.monotonic()-started:9.3f}s {event}",file=log,flush=True)
            progress("worker start")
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
                           fixture=True,long_recall=args.long_recall,progress=progress)
        else:
            from integrations.concordia_local import factories,installed_profile
            profile=installed_profile(args.model,args.embedding_model)
            models,embedders=factories(args.model,args.embedding_model,cpu_embeddings=args.cpu_embeddings,telemetry=progress)
            result=qualify(models("diagnostic-native-world"),
                           embedders("diagnostic-native-world"),long_recall=args.long_recall,progress=progress)
            if installed_profile(args.model,args.embedding_model)!=profile:
                raise ValueError("Installed model artifacts changed during probe")
            result["model_profile"]=profile
            result["runtime_options"]={"cpu_embeddings":args.cpu_embeddings}
        if args.fixture:
            result["model_profile"]={"mode":"fixture"}
        if progress is not None:progress("worker completed")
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
    parser.add_argument("--cpu-embeddings",action="store_true",help="Diagnostic only: request CPU embedding inference")
    parser.add_argument("--progress-file",type=Path,help="New private timing log outside checkout; no prompts or model output")
    parser.add_argument("--out",type=Path,help="New private qualification receipt file; never overwrite")
    args=parser.parse_args()
    if args.fixture and (args.model or args.embedding_model or args.cpu_embeddings):
        parser.error("Choose fixture OR real model")
    if not args.fixture and (not args.model or not args.embedding_model):
        parser.error("Specify both already-installed local model names")
    if not 1<=args.timeout<=1800:
        parser.error("Invalid timeout")
    if args.progress_file:
        args.progress_file=args.progress_file.resolve()
        if args.progress_file.is_relative_to(ROOT.resolve()) or args.progress_file.exists():
            parser.error("Use a new progress file outside the checkout")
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
    if args.cpu_embeddings:cmd.append("--cpu-embeddings")
    if args.progress_file:
        cmd.extend(["--progress-file",str(args.progress_file)])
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
    if not args.fixture and result.get("runtime_options")!={"cpu_embeddings":args.cpu_embeddings}:
        raise RuntimeError("Probe runtime options mismatch")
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
