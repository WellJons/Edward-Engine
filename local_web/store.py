"""Persistent single-player conversations. SQLite is the chat journal, not canon."""
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path

CHANNELS={"chronicles","sandbox"}
MAX_TEXT=16000
class Conflict(ValueError): pass
def now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def channel(value):
    if not isinstance(value,str) or value not in CHANNELS: raise ValueError("Invalid channel")
    return value
def message(value):
    if not isinstance(value,str) or not value.strip() or len(value)>MAX_TEXT: raise ValueError("Message: 1–16000 characters")
    return value.strip()

class Store:
    def __init__(self,path):
        self.path=Path(path).resolve()
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        try:
            fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        with self.db() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("""
            CREATE TABLE IF NOT EXISTS turns(
              id INTEGER PRIMARY KEY AUTOINCREMENT, channel TEXT NOT NULL CHECK(channel IN ('chronicles','sandbox')),
              request_id TEXT NOT NULL UNIQUE, user_text TEXT NOT NULL, reply TEXT,
              status TEXT NOT NULL CHECK(status IN ('queued','running','done','error','cancelled')),
              created_at TEXT NOT NULL, updated_at TEXT NOT NULL, attempt INTEGER NOT NULL DEFAULT 0,error TEXT
            );
            CREATE INDEX IF NOT EXISTS channel_history ON turns(channel,id);
            CREATE UNIQUE INDEX IF NOT EXISTS one_active_turn ON turns(channel) WHERE status IN ('queued','running');
            """)
    @contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=10)
        c.row_factory=sqlite3.Row
        c.create_function("fold",1,lambda text:(text or "").casefold(),deterministic=True)
        try:
            yield c
            c.commit()
        except BaseException:
            c.rollback(); raise
        finally: c.close()
    def send(self,ch,request_id,text):
        channel(ch); text=message(text)
        if not isinstance(request_id,str): raise ValueError("Invalid request ID")
        request_id=str(uuid.UUID(request_id))
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            prior=c.execute("SELECT * FROM turns WHERE request_id=?",(request_id,)).fetchone()
            if prior:
                if prior["channel"]!=ch or prior["user_text"]!=text: raise Conflict("Request ID conflict")
                return dict(prior)
            if c.execute("SELECT 1 FROM turns WHERE channel=? AND status IN ('queued','running')",(ch,)).fetchone():
                raise Conflict("Предыдущий ход ещё не завершён")
            stamp=now()
            cur=c.execute("INSERT INTO turns(channel,request_id,user_text,status,created_at,updated_at) VALUES(?,?,?,'queued',?,?)",
                (ch,request_id,text,stamp,stamp))
            return dict(c.execute("SELECT * FROM turns WHERE id=?",(cur.lastrowid,)).fetchone())
    def page(self,ch,before=None,limit=40):
        channel(ch)
        if type(limit) is not int or not 1<=limit<=100 or (before is not None and (type(before) is not int or before<1)):
            raise ValueError("Invalid page")
        with self.db() as c:
            q="SELECT * FROM turns WHERE channel=?"; args=[ch]
            if before is not None: q+=" AND id<?"; args.append(before)
            rows=c.execute(q+" ORDER BY id DESC LIMIT ?",[*args,limit+1]).fetchall()
            active=c.execute("SELECT * FROM turns WHERE channel=? AND status IN ('queued','running')",(ch,)).fetchone()
            return {"turns":[dict(r) for r in reversed(rows[:limit])],"has_more":len(rows)>limit,
                    "active":dict(active) if active else None}
    def claim(self):
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT * FROM turns WHERE channel='sandbox' AND status='queued' ORDER BY id LIMIT 1").fetchone()
            if not row: return None
            c.execute("UPDATE turns SET status='running',attempt=attempt+1,updated_at=?,error=NULL WHERE id=?",(now(),row["id"]))
            return dict(c.execute("SELECT * FROM turns WHERE id=?",(row["id"],)).fetchone())
    def finish(self,id,attempt,*,reply=None,error=None):
        if (reply is None)==(error is None): raise ValueError("Provide one result")
        if reply is not None: reply=message(reply)
        with self.db() as c:
            cur=c.execute("UPDATE turns SET status=?,reply=?,error=?,updated_at=? WHERE id=? AND channel='sandbox' AND status='running' AND attempt=?",
                ("done" if error is None else "error",reply,error,now(),id,attempt))
            if cur.rowcount!=1: raise Conflict("Stale sandbox result")
    def recover(self):
        with self.db() as c:
            c.execute("UPDATE turns SET status='error',error=?,updated_at=? WHERE channel='sandbox' AND status='running'",
                ("Сервер перезапущен во время генерации. Повторите ход.",now()))
    def change(self,ch,id,action):
        channel(ch)
        if type(id) is not int or id<1 or action not in ("retry","cancel"): raise ValueError("Invalid action")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT * FROM turns WHERE id=? AND channel=?",(id,ch)).fetchone()
            if not row: raise ValueError("Turn not found")
            if action=="retry":
                if ch!="sandbox" or row["status"]!="error": raise Conflict("Нельзя повторить этот ход")
                if c.execute("SELECT 1 FROM turns WHERE channel=? AND (id>? OR status IN ('queued','running'))",(ch,id)).fetchone():
                    raise Conflict("Повторить можно только последний неудачный ход")
                status="queued"
            else:
                if row["status"] not in ("queued","error"): raise Conflict("Нельзя отменить этот ход")
                status="cancelled"
            c.execute("UPDATE turns SET status=?,error=NULL,updated_at=? WHERE id=?",(status,now(),id))
            return dict(c.execute("SELECT * FROM turns WHERE id=?",(id,)).fetchone())
    def director_reply(self,request_id,text):
        """Trusted local operator's draft ONLY, never a canonical turn."""
        text=message(text)
        with self.db() as c:
            cur=c.execute("UPDATE turns SET reply=?,status='done',updated_at=? WHERE request_id=? AND channel='chronicles' AND status='queued'",
                (text,now(),request_id))
            if cur.rowcount!=1: raise Conflict("No exact queued director request")
    def context(self,id,max_chars=20000,max_turns=12):
        with self.db() as c:
            turn=c.execute("SELECT * FROM turns WHERE id=? AND channel='sandbox' AND status='running'",(id,)).fetchone()
            if not turn: raise Conflict("No running sandbox turn")
            rows=c.execute("SELECT user_text,reply FROM turns WHERE channel='sandbox' AND status='done' AND id<? ORDER BY id DESC LIMIT ?",(id,max_turns)).fetchall()
        current=turn["user_text"]; budget=max(0,max_chars-len(current)); pairs=[]
        for r in rows:
            size=len(r["user_text"])+len(r["reply"])
            if size>budget: break
            pairs.append(r); budget-=size
        result=[]
        for r in reversed(pairs):
            result.extend([{"role":"user","content":r["user_text"]},{"role":"assistant","content":r["reply"]}])
        return result+[{"role":"user","content":current}]
    def export(self,ch):
        channel(ch)
        with self.db() as c:
            return [dict(r) for r in c.execute("SELECT * FROM turns WHERE channel=? ORDER BY id",(ch,))]

    def search(self,ch,query,before=None,limit=30):
        """Whole local archive, including Russian case-insensitive search."""
        channel(ch)
        if not isinstance(query,str) or not query.strip() or len(query)>200:
            raise ValueError("Invalid search text")
        if type(limit) is not int or not 1<=limit<=100 or (before is not None and (type(before) is not int or before<1)):
            raise ValueError("Invalid search page")
        needle=query.strip().casefold()
        sql="SELECT * FROM turns WHERE channel=? AND (instr(fold(user_text),?)>0 OR instr(fold(reply),?)>0)"
        args=[ch,needle,needle]
        if before is not None: sql+=" AND id<?"; args.append(before)
        with self.db() as c:
            rows=c.execute(sql+" ORDER BY id DESC LIMIT ?",[*args,limit+1]).fetchall()
        return {"turns":[dict(r) for r in rows[:limit]],"has_more":len(rows)>limit}

    def backup(self,destination):
        """Consistent SQLite backup even while the HTTP server is running."""
        target=Path(destination).resolve()
        target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        os.close(fd)
        try:
            with self.db() as source:
                out=sqlite3.connect(target)
                try: source.backup(out)
                finally: out.close()
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return target
