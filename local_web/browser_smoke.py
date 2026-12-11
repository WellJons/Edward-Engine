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
                    page.locator("#world-open").click()
                    expect(page.locator("#world-source")).to_contain_text("Пока нет проверенных сведений")
                    page.locator("#world-close").click()
                    store.install_world_reference({"schema":1,"scope":"fixture","revision":1,"reviewer":"fixture",
                        "source":"Тестовый атлас","scene":{"title":"Старая башня","date":"День теста","place":"Башня",
                        "description":"Виден знакомый путник.","mood":"night","present":["traveler"]},
                        "hero":{"name":"Эдвард","condition":"Тестовое состояние","inventory":None,"abilities":["Тестовый свет"]},
                        "people":[{"id":"traveler","name":"Путник","description":"Известный собеседник","last_seen":"Башня"}],
                        "places":[{"id":"tower","name":"Башня","description":"Видимый ориентир","kind":"landmark"},
                            {"id":"village","name":"Деревня","description":"Знакомое место","kind":"other"}],
                        "routes":[{"from":"tower","to":"village","label":"Известный путь"}],
                        "chronology":[{"id":"first","title":"Встреча","date":"День теста","description":"Тестовая встреча"}]},expected=None)
                    page.locator("#world-open").click()
                    expect(page.locator("#world-source")).to_contain_text("Тестовый срез")
                    expect(page.locator(".map-node")).to_have_count(2)
                    page.locator(".map-node").filter(has_text="Башня").click()
                    expect(page.locator(".map-detail")).to_contain_text("Известный путь")
                    if preview: page.screenshot(path=str(Path(preview)/"atlas.png"),animations="disabled")
                    page.locator(".atlas-tabs [data-world-tab=people]").click()
                    expect(page.locator("#world-content")).to_contain_text("Путник")
                    page.locator("#world-query").fill("неизвестное имя")
                    expect(page.locator("#world-content")).not_to_contain_text("Путник")
                    page.locator(".atlas-tabs [data-world-tab=chronology]").click()
                    expect(page.locator("#world-content")).to_contain_text("Встреча")
                    page.locator(".atlas-tabs [data-world-tab=hero]").click()
                    expect(page.locator("#world-content")).to_contain_text("Не установлено")
                    expect(page.locator("#world-content")).to_contain_text("Тестовый свет")
                    page.locator("#world-close").click()
                    expect(page.locator("#world-scene-title")).to_have_text("Старая башня")
                    expect(page.locator("body")).to_have_attribute("data-mood","night")
                    page.locator("#settings-open").click()
                    page.locator("#reading-size").select_option("large")
                    page.locator("#scene-atmosphere").uncheck()
                    expect(page.locator("body")).to_have_attribute("data-reading","large")
                    expect(page.locator("body")).to_have_attribute("data-mood","neutral")
                    expect(page.locator("#ambient-toggle")).to_have_attribute("aria-pressed","false")
                    page.locator("#ambient-kind").select_option("rain")
                    page.locator("#ambient-toggle").click()
                    expect(page.locator("#ambient-status")).to_have_text("Фон включён")
                    page.locator("#ambient-volume").fill("7")
                    page.locator("#ambient-toggle").click()
                    expect(page.locator("#ambient-status")).to_have_text("Звук выключен")
                    page.locator("#settings-close").click()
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
                    page.locator("#world-open").click()
                    expect(page.locator("#world-dialog")).to_be_visible()
                    expect(page.locator(".map-node")).to_have_count(2)
                    page.locator("#world-close").click()
                    assert not errors,errors
                    browser.close()
        finally:
            app.stop.set();app.wake.set();worker.join(5)
            server.shutdown();server.server_close();thread.join()
    verify_native_progress(preview)
    print("Chromium: login, history, load earlier, send, response, reload, search, sandbox, mobile, native progress passed.")
def verify_native_progress(preview):
    from local_web.jobs import Jobs
    with tempfile.TemporaryDirectory() as folder:
        s=Store(Path(folder)/"chat.sqlite3");s.enable_native()
        app=App(s,"fixture-password-123")
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        server.app=app;server.lan=False
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True)
                page=browser.new_page(viewport={"width":1280,"height":800})
                page.goto("http://127.0.0.1:"+str(server.server_port))
                page.locator("#password").fill("fixture-password-123")
                page.get_by_role("button",name="Войти в мир").click()
                expect(page.locator("#app")).to_be_visible()
                expect(page.locator("#notice")).to_contain_text("Репетиция Concordia")
                page.locator("#text").fill("Тестовый ход")
                page.locator("#send").click()
                expect(page.locator("#director-progress")).to_be_visible()
                expect(page.locator("#director-stage")).to_contain_text("Обработчик вне сети")
                jobs=Jobs(s);req=jobs.current()["request_id"]
                jobs.begin(req,{"fixture":True});jobs.heartbeat("working")
                expect(page.locator("#director-stage")).to_have_text("Расчёт событий и действий NPC")
                jobs.move(req,"proposing","world_review",artifact={"private":"SECRET_UI_MARKER"})
                jobs.heartbeat("world_review")
                expect(page.locator("#director-stage")).to_have_text("Нужна проверка последствий")
                expect(page.locator("body")).not_to_contain_text("SECRET_UI_MARKER")
                if preview:page.screenshot(path=str(Path(preview)/"director.png"),animations="disabled")
                jobs.heartbeat("configuration_mismatch")
                expect(page.locator("#director-stage")).to_contain_text("Конфигурация обработчика отличается")
                page.get_by_role("button",name="Отменить",exact=True).click()
                expect(page.locator("#director-progress")).to_be_hidden()
                browser.close()
        finally:
            server.shutdown();server.server_close();thread.join()

if __name__=="__main__": main()
