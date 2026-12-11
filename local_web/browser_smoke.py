"""Real Chromium smoke for the local web UI; synthetic replies only."""
from pathlib import Path
import os
import tempfile
import threading
from unittest.mock import patch
import uuid
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
from local_web.store import Store
from local_web.server import App,Handler

def main():
    preview=os.environ.get("EDWARD_PREVIEW_DIR")
    if preview: Path(preview).mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        store=Store(Path(folder)/"chat.sqlite3")
        # A previous long-running conversation, not just the current page.
        for n in range(45):
            req=str(uuid.uuid4())
            store.send("chronicles",req,"Старинная запись "+str(n))
            store.director_reply(req,"Черновик "+str(n))
        app=App(store,"fixture-password-123","fixture-model")
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        server.app=app;server.lan=False
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        worker=threading.Thread(target=app.work,daemon=True)
        try:
            with patch("local_web.server.generate",return_value="Ответ песочницы") as gen:
                worker.start()
                with sync_playwright() as p:
                    browser=p.chromium.launch(headless=True)
                    page=browser.new_page(viewport={"width":1280,"height":800})
                    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                    page.goto("http://127.0.0.1:"+str(server.server_port))
                    expect(page.locator("#login")).to_be_visible()
                    page.locator("#password").fill("fixture-password-123")
                    page.get_by_role("button",name="Войти в мир").click()
                    expect(page.locator("#app")).to_be_visible()
                    expect(page.locator("#messages").get_by_text("Старинная запись 44",exact=True)).to_be_visible()
                    expect(page.locator("#messages").get_by_text("Старинная запись 0",exact=True)).to_have_count(0)
                    page.locator("#older").click()
                    expect(page.locator("#messages").get_by_text("Старинная запись 0",exact=True)).to_be_visible()
                    page.locator("#focus").click()
                    expect(page.locator(".sidebar")).to_be_hidden()
                    page.locator("#focus").click()
                    expect(page.locator(".sidebar")).to_be_visible()
                    page.get_by_role("button",name="◇ Действие",exact=True).click()
                    expect(page.locator("#text")).to_have_value("Эд ")
                    page.locator("#text").fill("Эд ждёт. <img src=x onerror=alert(1)>")
                    page.locator("#send").click()
                    expect(page.locator("#messages").get_by_text("Эд ждёт. <img src=x onerror=alert(1)>",exact=True)).to_be_visible()
                    expect(page.locator("#messages img")).to_have_count(0)
                    active=store.page("chronicles")["active"]
                    store.director_reply(active["request_id"],"Проверенный тестовый черновик")
                    expect(page.locator("#messages").get_by_text("Проверенный тестовый черновик",exact=True)).to_be_visible(timeout=7000)
                    turn=page.locator(".turn").filter(has_text="Проверенный тестовый черновик")
                    turn.get_by_role("button",name="☆ Запомнить").click()
                    expect(turn.get_by_role("button",name="★ Избранное")).to_be_visible()
                    page.locator("#bookmarks-open").click()
                    expect(page.locator("#bookmarks-results").get_by_text("Эд ждёт. <img src=x onerror=alert(1)>",exact=True)).to_be_visible()
                    page.locator("#bookmarks-close").click()
                    page.locator("#note-text").fill("Моя заметка — не канон")
                    page.locator("#note-save").click()
                    expect(page.locator("#note-state")).to_have_text("Сохранено")
                    page.reload()
                    expect(page.locator("#messages").get_by_text("Проверенный тестовый черновик",exact=True)).to_be_visible()
                    expect(page.locator("#note-text")).to_have_value("Моя заметка — не канон")
                    expect(page.locator("#stat-turns")).to_have_text("46")
                    expect(page.locator("#stat-bookmarks")).to_have_text("1")
                    if preview: page.screenshot(path=str(Path(preview)/"desktop.png"),animations="disabled")
                    page.locator("#search-open").click()
                    page.locator("#query").fill("СТАРИННАЯ ЗАПИСЬ 0")
                    page.get_by_role("button",name="Найти",exact=True).click()
                    expect(page.locator("#search-results").get_by_text("Ты: Старинная запись 0",exact=True)).to_be_visible()
                    page.locator("#search-close").click()
                    page.locator("#sandbox").click()
                    expect(page.locator("#heading")).to_have_text("Песочница")
                    page.locator("#text").fill("Тест песочницы")
                    page.locator("#send").click()
                    expect(page.locator("#messages").get_by_text("Ответ песочницы",exact=True)).to_be_visible(timeout=7000)
                    gen.assert_called_once_with("fixture-model",[{"role":"user","content":"Тест песочницы"}])
                    expect(page.locator("#messages").get_by_text("Проверенный тестовый черновик",exact=True)).to_have_count(0)
                    page.set_viewport_size({"width":390,"height":844})
                    page.locator("#chronicles").click()
                    expect(page.locator("#messages").get_by_text("Проверенный тестовый черновик",exact=True)).to_be_visible()
                    page.locator("#inspector-toggle").click()
                    # viewport changed after desktop start; first click can close it
                    if not page.locator("#inspector").is_visible(): page.locator("#inspector-toggle").click()
                    expect(page.locator("#inspector")).to_be_visible()
                    page.locator("#inspector-close").click()
                    expect(page.locator("#inspector")).to_be_hidden()
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                    if preview: page.screenshot(path=str(Path(preview)/"mobile.png"),animations="disabled")
                    assert not errors,errors
                    browser.close()
        finally:
            app.stop.set();app.wake.set();worker.join(5)
            server.shutdown();server.server_close();thread.join()
    print("Chromium: login, history, load earlier, send, response, reload, search, sandbox, mobile passed.")
if __name__=="__main__": main()
