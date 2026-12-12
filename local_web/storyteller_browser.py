"""Small loopback-only chat for the direct narrator; no simulation workers."""
from __future__ import annotations

import argparse
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from local_web.storyteller import Chronicle
from providers.astra.client import AstraClient, ProviderError

PAGE = """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Хроники Эдварда</title><style>
*{box-sizing:border-box}body{margin:0;background:#171715;color:#eee8db;font:18px/1.65 Georgia,serif}
main{max-width:820px;margin:auto;padding:20px 20px 150px}h1{font-size:26px;margin:0 0 20px}
article{white-space:pre-wrap;margin:24px 0;overflow-wrap:anywhere}
.action{color:#c6a575;font:16px/1.5 system-ui;padding:12px;border-left:2px solid #8a714b}
footer{position:fixed;bottom:0;left:0;right:0;background:#22211f;border-top:1px solid #49433a;padding:12px}
form{max-width:800px;margin:auto;display:flex;gap:8px}textarea{flex:1;min-width:0;background:#171715;color:#eee8db;border:1px solid #6c6252;border-radius:8px;padding:12px;font:16px system-ui;resize:vertical}
button{color:#f4ead6;background:#4a3b2b;border:1px solid #8a714b;border-radius:7px;padding:9px 14px;cursor:pointer}
button:disabled{opacity:.5;cursor:default}#status{max-width:800px;margin:5px auto;font:13px system-ui;color:#c6a575}
</style></head><body><main><h1>Хроники Эдварда</h1><button id="older" hidden>Ранее</button><div id="history"></div></main>
<footer><form id="form"><textarea id="action" rows="2" placeholder="Что делает Эд?"></textarea><button id="send">Отправить</button><button type="button" id="continue">Продолжай</button></form>
<div id="status" role="status"></div><button id="discard" hidden>Отбросить незавершённую сцену</button></footer>
<script>
const token=__TOKEN__,history=document.getElementById('history'),status=document.getElementById('status'),
form=document.getElementById('form'),action=document.getElementById('action'),
send=document.getElementById('send'),next=document.getElementById('continue'),
older=document.getElementById('older'),discard=document.getElementById('discard');
let before=null,pending=false,busy=false;
function render(row){const block=document.createElement('section'),a=document.createElement('div'),s=document.createElement('article');
a.className='action';a.textContent='Эд: '+row.action;s.textContent=row.scene;block.append(a,s);return block;}
function controls(){action.disabled=busy||pending;send.disabled=busy;next.disabled=busy||pending;
send.textContent=pending?'Получить ответ':'Отправить';discard.hidden=!pending||busy;}
async function load(reset=true){
const r=await fetch('/history'+(!reset&&before!==null?'?before='+before:'')),d=await r.json();
if(!r.ok)throw Error(d.error||'Ошибка загрузки');
const fragment=document.createDocumentFragment();for(const row of d.rows)fragment.append(render(row));
if(reset)history.replaceChildren(fragment);else history.prepend(fragment);
if(d.rows.length)before=d.rows[0].number;
older.hidden=d.rows.length<30;pending=d.pending;controls();
if(reset)window.scrollTo(0,document.body.scrollHeight);
}
async function request(path,data){
if(busy)return;busy=true;controls();status.textContent='Астра пишет сцену…';
try{const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Story-Token':token},body:JSON.stringify(data)});
const d=await r.json();if(!r.ok)throw Error(d.error||'Запрос не завершён');
action.value='';status.textContent='';}
catch(e){status.textContent=e.message;}
finally{busy=false;try{await load();}catch(e){status.textContent=e.message;}controls();}
}
form.onsubmit=e=>{e.preventDefault();if(pending||action.value.trim())request('/turn',{action:pending?null:action.value.trim()});};
next.onclick=()=>request('/turn',{action:'Продолжай'});
older.onclick=()=>load(false).catch(e=>status.textContent=e.message);
discard.onclick=()=>{if(confirm('Отбросить только незавершённую сцену? Поздний ответ не сохранится.'))request('/discard',{});};
load().catch(e=>status.textContent=e.message);
</script></body></html>"""


def serve(data, client, port):
    token = secrets.token_urlsafe(32)
    lock = threading.Lock()
    hosts = {"127.0.0.1:"+str(port), "localhost:"+str(port)}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, code, payload, mime="application/json"):
            if not isinstance(payload, bytes):
                payload=json.dumps(payload,ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type",mime+"; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("Content-Length",str(len(payload)))
            self.end_headers()
            try:self.wfile.write(payload)
            except (BrokenPipeError,ConnectionResetError):pass

        def trusted_host(self):
            return self.headers.get("Host") in hosts

        def do_GET(self):
            if not self.trusted_host():
                return self.respond(403,{"error":"Loopback host required"})
            parsed=urlparse(self.path)
            if parsed.path=="/":
                return self.respond(200,PAGE.replace("__TOKEN__",json.dumps(token)).encode("utf-8"),"text/html")
            if parsed.path!="/history":
                return self.respond(404,{"error":"Not found"})
            c=Chronicle(data)
            try:
                before=parse_qs(parsed.query).get("before",[None])[0]
                before=int(before) if before is not None else None
                if before is not None and not 1<=before<=2**63-1:raise ValueError("Invalid history cursor")
                self.respond(200,{"rows":c.history(before=before),"pending":c.pending() is not None})
            except ValueError as exc:self.respond(400,{"error":str(exc)})
            finally:c.close()

        def do_POST(self):
            if not self.trusted_host() or self.headers.get("X-Story-Token")!=token:
                return self.respond(403,{"error":"Local session token required"})
            if self.path not in ("/turn","/discard"):
                return self.respond(404,{"error":"Not found"})
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=100000:raise ValueError("Invalid request size")
                body=json.loads(self.rfile.read(length))
                if not isinstance(body,dict):raise ValueError("Expected object")
            except (ValueError,UnicodeError) as exc:return self.respond(400,{"error":str(exc)})
            if not lock.acquire(blocking=False):
                return self.respond(409,{"error":"Предыдущий запрос ещё выполняется"})
            c=None
            try:
                c=Chronicle(data)
                if self.path=="/discard":
                    c.discard_pending()
                else:
                    action=body.get("action")
                    if action is not None and not isinstance(action,str):raise ValueError("Invalid action")
                    c.advance(client,action)
                self.respond(200,{"ok":True})
            except (ProviderError,ValueError,OSError) as exc:
                self.respond(409,{"error":str(exc)})
            finally:
                if c is not None:c.close()
                lock.release()

    with ThreadingHTTPServer(("127.0.0.1",port),Handler) as server:
        print("Хроники Эдварда: http://127.0.0.1:"+str(port),flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
