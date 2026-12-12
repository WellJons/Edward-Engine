"""Persistent single-player conversations. SQLite is the chat journal, not canon."""
import os
import json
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
            CREATE TABLE IF NOT EXISTS native_publications(revision INTEGER PRIMARY KEY,request_id TEXT NOT NULL UNIQUE REFERENCES turns(request_id),pair_digest TEXT NOT NULL UNIQUE,bundle_digest TEXT NOT NULL UNIQUE,world_digest TEXT NOT NULL,private_json TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS native_requests(request_id TEXT PRIMARY KEY REFERENCES turns(request_id),base_pair TEXT,base_world TEXT);
            CREATE TABLE IF NOT EXISTS native_world_commands(request_id TEXT PRIMARY KEY REFERENCES native_requests(request_id),command TEXT NOT NULL CHECK(command='continue_world'));
            CREATE TABLE IF NOT EXISTS native_jobs(request_id TEXT PRIMARY KEY REFERENCES native_requests(request_id),stage TEXT NOT NULL,policy TEXT NOT NULL,candidate TEXT,approval TEXT,draft TEXT,error_code TEXT,updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS native_world_retries(request_id TEXT NOT NULL REFERENCES native_jobs(request_id),attempt INTEGER NOT NULL,candidate_hash TEXT NOT NULL,candidate TEXT NOT NULL,report TEXT,review_stage TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(request_id,attempt),UNIQUE(request_id,candidate_hash));
            CREATE TABLE IF NOT EXISTS native_world_reviews(request_id TEXT NOT NULL REFERENCES native_jobs(request_id),candidate_hash TEXT NOT NULL,stage TEXT NOT NULL,profile TEXT NOT NULL,report TEXT,updated_at TEXT NOT NULL,PRIMARY KEY(request_id,candidate_hash));
            CREATE TABLE IF NOT EXISTS native_source_directions(request_id TEXT PRIMARY KEY REFERENCES native_jobs(request_id),context_hash TEXT NOT NULL,approval_hash TEXT NOT NULL,profile TEXT NOT NULL,stage TEXT NOT NULL,plan TEXT,updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS native_planner_jobs(request_id TEXT NOT NULL REFERENCES native_jobs(request_id),draft_hash TEXT NOT NULL,stage TEXT NOT NULL,profile TEXT NOT NULL,proposal TEXT,updated_at TEXT NOT NULL,PRIMARY KEY(request_id,draft_hash));
            CREATE TABLE IF NOT EXISTS native_quality_attempts(request_id TEXT NOT NULL REFERENCES native_jobs(request_id),attempt INTEGER NOT NULL,stage TEXT NOT NULL,original_draft TEXT NOT NULL,brief_hash TEXT NOT NULL,inputs TEXT NOT NULL,plan TEXT NOT NULL,profile TEXT NOT NULL,report TEXT,repaired_draft TEXT,updated_at TEXT NOT NULL,PRIMARY KEY(request_id,attempt));
            CREATE TABLE IF NOT EXISTS world_reference(revision INTEGER PRIMARY KEY,digest TEXT NOT NULL UNIQUE,body TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS story_style_feedback(turn_id INTEGER PRIMARY KEY REFERENCES turns(id),tag TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS bookmarks(turn_id INTEGER PRIMARY KEY REFERENCES turns(id),created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS notes(channel TEXT PRIMARY KEY CHECK(channel IN ('chronicles','sandbox')), body TEXT NOT NULL, revision INTEGER NOT NULL, updated_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS channel_history ON turns(channel,id);
            CREATE UNIQUE INDEX IF NOT EXISTS one_active_turn ON turns(channel) WHERE status IN ('queued','running');
            """)
            from local_web.archive_storage import DDL
            c.executescript(DDL)
            from local_web.native_arc_catalog import DDL as ARC_DDL
            c.executescript(ARC_DDL)
            from local_web.native_preparation import DDL as PREPARATION_DDL
            c.executescript(PREPARATION_DDL)
            from local_web.delegated_review import DDL as DELEGATED_DDL
            c.executescript(DELEGATED_DDL)
            from local_web.delegated_world import DDL as WORLD_DELEGATION_DDL
            c.executescript(WORLD_DELEGATION_DDL)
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
    @staticmethod
    def _world_command(c,request_id):
        # Read-only audits of pre-command archives must remain supported.
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='native_world_commands'").fetchone():return None
        row=c.execute("SELECT command FROM native_world_commands WHERE request_id=?",(request_id,)).fetchone()
        return row["command"] if row else None

    @staticmethod
    def _require_world_boundary(c):
        from local_web.archive_storage import unpack
        from integrations.adventure_talemate_checkpoint import validate_session
        from integrations.adventure_turn_review import model_profile
        if not Store._native_enabled(c):
            raise Conflict("Автономное продолжение требует тестовой летописи")
        if Store._restored_enabled(c):return
        if not Store._quality_required(c):
            if not c.execute("SELECT 1 FROM settings WHERE key='astra_story_play' AND value='1'").fetchone():
                raise Conflict("Автономное продолжение требует строгой репетиции или режима истории Astra")
            row=c.execute("SELECT private_json,bundle_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
            if row is None:raise Conflict("Сначала требуется опубликованная сцена")
            from local_web.fast_play import story_predecessor
            story_predecessor(unpack(c,row["private_json"],row["bundle_digest"]))
            return
        if not c.execute("SELECT 1 FROM settings WHERE key='world_review_required' AND value='1'").fetchone():
            raise Conflict("Требуется независимая проверка мира")
        row=c.execute("SELECT private_json,bundle_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
        if row is None:raise Conflict("Сначала требуется опубликованная сцена")
        previous=unpack(c,row["private_json"],row["bundle_digest"])
        p=validate_session(previous["pair"])
        # Validate a saved fixture or exact local Ollama profile. The
        # proposal worker verifies actual installed artifacts before acting.
        model_profile(p["world"]["packet"])
        last=p["turns"][-1]["packet"]
        direction=previous["quality"]["receipt"]["packet"]["direction"]
        if last.get("boundary")=="player_decision" or direction["stop_reason"]!="natural_pause":
            raise Conflict("Сейчас требуется решение Эда, а не продолжение мира")

    def send(self,ch,request_id,text,*,command=None):
        channel(ch); text=message(text)
        if command is not None and (command!="continue_world" or ch!="chronicles" or text.casefold()!="продолжай"):
            raise ValueError("Invalid director command")
        if not isinstance(request_id,str): raise ValueError("Invalid request ID")
        request_id=str(uuid.UUID(request_id))
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            prior=c.execute("SELECT * FROM turns WHERE request_id=?",(request_id,)).fetchone()
            if prior:
                if prior["channel"]!=ch or prior["user_text"]!=text or self._world_command(c,request_id)!=command: raise Conflict("Request ID conflict")
                return dict(prior)
            if c.execute("SELECT 1 FROM turns WHERE channel=? AND status IN ('queued','running')",(ch,)).fetchone():
                raise Conflict("Предыдущий ход ещё не завершён")
            if command is not None:self._require_world_boundary(c)
            elif ch=="chronicles" and self._native_enabled(c) and not self._restored_enabled(c):
                from local_web.story_routes import requested_destination,resolve
                from integrations.adventure_story_combat import response_choice,RESPONSE_HINT
                story=c.execute("SELECT 1 FROM settings WHERE key='astra_story_play' AND value='1'").fetchone()
                destination=requested_destination(text)
                if destination is not None and not story:
                    raise Conflict("Маршруты доступны в режиме истории Astra")
                if story:
                    # The atomically published public scene already indicates
                    # the visible decision boundary. Ordinary input need not
                    # decompress the private history before it is queued.
                    ref=c.execute("SELECT body FROM world_reference ORDER BY revision DESC LIMIT 1").fetchone()
                    if ref and json.loads(ref["body"])["scene"]["description"]==RESPONSE_HINT and response_choice(text) is None:
                        raise Conflict(RESPONSE_HINT)
                    if destination is not None:
                        from local_web.archive_storage import unpack
                        last=c.execute("SELECT private_json,bundle_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
                        base=unpack(c,last["private_json"],last["bundle_digest"])["pair"] if last else None
                        try:resolve(base,text)
                        except ValueError as exc:raise Conflict(str(exc)) from exc
            if command is None and ch=="chronicles" and self._native_enabled(c) and text.casefold()=="продолжай":
                raise Conflict("Команда «Продолжай» не является действием Эда; используйте автономный режим")
            stamp=now()
            cur=c.execute("INSERT INTO turns(channel,request_id,user_text,status,created_at,updated_at) VALUES(?,?,?,'queued',?,?)",
                (ch,request_id,text,stamp,stamp))
            if ch=="chronicles" and self._native_enabled(c):
                head=c.execute("SELECT pair_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
                world=c.execute("SELECT digest FROM world_reference ORDER BY revision DESC LIMIT 1").fetchone()
                c.execute("INSERT INTO native_requests VALUES(?,?,?)",(request_id,head["pair_digest"] if head else None,world["digest"] if world else None))
                if command is not None:c.execute("INSERT INTO native_world_commands VALUES(?,?)",(request_id,command))
            return dict(c.execute("SELECT * FROM turns WHERE id=?",(cur.lastrowid,)).fetchone())
    def story_routes(self):
        from local_web.story_routes import choices
        with self.db() as c:
            if self._restored_enabled(c) or not self._native_enabled(c) or not c.execute("SELECT 1 FROM settings WHERE key='astra_story_play' AND value='1'").fetchone():
                return []
            from local_web.archive_storage import unpack
            last=c.execute("SELECT private_json,bundle_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
            return choices(unpack(c,last["private_json"],last["bundle_digest"])["pair"]) if last else []

    def story_feedback(self,turn_id,tag):
        from providers.astra.style_feedback import tags
        if type(turn_id) is not int or turn_id<1 or not isinstance(tag,str) or tag not in tags():
            raise ValueError("Invalid story style feedback")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT t.id FROM turns t JOIN native_publications p ON p.request_id=t.request_id WHERE t.id=? AND t.channel='chronicles' AND t.status='done'",(turn_id,)).fetchone()
            if row is None:raise Conflict("Оценивать можно только сохранённую сцену")
            old=c.execute("SELECT tag FROM story_style_feedback WHERE turn_id=?",(turn_id,)).fetchone()
            if old and old["tag"]!=tag:raise Conflict("Оценка этой сцены уже сохранена")
            c.execute("INSERT OR IGNORE INTO story_style_feedback VALUES(?,?,?)",(turn_id,tag,now()))
        return {"tag":tag}

    def story_arc_anchors(self):
        from local_web.native_arc_catalog import historical_anchor_refs
        with self.db() as c:
            return historical_anchor_refs(c)

    def story_style_profile(self):
        from providers.astra.style_feedback import profile_from_votes
        with self.db() as c:
            votes=c.execute("SELECT f.tag FROM story_style_feedback f JOIN turns t ON t.id=f.turn_id JOIN native_publications p ON p.request_id=t.request_id WHERE t.status='done' ORDER BY p.revision DESC LIMIT 256").fetchall()
        return profile_from_votes([[r["tag"]] for r in votes])

    def page(self,ch,before=None,limit=40,*,include_world=False,known_world=None):
        channel(ch)
        if type(limit) is not int or not 1<=limit<=100 or (before is not None and (type(before) is not int or before<1)):
            raise ValueError("Invalid page")
        with self.db() as c:
            if include_world:c.execute("BEGIN")
            q="SELECT turns.*,(SELECT revision FROM native_publications WHERE request_id=turns.request_id) AS native_revision,EXISTS(SELECT 1 FROM bookmarks WHERE turn_id=turns.id) AS bookmarked,(SELECT tag FROM story_style_feedback WHERE turn_id=turns.id) AS style_feedback FROM turns WHERE channel=?"; args=[ch]
            if before is not None: q+=" AND id<?"; args.append(before)
            rows=c.execute(q+" ORDER BY id DESC LIMIT ?",[*args,limit+1]).fetchall()
            active=c.execute("SELECT * FROM turns WHERE channel=? AND status IN ('queued','running')",(ch,)).fetchone()
            result={"turns":[dict(r) for r in reversed(rows[:limit])],"has_more":len(rows)>limit,
                    "active":dict(active) if active else None}
            if include_world:
                head=c.execute("SELECT revision FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
                result["director"]={"mode":"native_rehearsal" if self._native_enabled(c) else "draft_queue",
                    "revision":head["revision"] if head else 0,"canonical":False,"automatic_director":False}
                result["director"]["restored_local"]=self._restored_enabled(c)
                result["director"]["quality_required"]=self._quality_required(c)
                from local_web.jobs import public_job,public_worker
                result["director"]["job"]=public_job(c)
                result["director"]["worker"]=public_worker(c)
                from local_web.quality_queue import public_quality
                result["director"]["quality_job"]=public_quality(c)
                from local_web.planner_queue import public_planner
                result["director"]["planner_job"]=public_planner(c)
                from local_web.world_review_queue import public_world_review
                result["director"]["world_review_job"]=public_world_review(c)
                from local_web.source_direction import public_status
                result["director"]["source_direction_job"]=public_status(c)
                from local_web.delegated_review import public_status as delegated_status
                result["director"]["delegated_review_job"]=delegated_status(c)
                from local_web.delegated_world import public_status as world_delegate_status
                result["director"]["delegated_world_job"]=world_delegate_status(c)
                world=c.execute("SELECT digest,body FROM world_reference ORDER BY revision DESC LIMIT 1").fetchone()
                result["world_digest"]=world["digest"] if world else None
                if result["world_digest"]!=known_world or not world:
                    from local_web.world import packet
                    result["world"]=packet(json.loads(world["body"])) if world else None
                    if world and result["world"]["digest"]!=world["digest"]:raise ValueError("Stored public reference checksum differs")
            return result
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
    def recover(self,*,preserve_running=False):
        if preserve_running: return
        with self.db() as c:
            c.execute("UPDATE turns SET status='error',error=?,updated_at=? WHERE channel='sandbox' AND status='running'",
                ("Сервер перезапущен во время генерации. Повторите ход.",now()))
    def running(self):
        with self.db() as c:
            row=c.execute("SELECT * FROM turns WHERE channel='sandbox' AND status='running'").fetchone()
            return dict(row) if row else None
    def bind_provider(self,identity):
        """Keep sandbox requests attached to their exact provider across restarts."""
        if not isinstance(identity,str) or not identity.strip(): raise ValueError("Invalid provider")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT value FROM settings WHERE key='sandbox_provider'").fetchone()
            if ((row and row["value"]!=identity) or (not row and identity.startswith("astra:"))) and c.execute("SELECT 1 FROM turns WHERE channel='sandbox' LIMIT 1").fetchone():
                raise Conflict("Sandbox already bound to another provider; use another data directory")
            c.execute("INSERT INTO settings(key,value) VALUES('sandbox_provider',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(identity,))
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
            c.execute("BEGIN IMMEDIATE")
            if self._native_enabled(c): raise Conflict("Native rehearsal requires a reviewed publication bundle")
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
            return [dict(r) for r in c.execute("SELECT turns.*,(SELECT revision FROM native_publications WHERE request_id=turns.request_id) AS native_revision FROM turns WHERE channel=? ORDER BY id",(ch,))]

    def search(self,ch,query,before=None,limit=30):
        """Whole local archive, including Russian case-insensitive search."""
        channel(ch)
        if not isinstance(query,str) or not query.strip() or len(query)>200:
            raise ValueError("Invalid search text")
        if type(limit) is not int or not 1<=limit<=100 or (before is not None and (type(before) is not int or before<1)):
            raise ValueError("Invalid search page")
        needle=query.strip().casefold()
        sql="SELECT turns.*,(SELECT revision FROM native_publications WHERE request_id=turns.request_id) AS native_revision FROM turns WHERE channel=? AND (instr(fold(user_text),?)>0 OR instr(fold(reply),?)>0)"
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

    def overview(self,ch):
        channel(ch)
        with self.db() as c:
            counts=c.execute("SELECT count(*) AS turns,count(reply) AS replies,coalesce(sum(length(user_text)+coalesce(length(reply),0)),0) AS chars,min(created_at) AS since,max(updated_at) AS last FROM turns WHERE channel=?",(ch,)).fetchone()
            saved=c.execute("SELECT count(*) FROM bookmarks b JOIN turns t ON t.id=b.turn_id WHERE t.channel=?",(ch,)).fetchone()[0]
            note=c.execute("SELECT body,revision,updated_at FROM notes WHERE channel=?",(ch,)).fetchone()
        return dict(counts)|{"bookmarks":saved,"note":dict(note) if note else {"body":"","revision":0,"updated_at":None}}
    def bookmark(self,ch,id,enabled):
        channel(ch)
        if type(id) is not int or id<1 or type(enabled) is not bool: raise ValueError("Invalid bookmark")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if not c.execute("SELECT 1 FROM turns WHERE channel=? AND id=?",(ch,id)).fetchone():
                raise ValueError("Unknown turn")
            if enabled:
                c.execute("INSERT OR IGNORE INTO bookmarks(turn_id,created_at) VALUES(?,?)",(id,now()))
            else: c.execute("DELETE FROM bookmarks WHERE turn_id=?",(id,))
        return {"id":id,"bookmarked":enabled}
    def bookmarks(self,ch,before=None,limit=40):
        channel(ch)
        if type(limit) is not int or not 1<=limit<=100 or (before is not None and (type(before) is not int or before<1)):
            raise ValueError("Invalid bookmark page")
        sql="SELECT t.*,(SELECT revision FROM native_publications WHERE request_id=t.request_id) AS native_revision,1 AS bookmarked FROM turns t JOIN bookmarks b ON t.id=b.turn_id WHERE t.channel=?"
        args=[ch]
        if before is not None: sql+=" AND t.id<?"; args.append(before)
        with self.db() as c:
            rows=c.execute(sql+" ORDER BY t.id DESC LIMIT ?",[*args,limit+1]).fetchall()
        return {"turns":[dict(r) for r in rows[:limit]],"has_more":len(rows)>limit}
    def save_note(self,ch,body,revision):
        channel(ch)
        if not isinstance(body,str) or len(body)>12000 or type(revision) is not int or revision<0:
            raise ValueError("Invalid note")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            old=c.execute("SELECT revision FROM notes WHERE channel=?",(ch,)).fetchone()
            actual=old["revision"] if old else 0
            if actual!=revision: raise Conflict("Заметка изменена на другом устройстве. Обновите её перед сохранением.")
            stamp=now()
            c.execute("INSERT INTO notes(channel,body,revision,updated_at) VALUES(?,?,?,?) ON CONFLICT(channel) DO UPDATE SET body=excluded.body,revision=excluded.revision,updated_at=excluded.updated_at",(ch,body,revision+1,stamp))
        return {"body":body,"revision":revision+1,"updated_at":stamp}

    def bookmark_ids(self,ch):
        channel(ch)
        with self.db() as c:
            return [r[0] for r in c.execute("SELECT t.id FROM turns t JOIN bookmarks b ON t.id=b.turn_id WHERE t.channel=? ORDER BY t.id",(ch,))]

    def world_reference(self):
        from local_web.world import packet
        with self.db() as c:
            row=c.execute("SELECT digest,body FROM world_reference ORDER BY revision DESC LIMIT 1").fetchone()
        if not row:return None
        p=packet(json.loads(row["body"]))
        if p["digest"]!=row["digest"]:raise ValueError("Stored public reference checksum differs")
        return p

    def install_world_reference(self,reference,*,expected):
        """Only local trusted operator, never a browser/model write."""
        from local_web.world import packet
        p=packet(reference)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            old=c.execute("SELECT revision,digest FROM world_reference ORDER BY revision DESC LIMIT 1").fetchone()
            if old and old["digest"]==p["digest"]:return p
            if self._native_enabled(c): raise Conflict("Native rehearsal world updates require atomic publication")
            if (old["digest"] if old else None)!=expected:
                raise Conflict("Public reference changed; inspect current digest")
            if old and reference["revision"]<=old["revision"]:
                raise Conflict("Public reference revision must advance")
            c.execute("INSERT INTO world_reference VALUES(?,?,?,?)",(reference["revision"],p["digest"],
                json.dumps(reference,ensure_ascii=False),now()))
        return p

    @staticmethod
    def _native_enabled(c):
        return c.execute("SELECT 1 FROM settings WHERE key='director_mode' AND value='native_rehearsal'").fetchone() is not None

    def enable_native(self):
        """Explicit opt-in on a fresh timeline; never relabel old drafts."""
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if self._native_enabled(c):return
            if c.execute("SELECT 1 FROM turns WHERE channel='chronicles' LIMIT 1").fetchone() or c.execute("SELECT 1 FROM world_reference LIMIT 1").fetchone():
                raise Conflict("Use a fresh private data directory for native rehearsal")
            c.execute("INSERT INTO settings(key,value) VALUES('director_mode','native_rehearsal')")

    def configure_story_play(self,enabled):
        """Set by explicit foreground launcher; not a canonical mode."""
        if type(enabled) is not bool:raise ValueError("Expected story mode flag")
        if enabled:
            from local_web.fast_play import eligible
            eligible(self)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if enabled and (not self._native_enabled(c) or self._quality_required(c)):
                raise Conflict("Story mode requires non-strict native rehearsal")
            old=c.execute("SELECT value FROM settings WHERE key='astra_story_play'").fetchone()
            if bool(old and old["value"]=="1")==enabled:return
            if c.execute("SELECT 1 FROM turns WHERE channel='chronicles' AND status IN ('queued','running')").fetchone():
                raise Conflict("Finish the pending turn before switching story mode")
            c.execute("INSERT INTO settings(key,value) VALUES('astra_story_play',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",("1" if enabled else "0",))

    @staticmethod
    def _quality_required(c):
        return c.execute("SELECT 1 FROM settings WHERE key='quality_required' AND value='1'").fetchone() is not None

    def enable_quality(self):
        """Select strict quality rehearsal before any Chronicle turn."""
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if not self._native_enabled(c):raise Conflict("Enable native rehearsal first")
            if self._quality_required(c):return
            if c.execute("SELECT 1 FROM turns WHERE channel='chronicles' LIMIT 1").fetchone():
                raise Conflict("Quality mode requires a fresh Chronicle timeline")
            c.execute("INSERT INTO settings(key,value) VALUES('quality_required','1')")

    def quality_required(self):
        with self.db() as c:return self._quality_required(c)

    def enable_world_review(self):
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if not self._quality_required(c):raise Conflict("Strict quality rehearsal required")
            if c.execute("SELECT 1 FROM settings WHERE key='world_review_required' AND value='1'").fetchone():return
            if c.execute("SELECT 1 FROM turns WHERE channel='chronicles' LIMIT 1").fetchone():
                raise Conflict("World review mode requires a fresh Chronicle timeline")
            c.execute("INSERT INTO settings(key,value) VALUES('world_review_required','1')")

    def world_review_required(self):
        with self.db() as c:
            return c.execute("SELECT 1 FROM settings WHERE key='world_review_required' AND value='1'").fetchone() is not None

    def native_status(self):
        with self.db() as c:
            enabled=self._native_enabled(c)
            row=c.execute("SELECT revision FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
            from local_web.jobs import public_job,public_worker
            job=public_job(c);worker=public_worker(c);quality=self._quality_required(c);restored=self._restored_enabled(c)
            from local_web.quality_queue import public_quality
            quality_job=public_quality(c)
            from local_web.planner_queue import public_planner
            planner_job=public_planner(c)
            from local_web.world_review_queue import public_world_review
            world_review_job=public_world_review(c)
            from local_web.source_direction import public_status
            source_direction_job=public_status(c)
            from local_web.delegated_review import public_status as delegated_status
            delegated_review_job=delegated_status(c)
            from local_web.delegated_world import public_status as world_delegate_status
            delegated_world_job=world_delegate_status(c)
        return {"mode":"native_rehearsal" if enabled else "draft_queue",
                "revision":row["revision"] if row else 0,"canonical":False,
                "automatic_director":False,"restored_local":restored,"job":job,"worker":worker,"quality_required":quality,"quality_job":quality_job,"planner_job":planner_job,"world_review_job":world_review_job,"source_direction_job":source_direction_job,"delegated_review_job":delegated_review_job,"delegated_world_job":delegated_world_job}

    def native_previous(self):
        """Private local review only; never exposed through the HTTP API."""
        with self.db() as c:
            if not self._native_enabled(c):raise Conflict("Native rehearsal not enabled")
            from local_web.archive_storage import unpack
            c.execute("BEGIN")
            row=c.execute("SELECT private_json,bundle_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
            return unpack(c,row["private_json"],row["bundle_digest"]) if row else None

    def native_history(self):
        """Director-only immutable publication history; no HTTP projection."""
        with self.db() as c:
            if not self._native_enabled(c):raise Conflict("Native rehearsal not enabled")
            from local_web.archive_storage import unpack
            c.execute("BEGIN")
            return [unpack(c,r["private_json"],r["bundle_digest"]) for r in c.execute("SELECT private_json,bundle_digest FROM native_publications ORDER BY revision")]

    def iter_native_history(self,*,expected_head):
        """Stream validated archive rows at one snapshot; do not load N full saves.

        The caller already obtained the exact head. Verify the same head in
        the read transaction; abort rather than combine two revisions.
        Publication and semantic validators remain in the caller.
        """
        from local_web.archive_storage import unpack
        with self.db() as c:
            c.execute("BEGIN")
            if not self._native_enabled(c):raise Conflict("Native rehearsal not enabled")
            head=c.execute("SELECT pair_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
            if (head["pair_digest"] if head else None)!=expected_head:
                raise Conflict("Native archive head changed before memory retrieval")
            for row in c.execute("SELECT private_json,bundle_digest FROM native_publications ORDER BY revision"):
                yield unpack(c,row["private_json"],row["bundle_digest"])

    def iter_native_quality(self,*,prior,expected_head):
        """Director-only source receipts; no historical world reconstruction."""
        from local_web.archive_storage import iter_quality
        with self.db() as c:
            c.execute("BEGIN")
            if not self._native_enabled(c):raise Conflict("Native rehearsal not enabled")
            yield from iter_quality(c,prior,expected_head=expected_head)

    def native_base(self):
        """Private local CLI only, never returned by HTTP."""
        previous=self.native_previous()
        return previous["pair"] if previous else None


    @staticmethod
    def _restored_enabled(c):
        return c.execute("SELECT 1 FROM settings WHERE key='restored_initial'").fetchone() is not None

    def enable_restored(self,initial):
        from local_web.native_publication import restored_boundary,restored_reference
        from local_web.archive_storage import put,encode,hash_text
        from local_web.world import packet
        restored_boundary(initial)
        if initial["status"]!="native_restored_initial_session":
            raise ValueError("Initial stopped migrated session required")
        reference=restored_reference(initial,0)
        public=packet(reference)
        ident=hash_text(encode(initial))
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            old=c.execute("SELECT value FROM settings WHERE key='restored_initial'").fetchone()
            if old:
                if old["value"]!=ident:raise Conflict("Restored timeline belongs to a different initial session")
                return
            if (not self._native_enabled(c) or self._quality_required(c)
                or c.execute("SELECT 1 FROM turns WHERE channel='chronicles' LIMIT 1").fetchone()
                or c.execute("SELECT 1 FROM world_reference LIMIT 1").fetchone()
                or c.execute("SELECT 1 FROM native_publications LIMIT 1").fetchone()):
                raise Conflict("Use a fresh private web data directory for restored Chronicles")
            c.execute("INSERT INTO settings VALUES('restored_initial',?)",(put(c,initial),))
            c.execute("INSERT INTO world_reference VALUES(?,?,?,?)",(0,public["digest"],
                json.dumps(reference,ensure_ascii=False),now()))

    def restored_base(self):
        from local_web.archive_storage import get,unpack
        with self.db() as c:
            c.execute("BEGIN")
            row=c.execute("SELECT value FROM settings WHERE key='restored_initial'").fetchone()
            if row is None:raise Conflict("Restored timeline not configured")
            last=c.execute("SELECT revision,private_json,bundle_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
            if not last:return 0,get(c,row["value"])
            bundle=unpack(c,last["private_json"],last["bundle_digest"])
            if bundle.get("restored_local") is not True:raise Conflict("Mixed native timeline")
            return last["revision"],bundle["pair"]

    def restored_publish(self,request_id,saved):
        """One atomic chat + native checkpoint + archive commit, no fixture conversion."""
        from local_web.native_publication import prepare_restored_publication
        revision,base=self.restored_base()
        with self.db() as c:
            row=c.execute("SELECT t.user_text,t.status,n.base_pair,n.base_world FROM turns t JOIN native_requests n ON n.request_id=t.request_id WHERE t.request_id=? AND t.channel='chronicles'",(request_id,)).fetchone()
            if not row or row["status"]!="queued":raise Conflict("No exact pending restored request")
            command=self._world_command(c,request_id)
            action=None if command=="continue_world" else row["user_text"]
        ready=prepare_restored_publication(saved,base=base,action=action,revision=revision+1)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if not self._restored_enabled(c):raise Conflict("Restored timeline disabled")
            head=c.execute("SELECT revision,pair_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
            world=c.execute("SELECT revision,digest FROM world_reference ORDER BY revision DESC LIMIT 1").fetchone()
            job=c.execute("SELECT stage FROM native_jobs WHERE request_id=?",(request_id,)).fetchone()
            if ((head["revision"] if head else 0)!=revision
                or (head["pair_digest"] if head else None)!=row["base_pair"]
                or not world or world["digest"]!=row["base_world"] or world["revision"]!=revision
                or not job or job["stage"]!="proposing" or self._world_command(c,request_id)!=command):
                raise Conflict("Stale restored proposal")
            stamp=now()
            cur=c.execute("UPDATE turns SET reply=?,status='done',updated_at=? WHERE request_id=? AND channel='chronicles' AND status='queued' AND user_text=?",
                (ready["reply"],stamp,request_id,row["user_text"]))
            if cur.rowcount!=1:raise Conflict("Restored request no longer pending")
            ref=ready["world"]["reference"]
            c.execute("INSERT INTO world_reference VALUES(?,?,?,?)",(ref["revision"],ready["world"]["digest"],json.dumps(ref,ensure_ascii=False),stamp))
            c.execute("INSERT INTO native_publications VALUES(?,?,?,?,?,?,?)",(ready["revision"],request_id,ready["pair_digest"],ready["bundle_digest"],ready["world"]["digest"],ready["private_json"],stamp))
        return {"revision":ready["revision"],"canonical":False}

    def native_publish(self,request_id,bundle):
        from local_web.native_publication import prepare_publication,encode
        from local_web.archive_storage import pack,unpack,index_quality
        from hashlib import sha256
        # Idempotent exact replay, including after server crash. The public
        # status never includes hashes or private payloads.
        with self.db() as c:
            if not self._native_enabled(c) or self._restored_enabled(c):raise Conflict("Expected original fixture publication mode")
            prior=c.execute("SELECT revision,bundle_digest FROM native_publications WHERE request_id=?",(request_id,)).fetchone()
            if prior:
                if prior["bundle_digest"]!=sha256(encode(bundle).encode("utf-8")).hexdigest():raise Conflict("Different publication for completed request")
                return {"revision":prior["revision"],"canonical":False}
            request=c.execute("SELECT t.user_text,t.status,n.base_pair,n.base_world FROM turns t JOIN native_requests n ON n.request_id=t.request_id WHERE t.request_id=? AND t.channel='chronicles'",(request_id,)).fetchone()
            if not request or request["status"]!="queued":raise Conflict("No exact pending native request")
            command=self._world_command(c,request_id)
            if command is not None:self._require_world_boundary(c)
            action=None if command=="continue_world" else request["user_text"]
            if self._quality_required(c) and "quality" not in bundle:raise Conflict("Saga quality receipt required")
            self._check_job_bundle(c,request_id,bundle)
            base=c.execute("SELECT private_json,bundle_digest FROM native_publications WHERE pair_digest=?",(request["base_pair"],)).fetchone()
            if bool(base)!=bool(request["base_pair"]):raise Conflict("Missing native base")
            previous=unpack(c,base["private_json"],base["bundle_digest"]) if base else None
            base=previous["pair"] if previous else None
        if previous is not None and "quality" in previous and "quality" not in bundle:
            raise Conflict("Established quality chain cannot be downgraded")
        if "quality" in bundle:
            ready=prepare_publication(bundle,base=base,action=action,previous=previous)
        else:
            ready=prepare_publication(bundle,base=base,action=action)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            prior=c.execute("SELECT revision,bundle_digest FROM native_publications WHERE request_id=?",(request_id,)).fetchone()
            if prior:
                if prior["bundle_digest"]!=ready["bundle_digest"]:raise Conflict("Different publication for completed request")
                return {"revision":prior["revision"],"canonical":False}
            if self._quality_required(c) and "quality" not in bundle:raise Conflict("Saga quality receipt required")
            self._check_job_bundle(c,request_id,bundle)
            if self._world_command(c,request_id)!=command:raise Conflict("Native request command changed")
            if command is not None:self._require_world_boundary(c)
            head=c.execute("SELECT revision,pair_digest FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
            world=c.execute("SELECT revision,digest FROM world_reference ORDER BY revision DESC LIMIT 1").fetchone()
            if ((head["pair_digest"] if head else None)!=request["base_pair"]
                or (world["digest"] if world else None)!=request["base_world"]
                or ready["revision"]!=(head["revision"]+1 if head else 1)):
                raise Conflict("Native request belongs to a stale base")
            ref=ready["world"]["reference"]
            if ref["revision"]!=(world["revision"]+1 if world else 1):
                raise Conflict("Public reference revision must follow exact native turn")
            stamp=now()
            cur=c.execute("UPDATE turns SET reply=?,status='done',updated_at=? WHERE request_id=? AND channel='chronicles' AND status='queued' AND user_text=?",
                (ready["reply"],stamp,request_id,request["user_text"]))
            if cur.rowcount!=1:raise Conflict("Native request no longer pending")
            c.execute("INSERT INTO world_reference VALUES(?,?,?,?)",(ref["revision"],ready["world"]["digest"],json.dumps(ref,ensure_ascii=False),stamp))
            stored=pack(c,ready["private_json"],ready["bundle_digest"])
            c.execute("INSERT INTO native_publications VALUES(?,?,?,?,?,?,?)",(ready["revision"],request_id,ready["pair_digest"],ready["bundle_digest"],ready["world"]["digest"],stored,stamp))
            index_quality(c,bundle,ready["revision"],ready["pair_digest"],ready["bundle_digest"])
        return {"revision":ready["revision"],"canonical":False}

    @staticmethod
    def _check_job_bundle(c,request_id,bundle):
        from local_web.quality_queue import require_publishable
        from local_web.native_preparation import require_candidate
        require_candidate(c,request_id,bundle.get("candidate",{}))
        require_publishable(c,request_id,bundle)
        from local_web.delegated_review import require_publishable as require_delegated
        require_delegated(c,request_id,bundle)
        job=c.execute("SELECT stage,candidate,approval,draft FROM native_jobs WHERE request_id=?",(request_id,)).fetchone()
        required=c.execute("SELECT 1 FROM settings WHERE key='world_review_required' AND value='1'").fetchone()
        from local_web.source_direction import required as direction_required,ready as direction_ready
        if job is None:
            if required or direction_required(c):raise Conflict("Reviewed native world job required")
            return
        if job["stage"]!="narrative_review":raise Conflict("Orchestrated native request has not reached narrative review")
        if direction_required(c):direction_ready(c,request_id,json.loads(job["approval"]))
        if required:
            from local_web.world_review_queue import require_approval
            require_approval(c,request_id,json.loads(job["candidate"]),json.loads(job["approval"]))
        if (bundle.get("candidate")!=json.loads(job["candidate"]) or bundle.get("approval")!=json.loads(job["approval"])
            or bundle.get("narrative",{}).get("packet",{}).get("draft")!=json.loads(job["draft"])):
            raise Conflict("Publication differs from exact orchestrated review artifacts")
