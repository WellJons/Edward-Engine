"""Single foreground launcher for the isolated native rehearsal site and worker."""
import argparse
import getpass
import os
from pathlib import Path
import subprocess
import sys
import time
from local_web.store import Store
from local_web.server import process_lock
from local_web.native_worker import policy,ROOT
from scripts.native_session import worker_env

def commands(a):
    config=policy(python=a.concordia_python,model=a.model,embedding=a.embedding_model,bridge=a.astra_bridge)
    server=[sys.executable,"-m","local_web.server","--data",str(a.data.resolve()),"--port",str(a.port)]
    if a.lan:server.append("--lan")
    worker=[sys.executable,"-m","local_web.native_worker","--data",str(a.data.resolve()),"--concordia-python",config["python"]]
    if a.model:worker.extend(["--model",a.model,"--embedding-model",a.embedding_model])
    else:worker.append("--fixture")
    if a.astra_bridge:worker.extend(["--astra-bridge",config["bridge"]])
    return server,worker

def reviewer_command(a):
    python=getattr(a,"talemate_python",None)
    if python is None:return None
    return [str(Path(python).absolute()),"-m","local_web.native_review","--data",str(a.data.resolve())]

def critic_command(a):
    model=getattr(a,"critic_model",None)
    if not model:return None
    command=[str(a.concordia_python.absolute()),"-m","local_web.quality_worker","--data",str(a.data.resolve()),"run","--model",model]
    if getattr(a,"auto_repair",False):command.append("--auto-repair")
    return command

def planner_command(a):
    model=getattr(a,"planner_model",None)
    if not model:return None
    cmd=[str(a.concordia_python.absolute()),"-m","local_web.planner_queue","--data",str(a.data.resolve()),"--model",model]
    if getattr(a,"history_python",None):
        cmd.extend(["--history-python",str(a.history_python.absolute())])
        if getattr(a,"history_embedding",None):cmd.extend(["--history-embedding",a.history_embedding])
        if getattr(a,"history_layered",False):cmd.append("--history-layered")
    return cmd

def world_critic_command(a):
    model=getattr(a,"world_model",None)
    if not model:return None
    return [str(a.concordia_python.absolute()),"-m","local_web.world_review_queue","--data",str(a.data.resolve()),"run","--model",model]

def stop(children):
    for child in children:
        if child.poll() is None:child.terminate()
    for child in children:
        try:child.wait(timeout=10)
        except subprocess.TimeoutExpired:child.kill();child.wait()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,default=Path.home()/".edward-rehearsal")
    p.add_argument("--concordia-python",type=Path,required=True)
    publication=p.add_mutually_exclusive_group()
    publication.add_argument("--talemate-python",type=Path,help="Opt in to exact-source diagnostic publication")
    publication.add_argument("--quality",action="store_true",help="Require trusted saga quality receipt on every turn")
    p.add_argument("--lan",action="store_true");p.add_argument("--port",type=int,default=8765)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixture",action="store_true");mode.add_argument("--model")
    p.add_argument("--embedding-model");p.add_argument("--astra-bridge",type=Path)
    p.add_argument("--critic-model",help="Optional installed local Ollama critic for strict quality rehearsal")
    p.add_argument("--planner-model",help="Optional installed local Ollama planner for strict quality rehearsal")
    p.add_argument("--source-direction",action="store_true",help="Plan editorial emphasis from approved visible sources before Astra")
    p.add_argument("--history-python",type=Path,help="Use original Talemate perspective history selector before narration")
    p.add_argument("--history-embedding",help="Optional installed local embedding for disposable semantic recall")
    p.add_argument("--history-layered",action="store_true",help="Use explicitly reviewed native summary layers")
    p.add_argument("--world-model",help="Require separate local review of world consequences before narration")
    p.add_argument("--auto-repair",action="store_true",help="Opt in to up to two synthetic Astra style repairs")
    a=p.parse_args()
    if a.data.resolve().is_relative_to(ROOT):p.error("Keep private data outside checkout")
    if a.astra_bridge and a.astra_bridge.resolve().is_relative_to(ROOT):p.error("Keep bridge outside checkout")
    if not a.concordia_python.is_file():p.error("Native Python interpreter not found")
    if a.talemate_python is not None and not a.talemate_python.is_file():p.error("Talemate Python interpreter not found")
    if (a.critic_model or a.planner_model or a.world_model) and a.talemate_python:p.error("Planner and critic require strict quality, not exact-source mode")
    if a.source_direction and not (a.planner_model and a.astra_bridge):p.error("Source direction needs local planner and Astra bridge")
    if a.history_python and not (a.history_python.is_file() and a.source_direction and a.planner_model and a.astra_bridge):p.error("Native history needs Talemate Python and strict source direction")
    if (a.history_embedding or a.history_layered) and not a.history_python:p.error("History options require --history-python")
    if a.auto_repair and not (a.critic_model and a.astra_bridge):p.error("Automatic repair requires explicit critic and Astra bridge")
    if not 1024<=a.port<=65535:p.error("Invalid port")
    try:server,worker=commands(a);reviewer=reviewer_command(a);critic=critic_command(a);planner=planner_command(a);world_critic=world_critic_command(a)
    except ValueError as exc:p.error(str(exc))
    password=os.environ.get("EDWARD_WEB_PASSWORD") or getpass.getpass("Пароль локального сайта (от 12 символов): ")
    if len(password)<12:p.error("Password must contain at least 12 characters")
    with process_lock(a.data/"launch.lock"):
        store=Store(a.data/"chat.sqlite3");store.enable_native()
        if a.quality:store.enable_quality()
        if world_critic is not None:store.enable_world_review()
        from local_web.source_direction import enable as enable_direction,enabled as direction_enabled
        if a.source_direction:enable_direction(store)
        from local_web.source_direction import history_config,configure_history
        configure_history(store,history_config(a.history_python,a.history_embedding,layered=a.history_layered) if a.history_python else None)
        if direction_enabled(store) and not (planner and a.astra_bridge):p.error("This timeline requires planner and Astra bridge")
        if store.quality_required() and reviewer is not None:p.error("Exact-source reviewer cannot run on strict quality timeline")
        if (critic is not None or planner is not None) and not store.quality_required():p.error("Planner and critic require strict quality timeline")
        children=[]
        try:
            # Browser password is passed only to the server, not the native
            # process or optional Astra provider.
            children.append(subprocess.Popen(server,cwd=ROOT,env=worker_env(ROOT,{"EDWARD_WEB_PASSWORD":password})))
            children.append(subprocess.Popen(worker,cwd=ROOT,env=worker_env(ROOT)))
            if reviewer is not None:
                print("Exact-source publication enabled; world review and rewritten prose still require trusted review.",flush=True)
                children.append(subprocess.Popen(reviewer,cwd=ROOT,env=worker_env(ROOT)))
            if critic is not None:
                print("Local critic worker enabled; trusted quality approval still required.",flush=True)
                if a.auto_repair:print("Synthetic Astra repair enabled; may consume provider credits.",flush=True)
                children.append(subprocess.Popen(critic,cwd=ROOT,env=worker_env(os.pathsep.join(map(str,(ROOT,ROOT/"vendor"/"concordia"))))))
            if planner is not None:
                print("Local planner enabled; proposals require trusted acceptance.",flush=True)
                children.append(subprocess.Popen(planner,cwd=ROOT,env=worker_env(os.pathsep.join(map(str,(ROOT,ROOT/"vendor"/"concordia"))))))
            if world_critic is not None:
                print("World critic enabled; trusted world approval still required.",flush=True)
                children.append(subprocess.Popen(world_critic,cwd=ROOT,env=worker_env(os.pathsep.join(map(str,(ROOT,ROOT/"vendor"/"concordia"))))))
            while all(c.poll() is None for c in children):time.sleep(.5)
            if any(c.poll() not in (None,0) for c in children):
                raise SystemExit("Local rehearsal process stopped; inspect terminal. Saved history remains intact.")
        except KeyboardInterrupt:pass
        finally:stop(children)

if __name__=="__main__":main()
