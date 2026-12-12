"""Local web regression tests: isolated temp data, no model or network API."""
import http.client
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import uuid
from http.server import ThreadingHTTPServer
from local_web.store import Store,Conflict
from local_web.server import App,Handler,process_lock

def rid(): return str(uuid.uuid4())

class LocalStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/"chat.sqlite3"
        self.s=Store(self.path)
    def tearDown(self): self.temp.cleanup()
    def test_restored_seed_and_publication_keep_one_native_timeline(self):
        from core.turns import digest
        from local_web.jobs import Jobs
        from local_web.native_publication import restored_boundary
        def seal(p):return {"packet":p,"hash":digest(p)}
        plan=seal({"player":"Player","boundary":{"source_scene":7,"endpoint":"A known opening."}})
        binding=seal({"plan":plan["hash"],"hidden":[],
            "review":{"packet":{"actors":[{"native_name":"Private Name",
                "public_label":"Guard","access":"same_room"}]}}})
        resume=seal({"observation":"Opening."})
        def checkpoint(minute,log):
            ledger={"player_name":"Player","clock_minutes":minute,
                "player_location_id":"gate","locations":{"gate":{"name":"Gate"}},
                "npcs":{"Private Name":{"location_id":"gate","goal":"SECRET_GOAL"}},
                "player_inventory":[],"player_status":"{}","narrative_log":log}
            return seal({"schema":1,"scope":"synthetic","status":"private_local_rehearsal",
                "canonical_activation_allowed":False,"plan":plan["hash"],"resume":resume["hash"],
                "player":"Player","minute":minute,"inventory_complete":False,
                "astra_director_profile":{"scope":"story-director"},
                "native_adventure":{"game_masters":{"GM":{"components":{"context_components":{"__world_ledger__":ledger}}}}}})
        initial={"status":"native_restored_initial_session","canonical_activation_allowed":False,
            "plan":plan,"encounter_binding":binding,"resume":resume,"checkpoint":checkpoint(0,[])}
        self.s.enable_native()
        self.s.enable_restored(initial)
        self.s.enable_restored(initial)
        self.assertEqual(self.s.restored_base(),(0,initial))
        ref=self.s.world_reference()["reference"]
        self.assertEqual(ref["people"][0]["name"],"Guard")
        self.assertIsNone(ref["hero"]["inventory"])
        self.assertNotIn("SECRET_GOAL",json.dumps(ref))
        action="Look around"
        req=rid()
        self.s.send("chronicles",req,action)
        Jobs(self.s).begin(req,{"restored_data":"fixture"})
        candidate=initial|{"status":"native_restored_local_candidate",
            "previous_checkpoint":initial["checkpoint"]["hash"],"step":{"action":action}}
        candidate["checkpoint"]=checkpoint(1,[{"id":1,"kind":"player_action","text":action}])
        candidate["projection"]=seal({"base":initial["checkpoint"]["hash"],
            "candidate":candidate["checkpoint"]["hash"],"binding":binding["hash"],
            "visible":["The guard nods."]})
        candidate["talemate"]=seal({"checkpoint":candidate["checkpoint"]["hash"],
            "projection":candidate["projection"]["hash"],"viewer":"Player","minute":1,
            "canonical_activation_allowed":False})
        self.assertEqual(self.s.restored_publish(req,candidate)["revision"],1)
        reopened=Store(self.path)
        self.assertEqual(reopened.restored_base(),(1,candidate))
        self.assertEqual(reopened.page("chronicles")["turns"][-1]["reply"],"The guard nods.")
        self.assertEqual(reopened.world_reference()["reference"]["revision"],1)
        self.assertTrue(reopened.native_status()["restored_local"])
        self.assertEqual(reopened.story_routes(),[])
        with self.assertRaises(Conflict):reopened.native_publish(req,{})
        reopened.send("chronicles",rid(),"Продолжай",command="continue_world")

    def test_persistent_paginated_history_and_idempotency(self):
        for i in range(125):
            request=rid()
            row=self.s.send("chronicles",request,f"Действие {i}")
            self.assertEqual(self.s.send("chronicles",request,f"Действие {i}")["id"],row["id"])
            with self.assertRaises(Conflict): self.s.send("chronicles",request,"Different")
            with self.assertRaises(Conflict): self.s.send("chronicles",rid(),"Another")
            self.s.director_reply(request,f"Черновик {i}")
        new=Store(self.path)
        page=new.page("chronicles"); self.assertTrue(page["has_more"])
        self.assertEqual(len(page["turns"]),40)
        ids=[r["id"] for r in page["turns"]]
        while page["has_more"]:
            page=new.page("chronicles",before=page["turns"][0]["id"])
            ids=[r["id"] for r in page["turns"]]+ids
        self.assertEqual(len(set(ids)),125)
        self.assertEqual(len(new.export("chronicles")),125)
        backup=self.path.with_name("backup.sqlite3")
        self.assertTrue(new.backup(backup).samefile(backup))
        self.assertEqual(Store(backup).export("chronicles"),new.export("chronicles"))
        with self.assertRaises(FileExistsError): new.backup(backup)
        self.assertEqual(new.page("sandbox")["turns"],[])
        result=new.search("chronicles","ДЕЙСТВИЕ 0")
        self.assertEqual([r["user_text"] for r in result["turns"]],["Действие 0"])
        self.assertEqual(new.search("sandbox","ДЕЙСТВИЕ 0")["turns"],[])
        matches=new.search("chronicles","черновик")
        self.assertTrue(matches["has_more"])
        next_page=new.search("chronicles","черновик",before=matches["turns"][-1]["id"])
        self.assertFalse({r["id"] for r in matches["turns"]}&{r["id"] for r in next_page["turns"]})
    def test_retry_recovery_and_context_isolation(self):
        canonical=self.s.send("chronicles",rid(),"PRIVATE_CANON")
        self.s.director_reply(canonical["request_id"],"PRIVATE_CANON_REPLY")
        a=self.s.send("sandbox",rid(),"first")
        claimed=self.s.claim()
        self.assertEqual(claimed["id"],a["id"])
        self.s.finish(a["id"],claimed["attempt"],reply="answer")
        b=self.s.send("sandbox",rid(),"second")
        claimed=self.s.claim()
        context=self.s.context(b["id"])
        self.assertEqual([x["content"] for x in context],["first","answer","second"])
        self.assertNotIn("PRIVATE_CANON",str(context))
        self.s.recover()
        self.assertEqual(self.s.page("sandbox")["turns"][-1]["status"],"error")
        self.s.change("sandbox",b["id"],"retry")
        next_claim=self.s.claim()
        self.assertGreater(next_claim["attempt"],claimed["attempt"])
        with self.assertRaises(Conflict): self.s.finish(b["id"],claimed["attempt"],reply="stale")
        self.s.finish(b["id"],next_claim["attempt"],reply="second answer")
        self.assertEqual(len(self.s.export("sandbox")),2)
    def test_cancel_and_director_reply_no_duplicate(self):
        a=self.s.send("chronicles",rid(),"draft")
        self.s.change("chronicles",a["id"],"cancel")
        with self.assertRaises(Conflict): self.s.director_reply(a["request_id"],"late")
        b=self.s.send("chronicles",rid(),"new")
        self.s.director_reply(b["request_id"],"draft")
        with self.assertRaises(Conflict): self.s.director_reply(b["request_id"],"again")
        self.assertEqual(len(self.s.export("chronicles")),2)
    def test_bookmarks_notes_and_provider_identity(self):
        a=self.s.send("chronicles",rid(),"Начало")
        self.s.director_reply(a["request_id"],"Ответ")
        self.assertEqual(self.s.overview("chronicles")["turns"],1)
        self.s.bookmark("chronicles",a["id"],True)
        self.assertEqual(self.s.page("chronicles")["turns"][0]["bookmarked"],1)
        self.assertEqual(self.s.bookmark_ids("chronicles"),[a["id"]])
        self.assertEqual(self.s.bookmarks("chronicles")["turns"][0]["reply"],"Ответ")
        with self.assertRaises(ValueError): self.s.bookmark("sandbox",a["id"],True)
        note=self.s.save_note("chronicles","SECRET_NOTE",0)
        self.assertEqual(note["revision"],1)
        with self.assertRaises(Conflict): self.s.save_note("chronicles","stale",0)
        self.assertEqual(Store(self.path).overview("chronicles")["note"]["body"],"SECRET_NOTE")
        self.assertEqual(self.s.overview("sandbox")["note"]["body"],"")
        self.s.bind_provider("astra:fixture")
        b=self.s.send("sandbox",rid(),"Test")
        self.s.claim()
        self.s.recover(preserve_running=True)
        self.assertEqual(self.s.running()["id"],b["id"])
        self.assertNotIn("SECRET_NOTE",str(self.s.context(b["id"])))
        with self.assertRaises(Conflict): self.s.bind_provider("ollama:other")
        self.s.bookmark("chronicles",a["id"],False)
        self.assertEqual(self.s.bookmark_ids("chronicles"),[])
    def test_server_process_lock(self):
        lock=Path(self.temp.name)/"server.lock"
        with process_lock(lock):
            with self.assertRaises(OSError):
                with process_lock(lock): self.fail("Duplicate server")
        with process_lock(lock): pass

class LocalHttpTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.temp.name)/"chat.sqlite3")
        self.app=App(self.store,"test-password-123","fixture-model")
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.server.app=self.app; self.server.lan=False
        self.host="127.0.0.1:"+str(self.server.server_port)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start()
        self.cookie=None
    def tearDown(self):
        self.app.stop.set();self.app.wake.set()
        self.server.shutdown();self.server.server_close();self.thread.join()
        self.temp.cleanup()
    def request(self,path,body=None,*,origin=True,host=None):
        headers={"Host":host or self.host}
        if self.cookie: headers["Cookie"]=self.cookie
        if body is not None:
            headers["Content-Type"]="application/json"
            if origin: headers["Origin"]="http://"+self.host
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            c.request("GET" if body is None else "POST",path,
                body=None if body is None else json.dumps(body).encode(),headers=headers)
            r=c.getresponse(); raw=r.read()
            if r.getheader("Set-Cookie"): self.cookie=r.getheader("Set-Cookie").split(";")[0]
            return r.status,raw,r.getheaders()
        finally: c.close()
    def test_login_csrf_host_and_static(self):
        self.assertEqual(self.request("/api/history")[0],401)
        self.assertEqual(self.request("/api/login",{"password":"test-password-123"},origin=False)[0],403)
        self.assertEqual(self.request("/api/login",{"password":"bad"})[0],401)
        self.assertEqual(self.request("/api/login",{"password":"test-password-123"})[0],200)
        self.assertEqual(self.request("/api/history",host="evil.example:"+str(self.server.server_port))[0],403)
        code,raw,headers=self.request("/")
        self.assertEqual(code,200); self.assertIn("Хроники".encode(),raw)
        self.assertIn("Content-Security-Policy",dict(headers))
        self.assertEqual(self.request("/app.js")[0],200)
        self.assertEqual(self.request("/style.css")[0],200)
        self.assertEqual(self.request("/../store.py")[0],404)
        key=rid()
        body={"channel":"chronicles","request_id":key,"text":"<script>alert(1)</script>"}
        self.assertEqual(self.request("/api/send",body,origin=False)[0],403)
        self.assertEqual(self.request("/api/send",body)[0],202)
        self.assertEqual(self.request("/api/send",body)[0],202)
        self.assertEqual(len(self.store.export("chronicles")),1)
        self.assertEqual(self.request("/api/export?channel=chronicles")[0],200)
        id=self.store.export("chronicles")[0]["id"]
        self.assertEqual(self.request("/api/bookmark",{"channel":"chronicles","id":id,"enabled":True})[0],200)
        self.assertEqual(self.request("/api/note",{"channel":"chronicles","body":"remember","revision":0})[0],200)
        self.assertEqual(self.request("/api/note",{"channel":"chronicles","body":"stale","revision":0})[0],409)
        code,raw,_=self.request("/api/export?channel=chronicles")
        self.assertEqual(code,200)
        self.assertEqual(json.loads(raw)["bookmarks"],[id])
        self.assertEqual(json.loads(raw)["overview"]["note"]["body"],"remember")
        code,raw,_=self.request("/api/search?channel=chronicles&q=SCRIPT")
        self.assertEqual(code,200)
        self.assertEqual(len(json.loads(raw)["turns"]),1)
        self.assertEqual(self.request("/api/logout",{})[0],200)
        self.assertEqual(self.request("/api/history")[0],401)
    def test_worker_real_queue_mock_provider(self):
        self.assertEqual(self.request("/api/login",{"password":"test-password-123"})[0],200)
        self.store.send("chronicles",rid(),"PRIVATE_CANON")
        with patch("local_web.server.generate",return_value="fixture answer") as generate:
            t=threading.Thread(target=self.app.work,daemon=True); t.start()
            try:
                self.assertEqual(self.request("/api/send",{"channel":"sandbox","request_id":rid(),"text":"hello"})[0],202)
                end=time.monotonic()+5
                while time.monotonic()<end:
                    rows=self.store.export("sandbox")
                    if rows and rows[0]["status"]=="done": break
                    time.sleep(.025)
                self.assertEqual(rows[0]["reply"],"fixture answer")
                generate.assert_called_once_with("fixture-model",[{"role":"user","content":"hello"}])
                self.assertEqual(self.store.page("chronicles")["active"]["status"],"queued")
            finally:
                self.app.stop.set(); self.app.wake.set(); t.join(5)


class AstraWebTests(unittest.TestCase):
    def test_existing_bridge_request_survives_restart_without_resubmission(self):
        from local_web.astra import AstraSandbox
        from providers.astra.client import ProviderPending
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            bridge=root/"bridge";bridge.mkdir()
            (bridge/"ready.json").write_text(json.dumps({"status":"ready","time":time.time()}),encoding="utf-8")
            s=Store(root/"chat.sqlite3")
            s.bind_provider("astra:"+str(bridge.resolve()))
            a=s.send("chronicles",rid(),"PRIVATE_WORLD")
            s.director_reply(a["request_id"],"PRIVATE_WORLD_REPLY")
            s.save_note("sandbox","PRIVATE_NOTE",0)
            s.send("sandbox",rid(),"Fixture: hello")
            row=s.claim();msgs=s.context(row["id"])
            astra=AstraSandbox(bridge)
            self.assertEqual(astra.status(),"ready")
            with self.assertRaises(ProviderPending): astra.advance(row,msgs)
            ident="web-"+row["request_id"]
            request=bridge/"inbox"/(ident+".json")
            original=request.read_bytes()
            self.assertNotIn(b"PRIVATE_WORLD",original)
            self.assertNotIn(b"PRIVATE_NOTE",original)
            claimed=bridge/"processing"/request.name
            request.rename(claimed)
            s=Store(root/"chat.sqlite3");s.recover(preserve_running=True)
            self.assertEqual(s.running()["id"],row["id"])
            astra=AstraSandbox(bridge)
            with self.assertRaises(ProviderPending): astra.advance(s.running(),s.context(row["id"]))
            self.assertFalse(request.exists())
            self.assertEqual(claimed.read_bytes(),original)
            (bridge/"outbox"/request.name).write_text(json.dumps({"id":ident,"status":"success","text":"fixture reply"}),encoding="utf-8")
            reply=astra.advance(s.running(),s.context(row["id"]))
            s.finish(row["id"],row["attempt"],reply=reply)
            self.assertEqual(s.export("sandbox")[0]["reply"],"fixture reply")
            self.assertFalse(request.exists())
            self.assertIsNone(s.running())


def world_fixture():
    return {"schema":1,"scope":"fixture","revision":1,"reviewer":"fixture",
        "source":"Synthetic atlas test","scene":{"title":"Старая башня","date":"День теста","place":"Башня",
        "description":"Виден знакомый путник.","mood":"night","present":["traveler"]},
        "hero":{"name":"Эдвард","condition":"Тестовое состояние","inventory":None,"abilities":["Тестовый свет"]},
        "people":[{"id":"traveler","name":"Путник","description":"Известный собеседник","last_seen":"Башня"}],
        "places":[{"id":"tower","name":"Башня","description":"Видимый ориентир","kind":"landmark"},
            {"id":"village","name":"Деревня","description":"Знакомое место","kind":"other"}],
        "routes":[{"from":"tower","to":"village","label":"Известный путь"}],
        "chronology":[{"id":"first","title":"Встреча","date":"День теста","description":"Тестовая встреча"}]}

class WorldReferenceTests(unittest.TestCase):
    def test_strict_public_reference_and_compare_swap(self):
        import copy
        from local_web.world import packet
        with tempfile.TemporaryDirectory() as folder:
            s=Store(Path(folder)/"chat.sqlite3")
            self.assertIsNone(s.world_reference())
            p=world_fixture()
            sealed=s.install_world_reference(p,expected=None)
            self.assertFalse(sealed["canonical"])
            self.assertFalse(sealed["simulation_connected"])
            self.assertEqual(s.world_reference(),sealed)
            self.assertIsNone(sealed["reference"]["hero"]["inventory"])
            self.assertEqual(s.install_world_reference(p,expected=None),sealed)
            for field in ("secret","true_name","hidden_motives","private_memory"):
                bad=copy.deepcopy(p);bad["people"][0][field]="PRIVATE_MARKER"
                with self.assertRaises(ValueError):packet(bad)
            bad=copy.deepcopy(p);bad["scene"]["present"].append("unknown")
            with self.assertRaises(ValueError):packet(bad)
            bad=copy.deepcopy(p);bad["routes"][0]["to"]="undiscovered"
            with self.assertRaises(ValueError):packet(bad)
            bad=copy.deepcopy(p);bad["scene"]["mood"]="invented"
            with self.assertRaises(ValueError):packet(bad)
            new=copy.deepcopy(p);new["revision"]=2;new["scene"]["title"]="Следующий срез"
            with self.assertRaises(Conflict):s.install_world_reference(new,expected="wrong")
            saved=s.install_world_reference(new,expected=sealed["digest"])
            with self.assertRaises(Conflict):s.install_world_reference(p,expected=saved["digest"])
            self.assertEqual(Store(s.path).world_reference(),saved)
            self.assertEqual(s.export("chronicles"),[])
            s.send("sandbox",rid(),"test")
            row=s.claim()
            self.assertNotIn("Следующий срез",str(s.context(row["id"])))
    def test_world_endpoint_is_read_only_authenticated(self):
        with tempfile.TemporaryDirectory() as folder:
            s=Store(Path(folder)/"chat.sqlite3")
            s.install_world_reference(world_fixture(),expected=None)
            app=App(s,"fixture-password-123")
            server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
            server.app=app;server.lan=False
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=5)
            try:
                c.request("GET","/api/world")
                r=c.getresponse();self.assertEqual(r.status,401);r.read()
                headers={"Content-Type":"application/json","Origin":"http://127.0.0.1:"+str(server.server_port)}
                c.request("POST","/api/login",json.dumps({"password":"fixture-password-123"}),headers=headers)
                r=c.getresponse();self.assertEqual(r.status,200);headers["Cookie"]=r.getheader("Set-Cookie").split(";")[0];r.read()
                c.request("GET","/api/world",headers=headers)
                r=c.getresponse();self.assertEqual(r.status,200);data=json.loads(r.read())
                self.assertEqual(data["world"]["reference"],world_fixture())
                c.request("POST","/api/world",json.dumps(world_fixture()),headers=headers)
                r=c.getresponse();self.assertEqual(r.status,404);r.read()
            finally:
                c.close();server.shutdown();server.server_close();thread.join()


class NativePublicationStorageTests(unittest.TestCase):
    """Storage transaction contracts; native semantic verification has separate CI."""
    def test_explicit_mode_and_cancelled_request(self):
        with tempfile.TemporaryDirectory() as folder:
            s=Store(Path(folder)/"chat.sqlite3")
            self.assertEqual(s.native_status()["mode"],"draft_queue")
            s.enable_native()
            self.assertEqual(s.native_status()["mode"],"native_rehearsal")
            self.assertIsNone(s.native_base())
            a=s.send("chronicles",rid(),"Human choice")
            with self.assertRaises(Conflict):s.director_reply(a["request_id"],"Not reviewed")
            with self.assertRaises(Conflict):s.install_world_reference(world_fixture(),expected=None)
            s.change("chronicles",a["id"],"cancel")
            with self.assertRaises(Conflict):s.native_publish(a["request_id"],{})
            self.assertIsNone(s.world_reference())
            self.assertEqual(s.native_status()["revision"],0)
            s2=Store(Path(folder)/"old.sqlite3")
            a=s2.send("chronicles",rid(),"Old draft")
            s2.director_reply(a["request_id"],"Old reply")
            with self.assertRaises(Conflict):s2.enable_native()
            self.assertEqual(s2.native_status()["mode"],"draft_queue")
    def test_transaction_rollback_replay_and_public_fields(self):
        from local_web.world import packet
        from local_web.native_publication import encode
        from hashlib import sha256
        import sqlite3
        with tempfile.TemporaryDirectory() as folder:
            s=Store(Path(folder)/"chat.sqlite3");s.enable_native()
            a=s.send("chronicles",rid(),"Human choice")
            payload={"pair":{"fixture_private":"SECRET_SAVE_MARKER"}}
            ready={"bundle_digest":sha256(encode(payload).encode()).hexdigest(),
                "pair_digest":"fixture-pair","revision":1,"reply":"Reviewed visible text",
                "world":packet(world_fixture()),"private_json":encode(payload)}
            # Mock only the native validation boundary. This test proves
            # SQLite atomicity, not authenticity of the synthetic pair.
            with patch("local_web.native_publication.prepare_publication",return_value=ready) as verify:
                with s.db() as c:
                    c.execute("CREATE TRIGGER reject_test BEFORE INSERT ON native_publications BEGIN SELECT RAISE(ABORT,'test failure'); END")
                with self.assertRaises(sqlite3.IntegrityError):s.native_publish(a["request_id"],payload)
                self.assertIsNone(s.world_reference())
                self.assertIsNone(s.native_base())
                self.assertEqual(s.page("chronicles")["active"]["request_id"],a["request_id"])
                with s.db() as c:c.execute("DROP TRIGGER reject_test")
                self.assertEqual(s.native_publish(a["request_id"],payload)["revision"],1)
                verify.assert_called_with(payload,base=None,action="Human choice")
                self.assertEqual(s.native_publish(a["request_id"],payload)["revision"],1)
                with self.assertRaises(Conflict):s.native_publish(a["request_id"],{"different":True})
            s=Store(s.path)
            self.assertEqual(s.native_base(),payload["pair"])
            self.assertEqual(s.world_reference()["reference"]["revision"],1)
            self.assertEqual(s.page("chronicles")["turns"][0]["native_revision"],1)
            self.assertIsNone(s.story_style_profile())
            self.assertEqual({"tag":"too_bookish"},s.story_feedback(a["id"],"too_bookish"))
            self.assertEqual({"tag":"too_bookish"},s.story_feedback(a["id"],"too_bookish"))
            with self.assertRaises(Conflict):s.story_feedback(a["id"],"good_dialogue")
            with self.assertRaises(ValueError):s.story_feedback(a["id"],"arbitrary prompt")
            with self.assertRaises(Conflict):s.story_feedback(999,"too_bookish")
            s=Store(s.path)
            self.assertEqual("too_bookish",s.page("chronicles")["turns"][0]["style_feedback"])
            self.assertEqual("too_bookish",s.story_style_profile()["avoid"][0]["tag"])
            self.assertEqual(1,s.story_style_profile()["count"])
            self.assertEqual(s.native_base(),payload["pair"])
            view=s.page("chronicles",include_world=True)
            self.assertEqual(view["director"]["revision"],view["world"]["reference"]["revision"])
            self.assertEqual(view["turns"][0]["native_revision"],view["director"]["revision"])
            unchanged=s.page("chronicles",include_world=True,known_world=view["world_digest"])
            self.assertNotIn("world",unchanged)
            self.assertEqual(unchanged["world_digest"],view["world_digest"])
            self.assertIsNone(s.page("chronicles")["active"])
            self.assertNotIn("SECRET_SAVE_MARKER",json.dumps(s.export("chronicles")))
            self.assertNotIn("SECRET_SAVE_MARKER",json.dumps(s.native_status()))


class AstraNarratorTests(unittest.TestCase):
    def test_only_reviewed_source_and_exact_reply_blocks_through_bridge(self):
        from core.turns import digest
        from local_web.astra_narrator import draft_from_context
        from providers.astra.client import ProviderPending,ProviderError
        from integrations.adventure_talemate_scene import review_draft
        def entry(id,kind,actor,text):
            return {"id":id,"kind":kind,"actor":actor,"location_id":"test","clock":"00:01","tick":1,"text":text}
        p={"scope":"synthetic","run_id":"integration-test-web-narrator","viewer":"Traveler","minute":1,"revision":1,
            "action":entry(1,"player_action","Traveler","I wait."),
            "consequences":[entry(2,"npc_resolution","Sailor","I will wait too."),
                entry(3,"scene_resolution","GM","The door opens.")]}
        turn={"packet":p,"hash":digest(p)}
        context={"packet":{"scope":"synthetic","turn":turn,"prior":[]}}
        context["hash"]=digest(context["packet"])
        with tempfile.TemporaryDirectory() as folder:
            bridge=Path(folder)
            (bridge/"ready.json").write_text(json.dumps({"status":"ready","time":time.time()}),encoding="utf-8")
            with self.assertRaises(ProviderPending):draft_from_context(context,bridge=bridge)
            request=next((bridge/"inbox").glob("*.json"))
            raw=request.read_bytes()
            q=json.loads(raw)
            self.assertIn("The door opens.",q["prompt"])
            self.assertIn("I will wait too.",q["prompt"])
            self.assertNotIn("native_adventure",q["prompt"])
            self.assertNotIn("location_id",q["prompt"])
            self.assertNotIn('"actor"',q["prompt"])
            with self.assertRaises(ProviderPending):draft_from_context(context,bridge=bridge)
            self.assertEqual(list((bridge/"inbox").glob("*.json")),[request])
            self.assertEqual(request.read_bytes(),raw)
            out=bridge/"outbox"/request.name
            def answer(blocks):
                out.write_text(json.dumps({"id":q["id"],"status":"success","text":json.dumps({"blocks":blocks})}),encoding="utf-8")
            answer([{"id":2,"text":"Changed NPC dialogue"}])
            with self.assertRaises(ProviderError):draft_from_context(context,bridge=bridge)
            answer([{"id":3,"text":"Дверь открывается."}])
            draft=draft_from_context(context,bridge=bridge)
            self.assertEqual(draft["blocks"][0]["text"],"I will wait too.")
            self.assertTrue(draft["blocks"][0]["verbatim"])
            self.assertEqual(draft["blocks"][1]["text"],"Дверь открывается.")
            self.assertEqual(draft["status"],"needs_review")
            self.assertFalse(draft["world_changed"])
            receipt=review_draft(turn,draft,reviewed_hash=digest(draft),evidence="Fixture reviewer",scope="synthetic")
            self.assertEqual(receipt["packet"]["draft"],draft)


class NativeWorkerTests(unittest.TestCase):
    def setUp(self):
        import sys
        from local_web.jobs import Jobs
        from local_web.native_worker import policy
        self.temp=tempfile.TemporaryDirectory()
        self.s=Store(Path(self.temp.name)/"chat.sqlite3");self.s.enable_native()
        self.jobs=Jobs(self.s);self.config=policy(python=sys.executable)
    def tearDown(self):self.temp.cleanup()
    def test_interrupted_proposal_requires_explicit_retry(self):
        from local_web.native_worker import step
        row=self.s.send("chronicles",rid(),"Choice")
        req=row["request_id"];self.jobs.begin(req,self.config)
        self.assertEqual(step(self.s,self.config),"failed")
        self.assertEqual(self.jobs.current()["error_code"],"proposal_interrupted")
        with patch("local_web.native_worker.propose_local",return_value={"private":"SECRET_CANDIDATE"}) as propose:
            self.assertEqual(step(self.s,self.config),"failed")
            propose.assert_not_called()
            self.jobs.retry_proposal(req)
            self.assertEqual(step(self.s,self.config),"world_review")
            propose.assert_called_once()
        job=self.s.page("chronicles",include_world=True)["director"]["job"]
        self.assertEqual(job["stage"],"world_review")
        self.assertNotIn("SECRET_CANDIDATE",json.dumps(job))
        self.assertIsNone(self.s.world_reference())
        self.assertIsNone(self.s.native_base())
        with self.assertRaises(Conflict):self.s.native_publish(req,{})
    def test_specialist_boundary_is_not_a_retryable_worker_failure(self):
        from local_web.native_worker import step
        from integrations.adventure_turn_review import WorldContinuationRequiresReview
        req=self.s.send("chronicles",rid(),"Choice")["request_id"]
        with patch("local_web.native_worker.propose_local",side_effect=WorldContinuationRequiresReview("specialist_review_required")) as propose:
            self.assertEqual(step(self.s,self.config),"failed")
            self.assertEqual(step(self.s,self.config),"failed")
            propose.assert_called_once()
        self.assertEqual(self.jobs.current()["error_code"],"specialist_review_required")
        self.assertEqual(self.s.native_status()["job"]["error_code"],"specialist_review_required")
        with self.assertRaises(Conflict):self.jobs.retry_proposal(req)
        self.assertIsNone(self.s.native_base())
    def test_review_gate_draft_resume_and_cancel(self):
        from local_web.native_worker import step
        from providers.astra.client import ProviderPending
        req=self.s.send("chronicles",rid(),"Choice")["request_id"]
        with patch("local_web.native_worker.propose_local",return_value={"private":"candidate"}):
            self.assertEqual(step(self.s,self.config),"world_review")
        with patch("local_web.native_worker.narrative_local") as narrate:
            self.assertEqual(step(self.s,self.config),"world_review")
            narrate.assert_not_called()
        with patch("integrations.adventure_turn_review.validate_approval",side_effect=ValueError("not reviewed")):
            with self.assertRaises(ValueError):self.jobs.approve(req,{"receipt":"bad"})
        self.assertEqual(self.jobs.current()["stage"],"world_review")
        with patch("integrations.adventure_turn_review.validate_approval"):
            self.jobs.approve(req,{"receipt":"checked"})
        with patch("local_web.native_worker.narrative_local",side_effect=ProviderPending("pending")):
            self.assertEqual(step(self.s,self.config),"drafting")
        restored=Store(self.s.path)
        self.assertEqual(restored.native_status()["job"]["stage"],"drafting")
        with patch("local_web.native_worker.narrative_local",return_value={"private":"draft"}):
            self.assertEqual(step(restored,self.config),"narrative_review")
        self.assertEqual(restored.native_status()["revision"],0)
        self.assertIsNone(restored.native_base())
        with self.assertRaises(Conflict):restored.native_publish(req,{"candidate":{"different":True}})
        turn=restored.page("chronicles")["active"]
        restored.change("chronicles",turn["id"],"cancel")
        self.assertIsNone(restored.native_status()["job"])
        self.assertEqual(step(restored,self.config),"idle")
    def test_configuration_mismatch_no_external_call(self):
        from local_web.native_worker import step
        row=self.s.send("chronicles",rid(),"Choice")
        self.jobs.begin(row["request_id"],self.config)
        changed={**self.config,"narrator":"astra","bridge":"another"}
        with patch("local_web.native_worker.propose_local") as propose:
            self.assertEqual(step(self.s,changed),"configuration_mismatch")
            propose.assert_not_called()
        self.assertEqual(self.jobs.current()["stage"],"proposing")
    def test_cancel_during_calculation_discards_candidate(self):
        from local_web.native_worker import step
        row=self.s.send("chronicles",rid(),"First")
        def cancel(*args,**kwargs):
            self.s.change("chronicles",row["id"],"cancel")
            self.s.send("chronicles",rid(),"Second")
            return {"private":"discard"}
        with patch("local_web.native_worker.propose_local",side_effect=cancel):
            self.assertEqual(step(self.s,self.config),"changed")
        self.assertEqual(self.jobs.current()["user_text"],"Second")
        self.assertIsNone(self.jobs.current()["candidate"])


    def test_worker_health_expires_and_is_not_private(self):
        from unittest.mock import patch
        with patch("local_web.jobs.time.time",return_value=100):
            self.jobs.heartbeat("working")
            self.assertEqual(self.s.native_status()["worker"],{"online":True,"state":"working"})
        with patch("local_web.jobs.time.time",return_value=109):
            self.assertEqual(self.s.page("chronicles",include_world=True)["director"]["worker"],{"online":False,"state":"offline"})
        self.jobs.heartbeat("offline")
        self.assertFalse(self.s.native_status()["worker"]["online"])
    def test_launcher_preserves_venv_path_and_explicit_provider(self):
        import argparse,sys
        from local_web.launch import commands
        a=argparse.Namespace(data=Path(self.temp.name),concordia_python=Path("native-venv")/"bin"/"python",
            model=None,embedding_model=None,astra_bridge=None,port=8765,lan=True)
        server,worker=commands(a)
        self.assertIn("--lan",server)
        self.assertIn("--fixture",worker)
        self.assertEqual(worker[worker.index("--concordia-python")+1],str(a.concordia_python.absolute()))
        self.assertNotIn("--astra-bridge",worker)
        a.astra_bridge=Path(self.temp.name)/"bridge"
        server,worker=commands(a)
        self.assertNotIn("--astra-bridge",server)
        self.assertIn("--astra-bridge",worker)
        from local_web.launch import reviewer_command
        self.assertIsNone(reviewer_command(a))
        a.talemate_python=Path("talemate-venv")/"bin"/"python"
        review=reviewer_command(a)
        self.assertEqual(review[0],str(a.talemate_python.absolute()))
        self.assertEqual(review[1:3],["-m","local_web.native_review"])
        self.assertNotIn("--astra-bridge",review)
        self.assertEqual(review[-1],str(a.data.resolve()))


class StrictQualityModeTests(unittest.TestCase):
    def test_strict_mode_requires_fresh_timeline_and_survives_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            s=Store(Path(folder)/"quality.sqlite3")
            with self.assertRaises(Conflict):s.enable_quality()
            s.enable_native();s.enable_quality();s.enable_quality()
            row=s.send("chronicles",rid(),"Human choice")
            s=Store(s.path)
            self.assertTrue(s.quality_required())
            with self.assertRaises(Conflict):s.native_publish(row["request_id"],{})
            self.assertIsNone(s.native_base())
            self.assertEqual(s.page("chronicles")["active"]["request_id"],row["request_id"])
            old=Store(Path(folder)/"old.sqlite3");old.enable_native()
            old.send("chronicles",rid(),"Another choice")
            with self.assertRaises(Conflict):old.enable_quality()
            self.assertFalse(old.quality_required())


class DurableQualityQueueTests(unittest.TestCase):
    def setUp(self):
        from local_web.jobs import Jobs
        from local_web.quality_queue import QualityQueue
        self.temp=tempfile.TemporaryDirectory()
        self.s=Store(Path(self.temp.name)/"quality.sqlite3")
        self.s.enable_native();self.s.enable_quality()
        self.row=self.s.send("chronicles",rid(),"Human choice")
        self.req=self.row["request_id"];self.jobs=Jobs(self.s)
        self.jobs.begin(self.req,{"narrator":"source_only","bridge":None})
        self.jobs.move(self.req,"proposing","world_review",artifact={"fixture":"candidate"})
        self.jobs.move(self.req,"world_review","approved",artifact={"fixture":"approval"})
        self.jobs.move(self.req,"approved","drafting")
        self.jobs.move(self.req,"drafting","narrative_review",artifact={"blocks":[{"text":"A visible fixture."}]})
        self.queue=QualityQueue(self.s)
        self.profile={"fixture":"critic"}
        self.brief={"hash":"fixture","packet":{"direction":{},"continuity":{}}}
        self.plan={"direction":{},"continuity":{}}
    def tearDown(self):self.temp.cleanup()
    def enqueue(self):
        with patch("local_web.native_quality.pending_context",return_value=(self.jobs.current(),{},self.brief)), \
             patch("core.direction.validate_direction"),patch("core.continuity.validate_continuity"):
            return self.queue.enqueue(self.req,{},self.plan,self.profile)
    def test_interrupted_assessment_never_resubmits_and_retry_is_bounded(self):
        from local_web.quality_queue import step,QualityQueue
        self.assertEqual(self.enqueue(),1)
        self.queue.transition(self.req,1,"queued","assessing")
        restored=Store(self.s.path)
        with patch("local_web.native_quality.assess_pending") as critic:
            self.assertEqual(step(restored,self.profile,model_factory=lambda:object()),"failed")
            self.assertEqual(step(restored,self.profile,model_factory=lambda:object()),"failed")
            critic.assert_not_called()
        for attempt in (2,3):
            self.assertEqual(self.enqueue(),attempt)
            self.queue.transition(self.req,attempt,"queued","assessing")
            self.queue.transition(self.req,attempt,"assessing","failed")
        with self.assertRaises(Conflict):self.enqueue()
        self.assertIsNone(self.s.native_base())
        self.assertEqual(QualityQueue(restored).current()["attempt"],3)
    def test_cancelled_review_cannot_attach_to_new_action(self):
        from local_web.quality_queue import step
        from core.turns import digest
        self.enqueue()
        def cancel(*args,**kwargs):
            self.s.change("chronicles",self.row["id"],"cancel")
            self.s.send("chronicles",rid(),"Next choice")
            return {"brief":self.brief,"proposal":{"packet":{
                "draft_hash":digest({"blocks":[{"text":"A visible fixture."}]}),
                "publication_allowed":False,"world_changed":False,"status":"model_pass_proposal"}}}
        with patch("local_web.native_quality.assess_pending",side_effect=cancel):
            self.assertEqual(step(self.s,self.profile,model_factory=lambda:object()),"changed")
        self.assertIsNone(self.queue.current())
        self.assertIsNone(self.s.native_base())
        self.assertEqual(self.jobs.current()["user_text"],"Next choice")
    def test_launcher_critic_command_uses_isolated_native_environment(self):
        import argparse
        from local_web.launch import critic_command
        a=argparse.Namespace(concordia_python=Path("native-venv")/"bin"/"python",
            data=Path(self.temp.name),critic_model="test-local",auto_repair=True)
        cmd=critic_command(a)
        self.assertEqual(cmd[0],str(a.concordia_python.absolute()))
        self.assertEqual(cmd[1:3],["-m","local_web.quality_worker"])
        self.assertIn("--auto-repair",cmd)
        a.critic_model=None
        self.assertIsNone(critic_command(a))
