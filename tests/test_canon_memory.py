import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from core.archive import ArchiveError
from integrations.notion_canon_reader import NotionCanonReader
from local_web import canon_memory
from test_notion_canon_reader import (FakeNotion,page,block,page_mention,relation,
    add_empty_blocks,POINT,SCENE,P1,P2,THREAD,PREDS,WORLD)

METHODS=[f"00000000-0000-4000-8000-{i:012d}" for i in range(101,105)]
ARC="00000000-0000-4000-8000-000000000105"
PARAMS=dict(zip(("runbook","protocol","v5","narrative_package"),METHODS),
    current_point=POINT,current_scene=SCENE)

class CanonMemoryTests(unittest.TestCase):
    def setUp(self):
        self.http=FakeNotion()
        for ident in [*METHODS,POINT,SCENE,P1,P2,THREAD,*PREDS,WORLD,ARC]:
            self.http.pages[ident]=page(ident,"Fixture")
            add_empty_blocks(self.http,ident)
        self.http.pages[SCENE]=page(SCENE,"Current",{
            "Статус":{"type":"status","status":{"name":"Текущая"}},
            "Персонажи":relation("","p",[P1,P2]),
            "Нарративные нити":relation("","t",[THREAD]),
            "Причинные предшественники":relation("","c",PREDS),
            "Объекты мира":relation("","w",[WORLD]),
            "Арка":relation("","a",[ARC])})
        self.http.blocks[(POINT,None)]={"results":[page_mention(
            "00000000-0000-4000-8000-000000000200",SCENE)],"has_more":False}
        self.http.blocks[(P1,None)]={"results":[block(
            "00000000-0000-4000-8000-000000000201","paragraph","Неповторимая тайная клятва")],"has_more":False}
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data=Path(self.temp.name)

    def test_refresh_reads_methodology_first_and_related_world(self):
        result=canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        fetched=[path.split("/")[-1] for method,path in self.http.calls if path.startswith("/pages/")]
        self.assertEqual(fetched[:6],[*METHODS,POINT,SCENE])
        self.assertIn(WORLD,fetched)
        self.assertIn(ARC,fetched)
        self.assertEqual(result["participant_count"],2)
        self.assertEqual(result["world_count"],1)
        self.assertFalse(result["canonical_activation_allowed"])
        self.assertNotIn("клятва",json.dumps(result,ensure_ascii=False))

    def test_cached_lookup_survives_restart_without_network(self):
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        before=list(self.http.calls)
        loaded=canon_memory.load(self.data)
        results=canon_memory.excerpts(loaded,"Неповторимая тайная клятва")
        self.assertTrue(any(x["id"]==P1 and "тайная клятва" in x["text"] for x in results["excerpts"]))
        self.assertEqual(before,self.http.calls)
        self.assertFalse(results["model_export_allowed"])
        self.assertFalse((self.data/"chat.sqlite3").exists())

    def test_failed_refresh_preserves_prior_snapshot(self):
        first=canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        self.http.pages[SCENE]["archived"]=True
        with self.assertRaises(ArchiveError):
            canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        self.assertEqual(first,canon_memory.summary(canon_memory.load(self.data)))

    def test_changed_cache_is_not_used(self):
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        path=self.data/"notion-director-memory.json"
        m=json.loads(path.read_text(encoding="utf-8"))
        m["packet"]["story"]["packet"]["participants"][0]["title"]="Changed"
        path.write_text(json.dumps(m),encoding="utf-8")
        with self.assertRaises(ArchiveError):canon_memory.load(self.data)

    def test_preview_cli_reads_token_from_environment(self):
        from local_web.director import main
        from contextlib import redirect_stdout
        import io
        with patch.dict("os.environ",{"EDWARD_NOTION_TOKEN":"test"}),patch(
            "integrations.notion_canon_reader.NotionCanonReader.from_token",
            return_value=NotionCanonReader(self.http)),patch("sys.argv",["director",
            "canon-preview","--current-point",POINT,"--current-scene",SCENE]),redirect_stdout(io.StringIO()) as out:
            main()
        self.assertEqual(json.loads(out.getvalue())["current_scene"]["id"],SCENE)


    def test_exact_resume_anchor_excludes_later_scene_text(self):
        ident="00000000-0000-4000-8000-000000000250"
        tail="00000000-0000-4000-8000-000000000251"
        self.http.blocks[(SCENE,None)]={"results":[
            block(ident,"paragraph","Начало. Последний миг. Позднее действие."),
            block(tail,"paragraph","Следующая сцена.")],"has_more":False}
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        loaded=canon_memory.load(self.data)
        r=canon_memory.resume_anchor(loaded,SCENE,"Последний миг.")
        self.assertEqual(r["block_id"],ident)
        self.assertEqual(r["following_block_count"],1)
        self.assertEqual(r["following_character_count_in_block"],len(" Позднее действие."))
        self.assertFalse(r["canonical_activation_allowed"])
        self.assertNotIn("Последний миг",json.dumps(r,ensure_ascii=False))
        with self.assertRaises(ArchiveError):
            canon_memory.resume_anchor(loaded,P1,"тайная клятва")
        with self.assertRaises(ArchiveError):
            canon_memory.resume_anchor(loaded,SCENE,"Нет такого текста")

    def test_resume_anchor_requires_unambiguous_quote(self):
        one="00000000-0000-4000-8000-000000000252"
        two="00000000-0000-4000-8000-000000000253"
        self.http.blocks[(SCENE,None)]={"results":[
            block(one,"paragraph","Стой."),block(two,"paragraph","Стой.")],"has_more":False}
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        loaded=canon_memory.load(self.data)
        with self.assertRaises(ArchiveError):
            canon_memory.resume_anchor(loaded,SCENE,"Стой.")
        self.assertEqual(canon_memory.resume_anchor(loaded,SCENE,"Стой.",block_id=two)["block_id"],two)
