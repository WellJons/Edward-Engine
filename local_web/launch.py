"""Single foreground launcher for the isolated native rehearsal site and worker."""
import argparse
import getpass
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from local_web.store import Store
from local_web.server import process_lock,validate_password
from local_web.native_worker import policy,ROOT
from scripts.native_session import worker_env
from scripts.external_engines import concordia_python,talemate_python,preflight_local

def commands(a):
    config=policy(python=a.concordia_python,model=a.model,embedding=a.embedding_model,bridge=a.astra_bridge,astra_world=getattr(a,"astra_world",False))
    server=[sys.executable,"-m","local_web.server","--data",str(a.data.resolve()),"--port",str(a.port)]
    if a.lan:server.append("--lan")
    if getattr(a,"lan_pin",False):server.append("--lan-pin")
    if getattr(a,"local_pin",False):server.append("--local-pin")
    if getattr(a,"astra_world",False):server.extend(["--native-astra-bridge",config["bridge"]])
    worker=[sys.executable,"-m","local_web.native_worker","--data",str(a.data.resolve()),"--concordia-python",config["python"]]
    if a.model:worker.extend(["--model",a.model,"--embedding-model",a.embedding_model])
    elif getattr(a,"astra_world",False):worker.extend(["--astra-world","--timeout","1800"])
    else:worker.append("--fixture")
    if a.astra_bridge:worker.extend(["--astra-bridge",config["bridge"]])
    if getattr(a,"astra_story_play",False):worker.append("--astra-story-play")
    if getattr(a,"restored_data",None):
        worker.extend(["--restored-data",str(a.restored_data.resolve()),"--restored-talemate-python",str(a.talemate_python.resolve())])
    if getattr(a,"combat_catalog",None):
        if not getattr(a,"astra_story_play",False):raise ValueError("Combat catalog requires synthetic story play")
        worker.extend(["--combat-catalog",str(a.combat_catalog.resolve())])
    return server,worker

def reviewer_command(a):
    if getattr(a,"restored_data",None):return None
    python=getattr(a,"talemate_python",None)
    fast=getattr(a,"astra_fast_play",False)
    if python is None and fast:python=talemate_python()
    if python is None:return None
    cmd=[str(Path(python).absolute()),"-m","local_web.native_review","--data",str(a.data.resolve())]
    if fast:cmd.append("--astra-fast-play")
    return cmd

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
    if getattr(a,"auto_plan",False):cmd.extend(["--auto-plan-critic",a.critic_model])
    if getattr(a,"history_python",None):
        cmd.extend(["--history-python",str(a.history_python.absolute())])
        if getattr(a,"history_embedding",None):cmd.extend(["--history-embedding",a.history_embedding])
        if getattr(a,"history_layered",False):cmd.append("--history-layered")
    return cmd

def world_critic_command(a):
    model=getattr(a,"world_model",None)
    if not model:return None
    command=[str(a.concordia_python.absolute()),"-m","local_web.world_review_queue","--data",str(a.data.resolve()),"run","--model",model]
    if getattr(a,"auto_world",False):command.extend(["--delegate-model",a.final_review_model])
    return command

def delegated_command(a):
    model=getattr(a,"final_review_model",None)
    if not model:return None
    python=a.history_python or talemate_python()
    return [str(Path(python).absolute()),"-m","local_web.delegated_review","run",
        "--data",str(a.data.resolve()),"--concordia-python",str(a.concordia_python.absolute()),
        "--model",model,"--allow-synthetic-publication"]

def stop(children):
    for child in children:
        if child.poll() is None:child.terminate()
    for child in children:
        try:child.wait(timeout=10)
        except subprocess.TimeoutExpired:child.kill();child.wait()

def preflight(a):
    """Reuse pinned installation probes; no generation, DB creation or bridge submission."""
    native=Path(a.concordia_python).absolute()
    tale=Path(a.talemate_python or a.history_python or talemate_python()).absolute()
    if getattr(a,"restored_data",None):
        # Reuse an existing pinned installation even if the current Git
        # checkout has no separate vendor trees or virtual environments.
        from scripts.native_session import ALLOWED_ENV
        env={k:v for k,v in os.environ.items() if k.upper() in ALLOWED_ENV}
        env.update(PYTHONUTF8="1",PYTHONHASHSEED="0",PYTHONPATH=os.pathsep.join(map(str,(ROOT,native.parents[2]/"vendor"/"concordia"))))
        subprocess.run([str(native),"-c","import sys; assert sys.version_info[:2]==(3,12); from examples.adventure.adventure_prefab import AdventureSimulation"],cwd=ROOT,env=env,check=True,timeout=120)
        env["PYTHONPATH"]=str(ROOT)
        subprocess.run([str(tale),"-c","from talemate.tale_mate import Scene"],cwd=tale.parents[2],env=env,check=True,timeout=120)
    else:preflight_local(concordia=native,talemate=tale)
    # Strict source history and publication may use different interpreters.
    if a.history_python and Path(a.history_python).absolute()!=tale:
        preflight_local(concordia=native,talemate=Path(a.history_python).absolute())
    models=[]
    if a.model:models.append((a.model,a.embedding_model))
    final=getattr(a,"final_review_model",None)
    for tag in (a.planner_model,a.critic_model,a.world_model,a.history_embedding,final):
        if tag and (tag,tag) not in models:models.append((tag,tag))
    if models:
        code=("import json,sys; from integrations.concordia_local import installed_profile; "
              "print(json.dumps([installed_profile(*pair) for pair in json.loads(sys.argv[1])]))")
        result=subprocess.run([str(native),"-c",code,json.dumps(models)],cwd=ROOT,
            env=worker_env(os.pathsep.join(map(str,(ROOT,ROOT/"vendor"/"concordia")))),
            check=True,timeout=120,capture_output=True,text=True,encoding="utf-8")
        profiles=json.loads(result.stdout)
        if not isinstance(profiles,list) or len(profiles)!=len(models):
            raise ValueError("Incomplete installed model preflight")
        if final:
            index=dict(zip(models,profiles))
            selected=index[(final,final)]["model_digest"]
            other=[(a.critic_model,a.critic_model),(a.planner_model,a.planner_model),(a.world_model,a.world_model)]
            if a.model:other.append((a.model,a.embedding_model))
            if any(index[pair]["model_digest"]==selected for pair in other):
                raise ValueError("Final reviewer must be a distinct installed model artifact")
    if a.astra_bridge:
        from providers.astra.client import AstraClient
        health=AstraClient(a.astra_bridge).bridge_health()
        if health["status"]!="connected":
            raise ValueError("Astra bridge is not ready; start the existing Astra plugin")
    print("Preflight passed: pinned engines, configured local model tags and Astra heartbeat (if requested). No generation or canon verification.",flush=True)



def initialize_restored(a):
    """Create the stopped initial checkpoint once; resume without importing again."""
    from scripts.native_session import ALLOWED_ENV
    from local_web.native_publication import restored_boundary
    seed=a.data.resolve()/"restored-initial.json"
    if not seed.is_file():
        python=a.concordia_python.resolve()
        env={k:v for k,v in os.environ.items() if k.upper() in ALLOWED_ENV}
        env.update(PYTHONUTF8="1",PYTHONHASHSEED="0",PYTHONPATH=os.pathsep.join(map(str,(ROOT,python.parents[2]/"vendor"/"concordia"))))
        subprocess.run([str(python),"-m","scripts.assemble_chronicles_preview",
            "--data",str(a.restored_data.resolve()),"--out",str(seed),
            "--astra-bridge",str(a.astra_bridge.resolve()),"--allow-shared-director"],
            cwd=ROOT,env=env,check=True,timeout=300)
    value=json.loads(seed.read_text(encoding="utf-8-sig"))
    restored_boundary(value)
    report=json.loads((a.restored_data/"capture.json").read_text(encoding="utf-8-sig"))
    if value["plan"]["packet"]["capture"]!=report["hash"]:raise ValueError("Restored initial session belongs to another capture")
    return value

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,default=Path.home()/".edward-rehearsal")
    p.add_argument("--concordia-python",type=Path,default=concordia_python())
    p.add_argument("--check",action="store_true",help="Check installation, models and bridge without creating or changing a session")
    publication=p.add_mutually_exclusive_group()
    publication.add_argument("--talemate-python",type=Path,help="Opt in to exact-source diagnostic publication")
    publication.add_argument("--quality",action="store_true",help="Require trusted saga quality receipt on every turn")
    p.add_argument("--lan",action="store_true");p.add_argument("--port",type=int,default=8765)
    p.add_argument("--reset-notion-token",action="store_true",help="Replace saved Windows Notion credential")
    p.add_argument("--lan-pin",action="store_true",help="Explicit trusted home LAN: six-digit PIN")
    p.add_argument("--astra-fast-play",action="store_true",help="Synthetic only: publish native foreground text without manual or semantic review")
    p.add_argument("--astra-story-play",action="store_true",help="Fast synthetic play with direct native prose; no independent semantic review")
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixture",action="store_true");mode.add_argument("--model");mode.add_argument("--astra-world",action="store_true",help="Shared Astra native synthetic rehearsal, no local LLM")
    mode.add_argument("--chronicles",action="store_true",help="Story-first preset: existing native world, memory, combat and direct publication, synthetic only")
    p.add_argument("--embedding-model");p.add_argument("--astra-bridge",type=Path)
    p.add_argument("--combat-catalog",type=Path,help="Local synthetic authored encounter catalog")
    p.add_argument("--restored-data",type=Path,help="Already prepared private Notion/Supabase source directory")
    p.add_argument("--allow-shared-director",action="store_true",help="Explicit fictional director context in shared Astra chat")
    p.add_argument("--critic-model",help="Optional installed local Ollama critic for strict quality rehearsal")
    p.add_argument("--planner-model",help="Optional installed local Ollama planner for strict quality rehearsal")
    p.add_argument("--source-direction",action="store_true",help="Plan editorial emphasis from approved visible sources before Astra")
    p.add_argument("--history-python",type=Path,help="Use original Talemate perspective history selector before narration")
    p.add_argument("--history-embedding",help="Optional installed local embedding for disposable semantic recall")
    p.add_argument("--history-layered",action="store_true",help="Use explicitly reviewed native summary layers")
    p.add_argument("--world-model",help="Require separate local review of world consequences before narration")
    p.add_argument("--auto-repair",action="store_true",help="Opt in to up to two synthetic Astra style repairs")
    p.add_argument("--auto-plan",action="store_true",help="Send validated synthetic plans to the separate critic without manual enqueue")
    p.add_argument("--final-review-model",help="Opt into automatic synthetic final publication only after a distinct second local critic passes")
    p.add_argument("--auto-world",action="store_true",help="Opt into bounded full-delta second model review after a manually approved baseline")
    a=p.parse_args()
    if a.chronicles:
        a.astra_world=True
        if a.restored_data is None:
            a.astra_fast_play=True
            a.astra_story_play=True
    if a.restored_data is not None:
        if (not a.chronicles or not a.allow_shared_director or not a.talemate_python
            or not a.restored_data.is_dir() or a.restored_data.resolve().is_relative_to(ROOT)
            or a.astra_fast_play or a.astra_story_play or a.quality or a.combat_catalog or a.source_direction):
            p.error("Restored Chronicles needs --chronicles --allow-shared-director, private sources and installed Talemate; no fixture/strict local model mode")
    elif a.allow_shared_director:p.error("Shared director requires restored Chronicles data")
    if a.lan_pin and not a.lan:p.error("--lan-pin requires --lan")
    a.local_pin=bool(a.restored_data and not a.lan)
    if a.reset_notion_token and not a.restored_data:p.error("Notion credential belongs to restored Chronicles")
    if a.astra_story_play and not a.astra_fast_play:p.error("--astra-story-play requires --astra-fast-play")
    if a.astra_fast_play and (not a.astra_world or a.quality or a.source_direction or a.world_model or a.planner_model or a.critic_model or a.final_review_model):p.error("Fast play is only for non-strict Astra synthetic rehearsal")
    if a.data.resolve().is_relative_to(ROOT):p.error("Keep private data outside checkout")
    if a.astra_world and (not a.astra_bridge or a.embedding_model or a.planner_model or a.critic_model or a.world_model or a.final_review_model or a.history_embedding):p.error("Astra world rehearsal uses shared bridge only; no local model roles")
    if a.astra_bridge and a.astra_bridge.resolve().is_relative_to(ROOT):p.error("Keep bridge outside checkout")
    if not a.concordia_python.is_file():p.error("Native Python interpreter not found")
    if a.talemate_python is not None and not a.talemate_python.is_file():p.error("Talemate Python interpreter not found")
    if (a.critic_model or a.planner_model or a.world_model) and a.talemate_python:p.error("Planner and critic require strict quality, not exact-source mode")
    if (a.critic_model or a.planner_model or a.world_model) and not a.quality:p.error("Planner and critics require explicit --quality")
    if a.source_direction and not (a.planner_model and a.astra_bridge):p.error("Source direction needs local planner and Astra bridge")
    if a.history_python and not (a.history_python.is_file() and a.source_direction and a.planner_model and a.astra_bridge):p.error("Native history needs Talemate Python and strict source direction")
    if (a.history_embedding or a.history_layered) and not a.history_python:p.error("History options require --history-python")
    if a.auto_plan and not (a.quality and a.planner_model and a.critic_model):p.error("Automatic planning requires --quality, planner and critic")
    if a.auto_world and not a.final_review_model:p.error("Automatic world delegation requires --final-review-model")
    if a.final_review_model and not (a.quality and a.world_model and a.planner_model and a.critic_model and a.auto_plan):
        p.error("Delegated final review requires strict quality, world critic, planner, critic and --auto-plan")
    if a.auto_repair and not (a.critic_model and a.astra_bridge):p.error("Automatic repair requires explicit critic and Astra bridge")
    if not 1024<=a.port<=65535:p.error("Invalid port")
    try:server,worker=commands(a);reviewer=reviewer_command(a);critic=critic_command(a);planner=planner_command(a);world_critic=world_critic_command(a);delegated=delegated_command(a)
    except ValueError as exc:p.error(str(exc))
    try:preflight(a)
    except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
        p.error("Launch preflight failed: "+str(exc))
    if a.check:return
    notion_token=None
    if a.restored_data:
        from local_web.local_credentials import notion_token as load_notion_token
        try:notion_token=load_notion_token(a.data,reset=a.reset_notion_token)
        except ValueError as exc:p.error(str(exc))
    if a.restored_data:print("Restored Chronicles: private local rehearsal; shared Astra director, no independent isolation or canonical publication.",flush=True)
    elif a.astra_world:print("Astra world SYNTHETIC ONLY: shared context, up to 32 paid model requests per human action; "+("fast foreground publication, no semantic review" if a.astra_fast_play else "manual review required")+"; no canonical migration.",flush=True)
    password=os.environ.get("EDWARD_WEB_PASSWORD") or getpass.getpass("PIN локального сайта (4 цифры): " if a.local_pin else "PIN домашнего сайта (6 цифр): " if a.lan_pin else "Пароль локального сайта (от 12 символов): ")
    try:validate_password(password,a.lan_pin,local_pin=a.local_pin)
    except ValueError as exc:p.error(str(exc))
    with process_lock(a.data/"launch.lock"):
        store=Store(a.data/"chat.sqlite3");store.enable_native()
        if a.restored_data:
            seed=initialize_restored(a)
            store.enable_restored(seed)
        elif store.native_status().get("restored_local"):p.error("Use --restored-data to resume this timeline")
        if a.quality:store.enable_quality()
        if world_critic is not None:store.enable_world_review()
        from local_web.source_direction import enable as enable_direction,enabled as direction_enabled
        if a.source_direction:enable_direction(store)
        from local_web.source_direction import history_config,configure_history
        configure_history(store,history_config(a.history_python,a.history_embedding,layered=a.history_layered) if a.history_python else None)
        if direction_enabled(store) and not (planner and a.astra_bridge):p.error("This timeline requires planner and Astra bridge")
        if a.astra_fast_play:
            from local_web.fast_play import eligible
            try:eligible(store)
            except (ValueError,RuntimeError) as exc:p.error(str(exc))
        try:store.configure_story_play(a.astra_story_play)
        except (ValueError,RuntimeError) as exc:p.error(str(exc))
        if store.quality_required() and reviewer is not None:p.error("Exact-source reviewer cannot run on strict quality timeline")
        if (critic is not None or planner is not None) and not store.quality_required():p.error("Planner and critic require strict quality timeline")
        children=[]
        try:
            # Browser password is passed only to the server, not the native
            # process or optional Astra provider.
            if a.restored_data:
                from scripts.native_session import ALLOWED_ENV
                native_env={k:v for k,v in os.environ.items() if k.upper() in ALLOWED_ENV}
                native_env.update(PYTHONUTF8="1",PYTHONHASHSEED="0",PYTHONPATH=str(ROOT))
                server_env=native_env|{"EDWARD_WEB_PASSWORD":password}
                native_env["EDWARD_NOTION_TOKEN"]=notion_token
            else:
                native_env=worker_env(ROOT)
                server_env=worker_env(ROOT,{"EDWARD_WEB_PASSWORD":password})
            children.append(subprocess.Popen(server,cwd=ROOT,env=server_env))
            children.append(subprocess.Popen(worker,cwd=ROOT,env=native_env))
            if reviewer is not None:
                print("Synthetic story play: direct native prose, no additional model rewrite; structural publication only." if a.astra_story_play else "Synthetic fast play: native foreground text, no additional model call." if a.astra_fast_play else "Exact-source publication enabled; world review and rewritten prose still require trusted review.",flush=True)
                children.append(subprocess.Popen(reviewer,cwd=ROOT,env=worker_env(ROOT)))
            if critic is not None:
                print("Local critic worker enabled; trusted quality approval still required.",flush=True)
                if a.auto_repair:print("Synthetic Astra repair enabled; may consume provider credits.",flush=True)
                children.append(subprocess.Popen(critic,cwd=ROOT,env=worker_env(os.pathsep.join(map(str,(ROOT,ROOT/"vendor"/"concordia"))))))
            if planner is not None:
                print("Local planner enabled; validated plans auto-queue for critic." if a.auto_plan else "Local planner enabled; proposals require trusted acceptance.",flush=True)
                children.append(subprocess.Popen(planner,cwd=ROOT,env=worker_env(os.pathsep.join(map(str,(ROOT,ROOT/"vendor"/"concordia"))))))
            if world_critic is not None:
                print("World critic enabled; trusted world approval still required.",flush=True)
                children.append(subprocess.Popen(world_critic,cwd=ROOT,env=worker_env(os.pathsep.join(map(str,(ROOT,ROOT/"vendor"/"concordia"))))))
            if delegated is not None:
                print("Independent delegated final review enabled for synthetic publication only; trusted world approval still required.",flush=True)
                children.append(subprocess.Popen(delegated,cwd=ROOT,env=worker_env(ROOT)))
            while all(c.poll() is None for c in children):time.sleep(.5)
            if any(c.poll() not in (None,0) for c in children):
                raise SystemExit("Local rehearsal process stopped; inspect terminal. Saved history remains intact.")
        except KeyboardInterrupt:pass
        finally:stop(children)

if __name__=="__main__":main()
