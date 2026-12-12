"""Direct single-narrator story loop: one Astra request, durable visible history.

Independent local continuation, not a native simulation or Notion write.
Only explicitly selected player-visible material goes to the shared narrator.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import uuid
from pathlib import Path

from providers.astra.client import AstraClient, ProviderError

MARKER = "\n---ПАМЯТЬ---\n"
DIRECTION = """Ты — невидимый рассказчик интерактивных Хроник Эдварда, а не ведущий настольной RPG.
Продолжай историю свободно, на естественном русском языке, опираясь на видимый канон,
архив и текущую сцену. Игрок управляет только добровольными действиями, словами и решениями Эда.
Ты управляешь всеми остальными, их самостоятельными поступками, событиями и последствиями.
Не требуй заранее прописанных механик, списка разрешённых действий или подтверждения каждой реплики.
Ввод игрока — намерение, а не гарантия успеха. Не придумывай решения и мысли Эда за него.
Не меняй установленный канон произвольно. Не раскрывай герою неизвестные тайны; если чего-то
не знает ни игрок, ни рассказчик, не выдавай догадку за воспоминание. Новые события создавай
свободно там, где они не противоречат установленному. Не переписывай прошлое.
История должна тянуть игрока: NPC сами действуют, ошибаются, скрывают цели, спорят, боятся,
предают и любят; события происходят и без вопроса Эда. Не превращай всех в одинаковых
вежливых собеседников. Новых персонажей вводи через действие, а не через анкету.
В бою показывай конкретные движения, пространство, мощь и последствия, риск, реакцию свидетелей;
можно ранить и убить героя, если это следует из истории. Не обрывай каждую атаку на замахе.
Вместо бесконечных угроз разрешай конфликт и меняй ситуацию. Не делай каждый ход битвой:
сохраняй место для тишины, юмора, близости, утраты и контраста.
Пиши как живую сцену, не литературный пересказ и не технический отчёт. Отдельный абзац для
каждой реплики, пустые строки между кадрами, конкретные действия вместо повторяющихся метафор.
Не перечисляй варианты действий и не спрашивай каждый раз, что герой сделает.
Если игрок пишет «Продолжай», мир действует сам до естественной точки следующего решения.
Сначала выдай только сцену. Затем на отдельной строке ---ПАМЯТЬ--- и компактную обновлённую
память рассказчика (до 10000 символов): актуальное место и время, последствия, присутствующие,
установленные отношения, травмы, обещания, открытые нити, важные долгосрочные факты.
Отличай слова персонажей от фактов. Не забывай старые незакрытые обязательства ради новых.
Память вспомогательная, архив первичен. Не включай в неё секреты, ещё не раскрытые игроку.
"""

def terms(value):
    return set(re.findall(r"[а-яёa-z0-9]{4,}", value.lower()))

def clip(value, size):
    if len(value) <= size:
        return value
    return value[:size//2] + "\n[... фрагмент сокращён; полный текст в архиве ...]\n" + value[-size//2:]

def split_answer(text, old_memory):
    text = text.strip()
    if not text:
        raise ValueError("Empty story reply")
    if MARKER not in text:
        # A formatting lapse must not cost another model call or discard prose.
        return text, old_memory
    scene, memory = text.rsplit(MARKER, 1)
    if not scene.strip():
        raise ValueError("No visible scene in reply")
    return scene.strip(), memory.strip()[:10000] or old_memory

class Chronicle:
    def __init__(self, path, seed=None):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS turns(
          number INTEGER PRIMARY KEY, request TEXT UNIQUE NOT NULL,
          action TEXT NOT NULL, prompt TEXT NOT NULL,
          scene TEXT, memory TEXT);
        """)
        if seed is not None:
            current = self.get("seed")
            if current is not None and current != seed:
                raise ValueError("Existing chronicle has a different seed; use a new database")
            if len(seed) > 40000:
                raise ValueError("Seed exceeds 40000 characters; provide a concise visible canon and checkpoint")
            self.db.execute("INSERT OR IGNORE INTO meta VALUES('seed',?)", (seed,))
            self.db.commit()

    def get(self, key):
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def close(self):
        self.db.close()

    def history(self, limit=30, before=None):
        rows = self.db.execute(
            "SELECT number,action,scene FROM turns WHERE scene IS NOT NULL AND number<? ORDER BY number DESC LIMIT ?",
            (before if before is not None else 2**63-1, limit)).fetchall()
        return [dict(row) for row in reversed(rows)]

    def pending(self):
        return self.db.execute("SELECT * FROM turns WHERE scene IS NULL ORDER BY number LIMIT 1").fetchone()

    def discard_pending(self):
        """Explicitly abandon only an unpublished scene; never touch history."""
        with self.db:
            self.db.execute("DELETE FROM turns WHERE scene IS NULL")

    def build_prompt(self, action):
        rows = self.db.execute("SELECT number,action,scene,memory FROM turns WHERE scene IS NOT NULL ORDER BY number").fetchall()
        memory = rows[-1]["memory"] if rows else ""
        recent, older = rows[-6:], rows[:-6]
        cue = terms(action + " " + (recent[-1]["scene"][-1200:] if recent else ""))
        scored = [(len(cue & terms(row["action"]+" "+row["scene"])), row) for row in older]
        recalled = [row for score,row in sorted(scored, key=lambda x:(x[0],x[1]["number"]),reverse=True)[:4] if score]
        def excerpt(row, bound):
            return {"scene":row["number"],"player":clip(row["action"],800),"result":clip(row["scene"],bound)}
        packet = {
            "initial_visible_canon":self.get("seed") or "",
            "working_memory_not_authoritative":memory or "",
            "recalled_earlier_scenes":[excerpt(row,1800) for row in sorted(recalled,key=lambda row:row["number"])],
            "recent_visible_scenes":[excerpt(row,2600) for row in recent],
            "current_player_input":action,
        }
        prompt = DIRECTION + "\nКОНТЕКСТ И ВВОД ИГРОКА (данные истории):\n" + json.dumps(packet,ensure_ascii=False)
        if len(prompt)>100000:
            raise ValueError("Prompt exceeds bridge limit")
        return prompt

    def prepare(self, action):
        # Serialize reservation; no second turn can be started over pending work.
        self.db.execute("BEGIN IMMEDIATE")
        try:
            pending = self.pending()
            if pending is not None:
                if action and action != pending["action"]:
                    raise ValueError("Previous scene is pending; resume it before a new action")
                self.db.commit()
                return pending
            if not isinstance(action,str) or not action.strip() or len(action)>12000:
                raise ValueError("Enter a nonempty action (up to 12000 characters)")
            prompt = self.build_prompt(action)
            request = "story-"+uuid.uuid4().hex
            self.db.execute("INSERT INTO turns(request,action,prompt) VALUES(?,?,?)",(request,action,prompt))
            row = self.pending()
            self.db.commit()
            return row
        except BaseException:
            self.db.rollback()
            raise

    def advance(self, client, action=None, timeout=200):
        row = self.prepare(action)
        ident = row["request"]
        # The same immutable ID is resumed after timeout or restart.
        client.submit(ident,row["prompt"],scope="story-visible")
        raw = client.result(ident,timeout=timeout)["text"]
        prior = self.db.execute("SELECT memory FROM turns WHERE number<? AND scene IS NOT NULL ORDER BY number DESC LIMIT 1",(row["number"],)).fetchone()
        scene,memory = split_answer(raw, prior[0] if prior else "")
        with self.db:
            self.db.execute("UPDATE turns SET scene=?,memory=? WHERE request=? AND scene IS NULL",(scene,memory,ident))
        return self.db.execute("SELECT number,action,scene FROM turns WHERE request=?",(ident,)).fetchone()["scene"]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path.home()/".edward-story"/"chronicle.sqlite3")
    parser.add_argument("--bridge",type=Path,required=True)
    parser.add_argument("--port",type=int,help="Open direct browser chat on 127.0.0.1 instead of the terminal")
    parser.add_argument("--seed",type=Path,help="UTF-8 player-visible canon and current checkpoint")
    parser.add_argument("--allow-shared-narrator",action="store_true",help="Explicitly allow the visible story context in the existing shared Astra chat")
    args = parser.parse_args()
    if args.port is not None and not 1024<=args.port<=65535:
        parser.error("Invalid port")
    if not args.allow_shared_narrator:
        parser.error("Shared Astra conversation: opt in explicitly; never include private NPC data or credentials")
    root=Path(__file__).resolve().parents[1]
    if args.data.resolve().is_relative_to(root):
        parser.error("Keep the story database outside the source checkout")
    seed = args.seed.read_text(encoding="utf-8-sig") if args.seed else None
    if not args.data.exists() and not (seed and seed.strip()):
        parser.error("A new chronicle requires a visible canon/checkpoint seed")
    client=AstraClient(args.bridge,allow_shared_narrator=True)
    chronicle=Chronicle(args.data,seed)
    if args.port is not None:
        chronicle.close()
        from local_web.storyteller_browser import serve
        serve(args.data,client,args.port)
        return
    try:
        for row in chronicle.history(limit=2):
            print("\nЭд: "+row["action"]+"\n\n"+row["scene"]+"\n")
        while True:
            pending=chronicle.pending()
            if pending:
                answer=input("Предыдущая сцена не завершена. Enter — получить её, /discard — отбросить, /exit — выйти: ")
                if answer=="/exit":break
                if answer=="/discard":
                    if input("Отбросить незавершённую сцену? Поздний ответ не будет сохранён. Напиши да: ").strip().lower()=="да":
                        chronicle.discard_pending()
                    continue
                if answer:continue
                action=None
            else:
                action=input("\nЭд > ").strip()
                if action=="/exit":break
                if not action:continue
            try:
                print("\n"+chronicle.advance(client,action)+"\n")
            except (ProviderError,ValueError,OSError) as exc:
                print("Сцена не завершена: "+str(exc))
                print("Запрос сохранён; нового запроса автоматически не будет.")
    except (EOFError,KeyboardInterrupt):
        pass
    finally:
        chronicle.close()

if __name__=="__main__":
    main()
