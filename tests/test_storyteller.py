import tempfile
import unittest
from pathlib import Path

from local_web.storyteller import Chronicle, MARKER
from providers.astra.client import AstraClient, ProviderError, ProviderPending


class FakeNarrator:
    def __init__(self):
        self.ids = []
        self.pending = False

    def submit(self, ident, prompt, *, scope):
        self.ids.append((ident, prompt, scope))

    def result(self, ident, timeout=200):
        if self.pending:
            raise ProviderPending("pending")
        return {"text": "Капитан опустил меч."+MARKER+"Капитан жив."}


class StorytellerTests(unittest.TestCase):
    def test_single_request_and_archive_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"story.sqlite"
            c=Chronicle(path,"Крах Тайн. Эд вернулся.")
            model=FakeNarrator()
            self.assertEqual(c.advance(model,"Продолжай"),"Капитан опустил меч.")
            self.assertEqual(len(model.ids),1)
            self.assertEqual(model.ids[0][2],"story-visible")
            c.close()
            c=Chronicle(path)
            self.assertEqual(c.history()[0]["action"],"Продолжай")
            c.advance(model,"Я смотрю на капитана")
            self.assertIn("Капитан жив.",model.ids[-1][1])
            self.assertIn("Крах Тайн",model.ids[-1][1])
            c.close()

    def test_timeout_keeps_exact_request_and_blocks_next_action(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"story.sqlite"
            c=Chronicle(path,"Начало")
            model=FakeNarrator()
            model.pending=True
            with self.assertRaises(ProviderPending):
                c.advance(model,"Иду")
            c.close()
            c=Chronicle(path)
            with self.assertRaises(ValueError):
                c.advance(model,"Ухожу")
            model.pending=False
            c.advance(model)
            self.assertEqual(model.ids[0],model.ids[1])
            self.assertEqual(len(c.history()),1)
            c.close()

    def test_older_relevant_scene_and_missing_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=Chronicle(Path(tmp)/"story.sqlite","Начало")
            model=FakeNarrator()
            model.result=lambda *a,**kw:{"text":"Упоминание Вельдоры."+MARKER+"Вельдора знает тайну."}
            c.advance(model,"Вельдора")
            model.result=lambda *a,**kw:{"text":"Пустой коридор."}
            for i in range(7):
                c.advance(model,"Иду")
            prompt=c.build_prompt("Вельдора")
            self.assertIn("Упоминание Вельдоры.",prompt)
            self.assertIn("Вельдора знает тайну.",prompt)
            c.close()

    def test_shared_scope_is_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ProviderError):
                AstraClient(tmp).submit("r1","text",scope="story-visible")
            client=AstraClient(tmp,allow_shared_narrator=True)
            self.assertEqual(client.submit("r1","text",scope="story-visible"),"queued")
            with self.assertRaises(ProviderError):
                client.submit("r2","text",scope="canonical")


if __name__=="__main__":
    unittest.main()
