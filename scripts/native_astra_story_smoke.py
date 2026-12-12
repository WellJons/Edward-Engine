"""CI-only exercise of the production story path through both native engines.

The file responder is deterministic, not Astra, not a local inference
provider, and not a semantic quality test. Never point it at a live bridge.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from core import native_session_store
from local_web.archive_audit import audit,verified_backup
from local_web.jobs import Jobs
from local_web.native_worker import policy,step,ROOT
from local_web.store import Store,Conflict
from providers.astra.client import AstraClient
from scripts.native_session import worker_env

class FixtureResponder:
    def __init__(self,root):
        from examples.adventure.runner import RichLocalMockModel
        self.root=Path(root)
        self.model=RichLocalMockModel()
        self.stop=threading.Event()
        self.calls=[]
        self.failure=None
        self.thread=threading.Thread(target=self.run,daemon=True)
        for folder in ("inbox","processing","outbox"):
            (self.root/folder).mkdir(parents=True,exist_ok=False)
        self.heartbeat()

    def heartbeat(self):
        native_session_store._atomic_json(self.root/"ready.json",{
            "status":"ready","version":"0.2.0","pid":os.getpid(),
            "time":time.time(),"busy":False})

    def reply(self,ident,prompt):
        if ident.startswith("web-narr-"):
            # _plan ends its initial prose instructions with a JSON payload,
            # then appends the style-v3 direction. Parse just that first JSON.
            line=next(l for l in prompt.splitlines() if l.startswith('{"prior_visible":'))
            data=json.loads(line)
            assert "REMOTE_PRIVATE_SESSION_478" not in prompt
            assert "native_adventure" not in prompt
            assert data["rewrite_only_ids"]
            return json.dumps({"blocks":[{"id":e["id"],"text":e["text"]}
                for e in data["current_visible"] if e["id"] in data["rewrite_only_ids"]]})
        if 'Return only JSON {"choice": integer index}' in prompt:
            if "PHYSICAL_ENCOUNTER_CHOICE:" in prompt:
                import re
                # Choose the actual offered technique rather than relying
                # on randomized letter ordering.
                options=json.loads(prompt.splitlines()[-1])
                for i,key in enumerate(options):
                    if re.search(r"\("+re.escape(key)+r"\) Attempt technique:",prompt):
                        return json.dumps({"choice":i})
            return '{"choice":0}'
        if "Putative Action by Diagnostic traveler:" in prompt:
            assert "AUTHORITATIVE CURRENT SYNTHETIC SCENE DATA" in prompt
            action_line=next(l for l in prompt.splitlines() if l.startswith("Putative Action by Diagnostic traveler:"))
            if "Ask Mera why the gate is closed." in action_line:
                assert "EARLIER PLAYER-VISIBLE ENCOUNTERS" in prompt
                assert "Inspect the ferry gate." in prompt
                assert "REMOTE_PRIVATE_SESSION_478" not in prompt.split("EARLIER PLAYER-VISIBLE ENCOUNTERS",1)[1]
            if "Я выпускаю тренировочную волну в Меру" in action_line:
                assert '"result": "blocked"' in prompt and '"recognized_combat_frame"' in prompt
                assert "CATALOG_PRIVATE_MARKER" not in prompt
                return json.dumps({"narrative_event":"Учебная волна разбилась о барьер Меры.",
                    "delta":{"advance_minutes":1,"npcs_addressed":["Mera"]}},ensure_ascii=False)
            if "Тренировка: Импульс → Mera" in action_line:
                assert '"result": "blocked"' in prompt and '"player_mana": 4' in prompt
                return json.dumps({"narrative_event":"Учебный импульс разбился о барьер Меры.",
                    "delta":{"advance_minutes":1,"npcs_addressed":["Mera"]}},ensure_ascii=False)
            if "в свободном спарринге" in action_line:
                assert '"result": "blocked"' in prompt
                return json.dumps({"narrative_event":"Мера удержала учебный барьер.",
                    "delta":{"advance_minutes":1,"npcs_addressed":["Mera"]}},ensure_ascii=False)
            if "Эд ставит учебный барьер" in action_line:
                assert '"result": "blocked"' in prompt and '"player_mana": 1' in prompt
                return json.dumps({"narrative_event":"Барьер остановил ответный импульс.",
                    "delta":{"advance_minutes":1}},ensure_ascii=False)
            if "Эд идёт в Watch House." in action_line:
                assert '"destination": "watch_house"' in prompt
                return json.dumps({"narrative_event":"The traveler leaves the ferry landing for the watch house.","delta":{"move_to":"watch_house","advance_minutes":15}})
            return json.dumps({"narrative_event":"The ferry gate is closed.",
                "delta":{"advance_minutes":1,"npcs_addressed":["Mera"]}})
        if "Putative Action by" in prompt:
            return json.dumps({"narrative_event":"The ferry gate is closed.","delta":{"advance_minutes":1}})
        if "Frontier Architect" in prompt or "Sub-Mind Council Update" in prompt:
            return self.model.sample_text(prompt)
        return "takes one step back from the gate."

    def run(self):
        try:
            while not self.stop.is_set():
                self.heartbeat()
                for path in sorted((self.root/"inbox").glob("*.json")):
                    claim=self.root/"processing"/path.name
                    path.rename(claim)
                    data=json.loads(claim.read_text(encoding="utf-8"))
                    assert data["id"]==path.stem
                    assert data["id"] not in self.calls
                    self.calls.append(data["id"])
                    answer=self.reply(data["id"],data["prompt"])
                    native_session_store._atomic_json(self.root/"outbox"/path.name,
                        {"id":data["id"],"status":"success","text":answer},immutable=True)
                    claim.unlink()
                self.stop.wait(.04)
        except BaseException as exc:
            self.failure=exc

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self,*args):
        self.stop.set()
        self.thread.join(10)
        if self.failure:raise self.failure

def exercise(folder,talemate):
    folder=Path(folder)
    path=folder/"data"/"chat.sqlite3"
    bridge=folder/"bridge"
    store=Store(path);store.enable_native();store.configure_story_play(True)
    with FixtureResponder(bridge) as responder:
        from dataclasses import asdict
        from integrations.adventure_story_combat import TRAINING
        catalog=folder/"combat.json"
        # Deliberately non-training action wording: exercise real local
        # catalog -> worker policy -> native child -> physical resolver.
        catalog.write_text(json.dumps({"scope":"synthetic","encounters":[{
            "actor":"Diagnostic traveler","target":"Mera","location":"river_station",
            "actions":["CATALOG_PRIVATE_MARKER"],
            "intent":{"technique":["тренировочную волну"],"instrument":["тренировочной волной"],
                      "target":["Меру"],"against":["Меры"]},
            "exchange":asdict(TRAINING["Mera"])}]},ensure_ascii=False),encoding="utf-8")
        cfg=policy(python=sys.executable,bridge=bridge,astra_world=True,astra_story_play=True,combat_catalog=catalog)
        def review():
            result=subprocess.run([str(talemate),"-m","local_web.native_review",
                "--data",str(path.parent),"--astra-fast-play","--once"],
                cwd=ROOT,env=worker_env(ROOT),check=False,timeout=120,
                capture_output=True,text=True,encoding="utf-8")
            if result.returncode:
                raise AssertionError("Synthetic Talemate reviewer failed:\n"+result.stderr[-6000:]+"\n"+result.stdout[-3000:])
            return result.stdout.strip().splitlines()[-1]
        def turn(s,action,*,command=None):
            req=str(uuid.uuid4())
            s.send("chronicles",req,action,command=command)
            stage=step(s,cfg,timeout=120)
            if responder.failure:raise responder.failure
            assert stage=="world_review",(stage,s.native_status())
            assert review()=="approved"
            for _ in range(120):
                status=step(s,cfg)
                if status=="narrative_review":break
                assert status=="drafting",status
                time.sleep(.05)
            else:raise AssertionError("Fixture prose did not complete")
            assert review()=="published"
            assert Jobs(s).current() is None
            return req
        first=turn(store,"Inspect the ferry gate.")
        previous=store.native_base()
        # A fresh Store connection and fresh native proposal/reviewer child
        # on each command match actual Windows deployment boundaries.
        store=Store(path)
        assert store.native_base()==previous
        second=turn(store,"Продолжай",command="continue_world")
        pair=store.native_base()
        turns=pair["packet"]["turns"]
        assert len(turns)==2 and turns[1]["packet"]["action"] is None
        assert turns[1]["packet"]["boundary"]=="player_decision"
        assert turns[0]==previous["packet"]["turns"][0]
        try:store.send("chronicles",str(uuid.uuid4()),"Продолжай",command="continue_world")
        except Conflict:pass
        else:raise AssertionError("Crossed the player decision boundary")
        store=Store(path)
        third=turn(store,'Ask Mera why the gate is closed.')
        turns=store.native_base()["packet"]["turns"]
        assert [t["packet"]["action"]["text"] if t["packet"]["action"] else None for t in turns]==[
            "Inspect the ferry gate.",None,"Ask Mera why the gate is closed."]
        assert all(e["kind"]=="npc_resolution" for e in turns[-1]["packet"]["consequences"])
        assert turns[:2]==pair["packet"]["turns"]
        assert store.native_status()["revision"]==3
        assert not [x for x in responder.calls if x.startswith("web-narr-")], "Native story delivery must not invoke a second prose pass"
        for req in (first,second,third):
            counts=AstraClient(bridge).world_progress(req)
            assert counts["submitted"]>0 and counts["complete"]==counts["submitted"],counts
        from integrations.adventure_turn_review import _native_ledger
        ref=store.world_reference()["reference"]
        assert ref["scene"]["place"]=="River Station"
        assert "travel cloak" in ref["hero"]["inventory"]
        from integrations.adventure_story_combat import ATTACK,PLAYER_WARD,COUNTER
        assert ATTACK in ref["hero"]["abilities"] and PLAYER_WARD in ref["hero"]["abilities"]
        assert COUNTER not in ref["hero"]["abilities"]
        assert ref["hero"]["condition"]
        assert not ref["people"] and not ref["scene"]["present"]
        assert "REMOTE_PRIVATE_SESSION_478" not in json.dumps(ref)
        assert any(r["id"]=="watch_house" for r in store.story_routes())
        try:store.send("chronicles",str(uuid.uuid4()),"Перейти: unknown")
        except Conflict:pass
        else:raise AssertionError("Unknown route accepted")
        ACTION="Я выпускаю тренировочную волну в Меру."
        combat=turn(store,ACTION)
        saved=Store(path).native_base()
        physical=saved["packet"]["world"]["packet"]["physical"]
        assert len(physical["outcomes"])==1 and physical["outcomes"][0]["result"]=="blocked"
        assert len(physical["attempts"])==2 and physical["reactions"][0]["reflex_id"]=="integration-test-training-ward"
        assert not physical["injuries"]
        assert len(saved["packet"]["turns"])==4
        assert saved["packet"]["turns"][-1]["packet"]["action"]["text"]==ACTION
        assert any("барьер" in e["text"] for e in saved["packet"]["turns"][-1]["packet"]["consequences"])
        assert not [x for x in responder.calls if x.startswith("web-narr-")]
        # Explicit free exchange: actual NPC counter and player-controlled
        # response survive separate proposal/review children.
        from integrations.adventure_story_combat import FREE_ACTION,DEFEND_ACTION,pending_counter
        spar=turn(store,FREE_ACTION)
        stopped=Store(path).native_base()
        incoming=pending_counter(stopped["packet"]["world"]["packet"])
        assert incoming is not None
        assert not Store(path).story_routes()
        from integrations.adventure_story_combat import RESPONSE_HINT
        stopped_ref=Store(path).world_reference()["reference"]
        assert stopped_ref["scene"]["mood"]=="danger" and stopped_ref["scene"]["description"]==RESPONSE_HINT
        try:store.send("chronicles",str(uuid.uuid4()),"Перейти: watch_house")
        except Conflict:pass
        else:raise AssertionError("Skipped pending combat decision")
        try:store.send("chronicles",str(uuid.uuid4()),"Продолжай",command="continue_world")
        except Conflict:pass
        else:raise AssertionError("World skipped incoming attack")
        defense=turn(store,DEFEND_ACTION)
        resolved=Store(path).native_base()
        assert pending_counter(resolved["packet"]["world"]["packet"]) is None
        assert Store(path).world_reference()["reference"]["scene"]["mood"]!="danger"
        assert any(o["incoming"]==incoming["id"] and o["result"]=="blocked"
            for o in resolved["packet"]["world"]["packet"]["physical"]["outcomes"])
        assert resolved["packet"]["turns"][:-1]==stopped["packet"]["turns"]
        before=store.native_base()
        fourth=turn(store,"Эд идёт в Watch House.")
        after=Store(path).native_base()
        assert after["packet"]["turns"][:6]==before["packet"]["turns"]
        world=after["packet"]["world"]["packet"]
        assert _native_ledger(world)["player_location_id"]=="watch_house"
        assert Store(path).world_reference()["reference"]["scene"]["place"]=="Watch House"
        assert world["minute"]-before["packet"]["world"]["packet"]["minute"]>=15
        assert any(e["kind"]=="arrival" and e["location_id"]=="watch_house" for e in after["packet"]["turns"][-1]["packet"]["consequences"])
        report=audit(path)
        assert report["revision"]==7 and not report["pending_action"]
        backup=folder/"verified.sqlite3"
        verified_backup(path,backup)
        assert Store(backup).native_base()==store.native_base()
        print(json.dumps({"scope":"synthetic","transport":"deterministic_fixture",
            "model_called":False,"revision":7,"human_actions":6,"world_actions":1,
            "unique_bridge_requests":len(responder.calls),"archive_verified":True}))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--talemate-python",type=Path,required=True)
    a=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="edward-story-ci-") as directory:
        exercise(directory,a.talemate_python.absolute())

if __name__=="__main__":main()
