"""Authenticated, dependency-free single-player LAN server."""
import argparse
import getpass
import hmac
import ipaddress
import json
import os
import re
from pathlib import Path
import secrets
import threading
import time
from contextlib import contextmanager
from http.cookies import SimpleCookie,CookieError
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from local_web.store import Store,Conflict
from local_web.provider import generate
from local_web.astra import AstraSandbox
from providers.astra.client import ProviderPending

STATIC=Path(__file__).with_name("static")
ASSETS={"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","text/javascript; charset=utf-8"),
        "/style.css":("style.css","text/css; charset=utf-8"),"/world.js":("world.js","text/javascript; charset=utf-8"),"/ambient.js":("ambient.js","text/javascript; charset=utf-8")}
MAX_BODY=100000
PRIVATE_NETWORKS=tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16"))

@contextmanager
def process_lock(path):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with path.open("a+b") as f:
        f.seek(0,2)
        if f.tell()==0: f.write(b"0"); f.flush()
        f.seek(0)
        if os.name=="nt":
            import msvcrt
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        try: yield
        finally:
            if os.name=="nt":
                f.seek(0); msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else: fcntl.flock(f.fileno(),fcntl.LOCK_UN)

def validate_password(password,lan_pin=False,*,local_pin=False):
    if local_pin:
        if lan_pin or not isinstance(password,str) or not re.fullmatch(r"[0-9]{4}",password):
            raise ValueError("Use exactly four ASCII digits for loopback PIN")
        return
    if not isinstance(password,str) or (not re.fullmatch(r"[0-9]{6}",password) if lan_pin else len(password)<12):
        raise ValueError("Use exactly six ASCII digits for LAN PIN" if lan_pin else "Password must contain at least 12 characters")


class App:
    def __init__(self,store,password,model=None,astra=None,*,lan_pin=False,local_pin=False,native_astra_bridge=None):
        self.store=store; self.password=password; self.model=model; self.astra=astra
        self.lan_pin=lan_pin; self.local_pin=local_pin; self.native_astra_bridge=native_astra_bridge
        self.token=secrets.token_urlsafe(32)
        self.stop=threading.Event(); self.wake=threading.Event()
        self.login_lock=threading.Lock(); self.login_times=[]
    def login(self,password):
        with self.login_lock:
            t=time.monotonic()
            window,limit=(300,5) if self.lan_pin or self.local_pin else (60,10)
            self.login_times=[v for v in self.login_times if t-v<window]
            if len(self.login_times)>=limit: return False
            if isinstance(password,str) and hmac.compare_digest(password.encode(),self.password.encode()): return True
            self.login_times.append(t); return False
    def native_provider_status(self):
        if self.native_astra_bridge is None:return None
        from providers.astra.client import AstraClient,ProviderError
        client=AstraClient(self.native_astra_bridge)
        try:health=client.bridge_health()
        except (ProviderError,OSError,ValueError):health={"status":"error"}
        result={"kind":"astra","label":"Astra","connection":health["status"],
                "configured":True,"shared_context":True,"scope":"synthetic",
                "real_execution_verified":False}
        if "busy" in health:result["busy"]=health["busy"]
        if self.store is not None:
            # Do not deserialize the potentially large private world bundle
            # just to render progress. Expose aggregate counts only.
            with self.store.db() as c:
                job=c.execute("SELECT j.request_id FROM native_jobs j JOIN turns t ON t.request_id=j.request_id WHERE t.channel='chronicles' AND t.status='queued' AND j.stage='proposing'").fetchone()
            if job:
                try:result["world_progress"]=client.world_progress(job["request_id"])
                except (ProviderError,OSError,ValueError):pass
        return result
    def provider_status(self):
        if self.astra is not None:
            connection="busy" if self.store.running() else self.astra.status()
            return {"kind":"astra","label":"Astra","connection":connection,"shared_context":True,"configured":True,
                "real_local_execution_verified":False}
        return {"kind":"ollama" if self.model else "none","label":self.model or "Не подключён",
            "connection":"configured" if self.model else "offline","shared_context":False,"configured":bool(self.model)}
    def work(self):
        while not self.stop.is_set():
            if self.astra is not None:
                row=self.store.running()
                if row is None and self.astra.status()=="ready": row=self.store.claim()
                if row:
                    try:
                        reply=self.astra.advance(row,self.store.context(row["id"]))
                        self.store.finish(row["id"],row["attempt"],reply=reply)
                    except ProviderPending:
                        pass # keep exact external request ID, never auto-retry
                    except Exception:
                        self.store.finish(row["id"],row["attempt"],error="Astra не завершила запрос. Проверьте мост; повторная отправка отключена.")
                self.wake.wait(1); self.wake.clear()
                continue
            if self.model:
                row=self.store.claim()
                if row:
                    try:
                        reply=generate(self.model,self.store.context(row["id"]))
                        self.store.finish(row["id"],row["attempt"],reply=reply)
                    except Exception:
                        self.store.finish(row["id"],row["attempt"],
                            error="Локальная модель не ответила. Проверьте Ollama и имя модели, затем повторите.")
                    continue
            self.wake.wait(1); self.wake.clear()

class Handler(BaseHTTPRequestHandler):
    server_version="EdwardLocal/0.1"
    def setup(self):
        super().setup()
        self.connection.settimeout(15)
    def log_message(self,fmt,*args): pass
    @property
    def app(self): return self.server.app
    def host_ok(self):
        try:
            peer=ipaddress.ip_address(self.client_address[0])
            if not (peer.is_loopback or (self.server.lan and peer.version==4 and any(peer in n for n in PRIVATE_NETWORKS))):
                return False
            u=urlsplit("http://"+self.headers.get("Host",""))
            if u.username or u.password or u.path or u.query or u.fragment or u.port!=self.server.server_port: return False
            if u.hostname=="localhost": return True
            ip=ipaddress.ip_address(u.hostname)
            return ip.is_loopback or (self.server.lan and ip.version==4 and
                any(ip in n for n in PRIVATE_NETWORKS))
        except (ValueError,TypeError): return False
    def authenticated(self):
        try:
            jar=SimpleCookie(self.headers.get("Cookie",""))
            return hmac.compare_digest(jar["edward_session"].value,self.app.token)
        except (KeyError,ValueError,TypeError,CookieError): return False
    def output(self,status,body,mime,*,cookie=None):
        self.send_response(status)
        self.send_header("Content-Type",mime); self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store"); self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if cookie: self.send_header("Set-Cookie",cookie)
        self.end_headers(); self.wfile.write(body)
    def respond(self,status,data,**kw):
        self.output(status,json.dumps(data,ensure_ascii=False).encode(),"application/json; charset=utf-8",**kw)
    def body(self):
        if self.headers.get("Content-Type","").split(";")[0]!="application/json" or self.headers.get("Transfer-Encoding"):
            raise ValueError("Expected bounded JSON")
        length=int(self.headers.get("Content-Length","0"))
        if not 1<=length<=MAX_BODY: raise ValueError("Invalid body length")
        data=json.loads(self.rfile.read(length))
        if not isinstance(data,dict): raise ValueError("Expected JSON object")
        return data
    def do_GET(self):
        if not self.host_ok(): return self.respond(403,{"error":"Недопустимый адрес сервера"})
        u=urlsplit(self.path)
        if u.path in ASSETS:
            name,mime=ASSETS[u.path]
            return self.output(200,(STATIC/name).read_bytes(),mime)
        if not self.authenticated(): return self.respond(401,{"error":"Войдите в локальный чат"})
        try:
            q=parse_qs(u.query)
            ch=q.get("channel",["chronicles"])[0]
            if u.path=="/api/status":
                return self.respond(200,{"engine":"not_connected","sandbox_model":self.app.model,"canonical":False,
                    "history":"sqlite","model_context":"bounded","provider":self.app.provider_status(),"native_provider":self.app.native_provider_status(),"director":self.app.store.native_status()})
            if u.path=="/api/history":
                return self.respond(200,self.app.store.page(ch,before=int(q["before"][0]) if "before" in q else None,
                    include_world=q.get("view",[""])[0]=="1",known_world=q.get("world_digest",[None])[0]))
            if u.path=="/api/routes": return self.respond(200,{"routes":self.app.store.story_routes()})
            if u.path=="/api/world": return self.respond(200,{"world":self.app.store.world_reference(),"canonical":False})
            if u.path=="/api/overview": return self.respond(200,self.app.store.overview(ch))
            if u.path=="/api/bookmarks": return self.respond(200,self.app.store.bookmarks(ch,before=int(q["before"][0]) if "before" in q else None))
            if u.path=="/api/search":
                return self.respond(200,self.app.store.search(ch,q.get("q",[""])[0],
                    before=int(q["before"][0]) if "before" in q else None))
            if u.path=="/api/export":
                return self.respond(200,{"channel":ch,"canonical":False,"turns":self.app.store.export(ch),"overview":self.app.store.overview(ch),
                    "bookmarks":self.app.store.bookmark_ids(ch)})
            return self.respond(404,{"error":"Не найдено"})
        except (ValueError,KeyError): return self.respond(400,{"error":"Некорректный запрос"})
    def do_POST(self):
        if not self.host_ok() or self.headers.get("Origin")!="http://"+self.headers.get("Host",""):
            return self.respond(403,{"error":"Запрос только с локальной страницы"})
        try:
            data=self.body()
            if self.path=="/api/login":
                if not self.app.login(data.get("password")):
                    return self.respond(401,{"error":"Неверный пароль или слишком много попыток"})
                return self.respond(200,{"ok":True},cookie="edward_session="+self.app.token+"; HttpOnly; SameSite=Strict; Path=/")
            if not self.authenticated(): return self.respond(401,{"error":"Войдите в локальный чат"})
            if self.path=="/api/logout":
                return self.respond(200,{"ok":True},cookie="edward_session=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/")
            if self.path=="/api/send":
                ch=data.get("channel")
                if ch=="sandbox" and not (self.app.model or self.app.astra): return self.respond(409,{"error":"Подключите Astra или Ollama для песочницы"})
                row=self.app.store.send(ch,data.get("request_id"),data.get("text"),**({"command":data["command"]} if "command" in data else {})); self.app.wake.set()
                return self.respond(202,row)
            if self.path=="/api/story-feedback": return self.respond(200,self.app.store.story_feedback(data.get("id"),data.get("tag")))
            if self.path=="/api/bookmark": return self.respond(200,self.app.store.bookmark(data.get("channel"),data.get("id"),data.get("enabled")))
            if self.path=="/api/note": return self.respond(200,self.app.store.save_note(data.get("channel"),data.get("body"),data.get("revision")))
            if self.path=="/api/change":
                if data.get("action")=="retry" and self.app.astra:
                    return self.respond(409,{"error":"Повтор Astra отключён: внешний запрос нельзя воспроизводить автоматически"})
                if data.get("channel")=="sandbox" and data.get("action")=="retry" and not self.app.model:
                    return self.respond(409,{"error":"Песочница выключена"})
                row=self.app.store.change(data.get("channel"),data.get("id"),data.get("action")); self.app.wake.set()
                return self.respond(200,row)
            return self.respond(404,{"error":"Не найдено"})
        except Conflict as exc: return self.respond(409,{"error":str(exc)})
        except (ValueError,KeyError,TypeError,UnicodeError): return self.respond(400,{"error":"Некорректный запрос"})

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lan",action="store_true",help="Trusted private IPv4 LAN, HTTP only")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--local-pin",action="store_true",help="Loopback only: four-digit PIN, five failed attempts per five minutes")
    parser.add_argument("--lan-pin",action="store_true",help="Trusted LAN only: six-digit PIN, five failed attempts per five minutes")
    parser.add_argument("--native-astra-bridge",type=Path,help="Report native worker bridge health only; does not enable sandbox")
    parser.add_argument("--data",type=Path,default=Path.home()/".edward-local")
    providers=parser.add_mutually_exclusive_group()
    providers.add_argument("--model",help="Exact installed Ollama model; sandbox only")
    providers.add_argument("--astra-bridge",type=Path,help="Existing shared Astra bridge directory; synthetic sandbox only")
    a=parser.parse_args()
    if not 1024<=a.port<=65535: parser.error("Choose port 1024–65535")
    if a.data.resolve().is_relative_to(Path(__file__).resolve().parents[1]): parser.error("Keep private data outside repository")
    if a.local_pin and (a.lan or a.lan_pin):parser.error("--local-pin is loopback only")
    if a.lan_pin and not a.lan:parser.error("--lan-pin requires --lan")
    if a.native_astra_bridge and a.native_astra_bridge.resolve().is_relative_to(Path(__file__).resolve().parents[1]):parser.error("Keep bridge outside checkout")
    password=os.environ.get("EDWARD_WEB_PASSWORD") or getpass.getpass("PIN (4 цифры): " if a.local_pin else "PIN (6 цифр): " if a.lan_pin else "Пароль локального сайта (от 12 символов): ")
    try:validate_password(password,a.lan_pin,local_pin=a.local_pin)
    except ValueError as exc:parser.error(str(exc))
    if a.model and (not a.model.strip() or len(a.model)>200): parser.error("Invalid model name")
    with process_lock(a.data/"server.lock"):
        store=Store(a.data/"chat.sqlite3")
        astra=AstraSandbox(a.astra_bridge) if a.astra_bridge else None
        if astra:
            store.bind_provider("astra:"+str(astra.root))
            print("Astra: общий контекст; возможен расход кредитов. Используйте отдельный чат без разрешений на инструменты.")
        elif a.model: store.bind_provider("ollama:"+a.model)
        store.recover(preserve_running=bool(astra) or not a.model)
        app=App(store,password,a.model,astra,lan_pin=a.lan_pin,local_pin=a.local_pin,native_astra_bridge=a.native_astra_bridge)
        server=ThreadingHTTPServer(("0.0.0.0" if a.lan else "127.0.0.1",a.port),Handler)
        server.app=app; server.lan=a.lan
        worker=threading.Thread(target=app.work,daemon=True); worker.start()
        print(f"Хроники Эдварда: http://127.0.0.1:{a.port}")
        if a.lan: print(f"LAN: http://<IPv4 компьютера>:{a.port} — только доверенная сеть, без HTTPS.")
        print("Основной чат: очередь режиссёра, канон не подключён. Песочница: "+("Astra" if astra else a.model or "выключена"))
        try: server.serve_forever()
        except KeyboardInterrupt: pass
        finally:
            app.stop.set(); app.wake.set(); server.server_close(); worker.join(timeout=185)
if __name__=="__main__": main()
