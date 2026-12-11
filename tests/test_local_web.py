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
