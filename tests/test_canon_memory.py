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


    def test_selective_related_history_expansion_and_migration_document(self):
        older="00000000-0000-4000-8000-000000000260"
        later="00000000-0000-4000-8000-000000000261"
        text_id="00000000-0000-4000-8000-000000000262"
        self.http.pages[SCENE]["properties"]["Порядок"]={"type":"number","number":294}
        self.http.pages[P1]["properties"]["Сцены"]=relation("","scenes",[older,later])
        for sid,order in ((older,215.0),(later,295)):
            self.http.pages[sid]=page(sid,"Historical",{
                "Статус":{"type":"select","select":{"name":"Канон"}},
                "Порядок":{"type":"number","number":order}})
            self.http.blocks[(sid,None)]={"results":[block(text_id,"paragraph",
                "Древнее обещание. Поздняя запись.")],"has_more":False}
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        before=list(self.http.calls)
        ix=canon_memory.related_index(canon_memory.load(self.data),P1,"Сцены")
        self.assertEqual([older,later],[r["id"] for r in ix["sources"]])
        self.assertTrue(all(not r["cached"] for r in ix["sources"]))
        self.assertEqual(before,self.http.calls)
        result=canon_memory.expand(self.data,NotionCanonReader(self.http),
            entity_id=P1,relation="Сцены",page_ids=[older])
        self.assertEqual(result["added_count"],1)
        self.assertEqual([f"/pages/{older}",f"/blocks/{older}/children?page_size=100"],
            [path for _,path in self.http.calls[len(before):]])
        cached=canon_memory.load(self.data)
        self.assertTrue(any(x["id"]==older for x in canon_memory.excerpts(cached,"Древнее обещание")["excerpts"]))
        doc=canon_memory.history_document(cached,older,"Древнее обещание.")
        self.assertEqual(doc["source_id"],older)
        self.assertEqual(doc["scene_order"],215)
        self.assertEqual(doc["excerpt"],"Древнее обещание.")
        self.assertNotIn("Поздняя запись",json.dumps(doc,ensure_ascii=False))
        self.assertEqual(set(doc),{"source_id","page_url","source_version","scene_order","canon_status","excerpt","evidence"})
        self.assertFalse(canon_memory.resume_anchor(cached,older,"Древнее обещание.")["canonical_activation_allowed"])
        calls=list(self.http.calls)
        self.assertEqual(canon_memory.expand(self.data,NotionCanonReader(self.http),
            entity_id=P1,relation="Сцены",page_ids=[older])["added_count"],0)
        self.assertEqual(calls,self.http.calls)
        with self.assertRaises(ArchiveError):
            canon_memory.expand(self.data,NotionCanonReader(self.http),
                entity_id=P1,relation="Сцены",page_ids=[THREAD])
        self.assertEqual(cached,canon_memory.load(self.data))
        canon_memory.expand(self.data,NotionCanonReader(self.http),
            entity_id=P1,relation="Сцены",page_ids=[later])
        with self.assertRaises(ArchiveError):
            canon_memory.history_document(canon_memory.load(self.data),later,"Древнее обещание.")
        with self.assertRaises(ArchiveError):
            canon_memory.history_document(canon_memory.load(self.data),SCENE,"Древнее обещание.")
        self.assertFalse((self.data/"chat.sqlite3").exists())

    def test_failed_related_expansion_preserves_snapshot_and_refresh_resets_links(self):
        older="00000000-0000-4000-8000-000000000263"
        archived="00000000-0000-4000-8000-000000000264"
        self.http.pages[P1]["properties"]["Мир"]=relation("","world",[older,archived])
        self.http.pages[older]=page(older,"World")
        self.http.pages[archived]=page(archived,"Unavailable",archived=True)
        for sid in (older,archived):add_empty_blocks(self.http,sid)
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        before=canon_memory.load(self.data)
        with self.assertRaises(ArchiveError):
            canon_memory.expand(self.data,NotionCanonReader(self.http),
                entity_id=P1,relation="Мир",page_ids=[older,archived])
        self.assertEqual(before,canon_memory.load(self.data))
        canon_memory.expand(self.data,NotionCanonReader(self.http),
            entity_id=P1,relation="Мир",page_ids=[older])
        self.assertTrue(canon_memory.related_index(canon_memory.load(self.data),P1,"Мир")["sources"][0]["cached"])
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        self.assertFalse(canon_memory.related_index(canon_memory.load(self.data),P1,"Мир")["sources"][0]["cached"])


    def test_batch_migration_documents_bound_to_current_scene(self):
        older="00000000-0000-4000-8000-000000000265"
        second="00000000-0000-4000-8000-000000000266"
        self.http.pages[SCENE]["properties"]["Порядок"]={"type":"number","number":294}
        self.http.pages[P1]["properties"]["Сцены"]=relation("","scenes",[older,second])
        for sid,order,quote in ((older,215,"Старый меч."),(second,222,"Новая техника.")):
            self.http.pages[sid]=page(sid,"History",{
                "Статус":{"type":"select","select":{"name":"Канон"}},
                "Порядок":{"type":"number","number":order}})
            self.http.blocks[(sid,None)]={"results":[block(
                "00000000-0000-4000-8000-000000000267","paragraph",quote+" Не выбранный текст.")],
                "has_more":False}
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        canon_memory.expand(self.data,NotionCanonReader(self.http),
            entity_id=P1,relation="Сцены",page_ids=[older,second])
        cached=canon_memory.load(self.data)
        boundary={"source_id":SCENE,"source_scene":294}
        choices=[{"scene_id":older,"quote":"Старый меч."},
                 {"scene_id":second,"quote":"Новая техника."}]
        calls=list(self.http.calls)
        docs=canon_memory.migration_documents(cached,boundary,choices)
        self.assertEqual([215,222],[d["scene_order"] for d in docs])
        self.assertEqual([c["quote"] for c in choices],[d["excerpt"] for d in docs])
        self.assertNotIn("Не выбранный текст",json.dumps(docs,ensure_ascii=False))
        self.assertEqual(calls,self.http.calls)
        for wrong in (boundary|{"source_scene":293},boundary|{"source_id":P1}):
            with self.assertRaises(ArchiveError):
                canon_memory.migration_documents(cached,wrong,choices)
        with self.assertRaises(ValueError):
            canon_memory.migration_documents(cached,boundary,[choices[0],choices[0]])
        with self.assertRaises(ArchiveError):
            canon_memory.migration_documents(cached,boundary,[choices[0]|{"quote":"Выдуманный текст."}])


    def test_resume_boundary_checks_exact_endpoint_and_runtime(self):
        from copy import deepcopy
        endpoint="Последняя реплика. Ответ ещё не прозвучал."
        props=self.http.pages[SCENE]["properties"]
        props["Порядок"]={"type":"number","number":294}
        props["Конечная секунда"]={"type":"rich_text","rich_text":[{"type":"text","plain_text":endpoint,"text":{"content":endpoint}}]}
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        cached=canon_memory.load(self.data)
        status={"world":{"id":"fixture_world","revision":112,"minute":0,"mode":"sandbox"},
            "runtime":{"source_scene":294,"source_id":SCENE,"source_hash":"legacy-hash",
                "endpoint":endpoint,"status":"await_player","active_request":None}}
        self.assertEqual(canon_memory.reviewed_resume_boundary(cached,status),
            {"world":"fixture_world","revision":112,"minute":0,"source_scene":294,
             "source_id":SCENE,"source_hash":"legacy-hash","endpoint":endpoint})
        for key,value in (("source_id",P1),("source_scene",293),("endpoint","Старая версия."),
                          ("status","turn_open"),("active_request","another")):
            changed=deepcopy(status)
            changed["runtime"][key]=value
            with self.assertRaises((ArchiveError,ValueError)):
                canon_memory.reviewed_resume_boundary(cached,changed)


    def test_automatic_recall_uses_related_actor_without_manual_page_selection(self):
        older="00000000-0000-4000-8000-000000000290"
        future="00000000-0000-4000-8000-000000000291"
        unrelated="00000000-0000-4000-8000-000000000292"
        props=self.http.pages[SCENE]["properties"]
        props["Порядок"]={"type":"number","number":294}
        self.http.pages[P1]["properties"]["Name"]["title"]=[{"type":"text","plain_text":"Вельдора","text":{"content":"Вельдора"}}]
        self.http.pages[P1]["properties"]["Сцены"]=relation("","scenes",[older,future])
        for sid,order,title in ((older,100,"Вельдора"),(future,295,"Вельдора"),(unrelated,90,"Вельдора")):
            self.http.pages[sid]=page(sid,title,{"Порядок":{"type":"number","number":order},
                "Статус":{"type":"select","select":{"name":"Канон"}}})
            self.http.blocks[(sid,None)]={"results":[block(
                "00000000-0000-4000-8000-000000000299","paragraph","Вельдора вспомнил клятву.")],
                "has_more":False}
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        result=canon_memory.recall_related(self.data,NotionCanonReader(self.http),"Вельдора",max_new=2)
        self.assertEqual(result["added_count"],1)
        self.assertEqual(result["skipped_nonhistorical_count"],1)
        self.assertFalse(result["model_export_allowed"])
        cached=canon_memory.load(self.data)
        ids={p["id"] for p in canon_memory.validate(cached)}
        self.assertIn(older,ids)
        self.assertNotIn(future,ids)
        self.assertNotIn(unrelated,ids)
        self.assertTrue(any(x["id"]==older for x in result["excerpts"]))


    def test_prepare_projection_derives_old_card_values_and_predecessor(self):
        from integrations.notion_projection_plan import prepare_projection
        from core.archive import DELTA_FIELDS
        self.http.pages[SCENE]["properties"]["Порядок"]={"type":"number","number":294}
        self.http.pages[P1]["properties"]["Эмоциональная память"]={"type":"rich_text",
            "rich_text":[{"type":"text","plain_text":"Старая память.","text":{"content":"Старая память."}}]}
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        cached=canon_memory.load(self.data)
        committed={"world":"fixture","receipt":"r","previous_source":SCENE,"previous_scene":294,
            "scene_number":295,"prose":"Сцена.","endpoint":"Ожидание ответа.","event_ids":[1]}
        authored={"title":"Продолжение","world_date":"Утро","location":"Тыл",
            "relations":{"actors":[P1],"places":[WORLD],"threads":[THREAD],"arcs":[ARC],"predecessors":[]},
            "deltas":{k:[] for k in DELTA_FIELDS},
            "card_changes":[{"group":"actors","page":P1,"fields":{"Эмоциональная память":"Старая память. Новый разговор."}}]}
        before=list(self.http.calls)
        metadata,updates=prepare_projection(cached,committed,authored)
        self.assertEqual(metadata["relations"]["predecessors"],[SCENE])
        self.assertEqual(updates[0]["fields"]["Эмоциональная память"]["before"],"Старая память.")
        self.assertEqual(updates[0]["fields"]["Эмоциональная память"]["after"],"Старая память. Новый разговор.")
        self.assertEqual(before,self.http.calls)
        with self.assertRaises(ArchiveError):
            prepare_projection(cached,committed|{"previous_scene":293},authored)
        with self.assertRaises(ArchiveError):
            prepare_projection(cached,committed,authored|{"card_changes":[{"group":"actors","page":P2,"fields":{"Эмоциональная память":"Не относится к сцене."}}]})


    def test_archive_recall_reaches_unrelated_old_scene_and_reuses_body(self):
        older="00000000-0000-4000-8000-000000000290"
        src="00000000-0000-4000-8000-000000000293"
        self.http.pages[SCENE]["properties"]["Порядок"]={"type":"number","number":294}
        self.http.pages[older]=page(older,"Забытая клятва",{
            "Порядок":{"type":"number","number":17},
            "Статус":{"type":"select","select":{"name":"Канон"}}})
        self.http.blocks[(older,None)]={"results":[block(
            "00000000-0000-4000-8000-000000000299","paragraph","Забытая клятва прозвучала у ворот.")],
            "has_more":False}
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        idx={"source":src,"before":294,"records":[{"id":older,"order":17,
            "version":self.http.pages[older]["last_edited_time"],"fields":{"Сцена":"Забытая клятва"}}]}
        with patch.object(NotionCanonReader,"history_index",return_value=idx) as index:
            first=canon_memory.recall_archive(self.data,NotionCanonReader(self.http),"Забытая клятва")
            self.assertEqual(first["fetched_count"],1)
            self.assertEqual(first["indexed_scene_count"],1)
            self.assertTrue(any(x["id"]==older and "клятва" in x["text"] for x in first["excerpts"]))
            self.assertFalse(first["model_export_allowed"])
            calls=list(self.http.calls)
            second=canon_memory.recall_archive(self.data,NotionCanonReader(self.http),"Забытая клятва")
            self.assertEqual(second["fetched_count"],0)
            self.assertEqual(calls,self.http.calls)
            index.assert_called_once()
            # A refreshed index excluding a cancelled/deleted scene removes
            # even its previously cached body from recall.
            index.return_value={"source":src,"before":294,"records":[]}
            third=canon_memory.recall_archive(self.data,NotionCanonReader(self.http),
                "Забытая клятва",refresh_index=True)
            self.assertEqual(third["cached_body_count"],0)
            self.assertEqual(third["excerpts"],[])


    def test_prepared_scene_recall_uses_actual_input_and_cast_for_short_reply(self):
        self.http.pages[SCENE]["properties"]["Порядок"]={"type":"number","number":294}
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        cached=canon_memory.load(self.data)
        reader=NotionCanonReader(self.http)
        response={"indexed_scene_count":310,"cached_body_count":1,"fetched_count":0,"excerpts":[]}
        with patch.object(canon_memory,"recall_archive",return_value=response) as recall:
            result=canon_memory.recall_for_scene(self.data,reader,source_id=SCENE,source_scene=294,
                player_input="Да",events=[{"report":"Тарек ждёт ответа."}])
            self.assertIn("Да",recall.call_args.args[2])
            self.assertIn("Тарек ждёт ответа.",recall.call_args.args[2])
            self.assertIn(cached["packet"]["story"]["packet"]["participants"][0]["title"],recall.call_args.args[2])
            self.assertEqual(result["boundary"]["order"],294)
            self.assertEqual(result["status"],"ready")
            self.assertFalse(result["model_export_allowed"])
            with self.assertRaises(ArchiveError):
                canon_memory.recall_for_scene(self.data,reader,source_id=SCENE,source_scene=293,
                    player_input="Да",events=[])
            recall.assert_called_once()

    def test_scene_recall_uses_only_same_anchor_offline_cache(self):
        from core.archive import ArchivePending
        self.http.pages[SCENE]["properties"]["Порядок"]={"type":"number","number":294}
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        current=canon_memory.load(self.data)["packet"]["story"]["packet"]["current_scene"]
        reader=NotionCanonReader(self.http)
        result={"indexed_scene_count":310,"cached_body_count":1,"fetched_count":0,"excerpts":[]}
        with patch.object(canon_memory,"recall_archive",side_effect=[ArchivePending("offline"),result]) as recall, \
            patch.object(canon_memory,"_archive_read",return_value={"anchor":{"id":SCENE,"hash":current["source_hash"],"before":294}}):
            r=canon_memory.recall_for_scene(self.data,reader,source_id=SCENE,source_scene=294,player_input="Да",events=[])
            self.assertEqual(r["status"],"cached_offline")
            self.assertEqual(recall.call_args.kwargs["max_new"],0)
        with patch.object(canon_memory,"recall_archive",side_effect=ArchivePending("offline")) as recall, \
            patch.object(canon_memory,"_archive_read",return_value={"anchor":{"id":SCENE,"hash":"stale","before":294}}):
            r=canon_memory.recall_for_scene(self.data,reader,source_id=SCENE,source_scene=294,player_input="Да",events=[])
            self.assertEqual(r["status"],"temporarily_unavailable")
            self.assertEqual(r["excerpts"],[])
            recall.assert_called_once()


    def test_scene_transition_refreshes_once_using_existing_methodology(self):
        from copy import deepcopy
        new="00000000-0000-4000-8000-000000000295"
        self.http.pages[SCENE]["properties"]["Порядок"]={"type":"number","number":294}
        canon_memory.refresh(self.data,NotionCanonReader(self.http),**PARAMS)
        self.http.pages[new]=deepcopy(self.http.pages[SCENE])
        self.http.pages[new]["id"]=new
        self.http.pages[new]["properties"]["Порядок"]={"type":"number","number":295}
        add_empty_blocks(self.http,new)
        self.http.blocks[(POINT,None)]={"results":[page_mention(
            "00000000-0000-4000-8000-000000000200",new)],"has_more":False}
        response={"indexed_scene_count":311,"cached_body_count":1,"fetched_count":0,"excerpts":[]}
        with patch.object(canon_memory,"recall_archive",return_value=response):
            r=canon_memory.recall_for_scene(self.data,NotionCanonReader(self.http),source_id=new,source_scene=295,player_input="Да",events=[])
            self.assertEqual(r["boundary"]["id"],new)
            cached=canon_memory.load(self.data)
            self.assertEqual(cached["packet"]["story"]["packet"]["current_scene"]["id"],new)
            calls=list(self.http.calls)
            canon_memory.recall_for_scene(self.data,NotionCanonReader(self.http),source_id=new,source_scene=295,player_input="Да",events=[])
            self.assertEqual(calls,self.http.calls)
