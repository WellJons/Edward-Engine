"""Read-only relation-first Notion canon reader tests."""
import copy
import unittest
from urllib.parse import parse_qs, urlsplit

from core.archive import ArchiveError
from integrations.notion_canon_reader import NotionCanonReader


POINT="00000000-0000-4000-8000-000000000001"
SCENE="00000000-0000-4000-8000-000000000002"
P1="00000000-0000-4000-8000-000000000011"
P2="00000000-0000-4000-8000-000000000012"
THREAD="00000000-0000-4000-8000-000000000021"
PREDS=[f"00000000-0000-4000-8000-{i:012d}" for i in range(31,35)]
S1="00000000-0000-4000-8000-000000000041"
S2="00000000-0000-4000-8000-000000000042"
WORLD="00000000-0000-4000-8000-000000000051"


def rich(value):
    return [{"type":"text","plain_text":value,"text":{"content":value}}]


def page(ident,title,properties=None,**extra):
    props={"Name":{"id":"title","type":"title","title":rich(title)}}
    props.update(properties or {})
    return {"object":"page","id":ident,"archived":False,"in_trash":False,
            "url":"https://www.notion.so/"+ident.replace("-",""),
            "created_time":"2026-12-01T00:00:00.000Z",
            "last_edited_time":"2026-12-12T00:00:00.000Z",
            "properties":props,**extra}


def relation(name,ident,ids,*,has_more=False):
    return {"id":ident,"type":"relation","relation":[{"id":x} for x in ids],
            "has_more":has_more}


def block(ident,kind,text,*,children=False):
    return {"id":ident,"type":kind,"has_children":children,
            kind:{"rich_text":rich(text)}}


def page_mention(ident,target,title="Current scene"):
    return {"id":ident,"type":"paragraph","has_children":False,
            "paragraph":{"rich_text":[{"type":"mention","plain_text":title,
                "mention":{"type":"page","page":{"id":target}}}]}}


class FakeNotion:
    def __init__(self):
        self.pages={}
        self.blocks={}
        self.property_pages={}
        self.calls=[]
    def call(self,method,path,body=None):
        if method!="GET" or body is not None:
            raise AssertionError("Canon reader must be GET-only")
        self.calls.append((method,path))
        parsed=urlsplit(path)
        parts=parsed.path.strip("/").split("/")
        query=parse_qs(parsed.query)
        if len(parts)==2 and parts[0]=="pages":
            return copy.deepcopy(self.pages[parts[1]])
        if len(parts)==4 and parts[0]=="pages" and parts[2]=="properties":
            cursor=query.get("start_cursor",[None])[0]
            return copy.deepcopy(self.property_pages[(parts[1],parts[3],cursor)])
        if len(parts)==3 and parts[0]=="blocks" and parts[2]=="children":
            cursor=query.get("start_cursor",[None])[0]
            return copy.deepcopy(self.blocks.get((parts[1],cursor),
                {"results":[],"has_more":False,"next_cursor":None}))
        raise AssertionError("Unexpected Notion endpoint: "+path)


def add_empty_blocks(fake,ident):
    fake.blocks[(ident,None)]={"results":[],"has_more":False,"next_cursor":None}


class NotionCanonReaderTests(unittest.TestCase):
    def setUp(self):
        self.http=FakeNotion()
        self.http.pages[POINT]=page(POINT,"Текущая точка истории")
        self.http.pages[SCENE]=page(SCENE,"Сцена 294",{
            "Статус":{"id":"status","type":"status","status":{"name":"Текущая"}},
            "Персонажи":relation("Персонажи","r1",[P1,P2]),
            "Нарративные нити":relation("Нарративные нити","r2",[THREAD]),
            "Причинные предшественники":relation("Причинные предшественники","r3",PREDS)})
        self.http.pages[P1]=page(P1,"Эдвард")
        self.http.pages[P2]=page(P2,"Тарек")
        self.http.pages[THREAD]=page(THREAD,"Долг перед Кхайр-Таан")
        for i,ident in enumerate(PREDS):
            self.http.pages[ident]=page(ident,f"Предшественник {i+1}")
        for ident in (POINT,SCENE,P1,P2,THREAD,*PREDS):
            add_empty_blocks(self.http,ident)
        self.http.blocks[(POINT,None)]={"results":[page_mention(
            "00000000-0000-4000-8000-000000000003",SCENE)],
            "has_more":False,"next_cursor":None}

    def reader(self,**limits):
        return NotionCanonReader(self.http,**limits)

    def test_versioned_source_cache_refreshes_metadata_and_changed_body(self):
        cached=self.reader().read_page(P1)
        self.http.calls.clear()
        r=self.reader()
        r.reuse_versioned_pages([cached])
        self.assertEqual(r.read_page(P1),cached)
        self.assertEqual(self.http.calls,[("GET",f"/pages/{P1}")])
        self.http.pages[P1]["last_edited_time"]="2026-12-12T10:00:00.000Z"
        self.http.blocks[(P1,None)]={"results":[block(S1,"paragraph","Changed source")],"has_more":False}
        r=self.reader();r.reuse_versioned_pages([cached])
        changed=r.read_page(P1)
        self.assertEqual(changed["blocks"][0]["text"],"Changed source")
        self.assertNotEqual(changed["source_hash"],cached["source_hash"])
        self.http.calls.clear()
        r=self.reader();r.reuse_versioned_pages([changed],always_fresh=(P1,))
        self.assertEqual(r.read_page(P1),changed)
        self.assertIn(("GET",f"/blocks/{P1}/children?page_size=100"),self.http.calls)

    def test_story_context_loads_scene_relations_in_canonical_order(self):
        result=self.reader().read_story_context(current_point_id=POINT,current_scene_id=SCENE)
        p=result["packet"]
        self.assertEqual(p["current_point"]["title"],"Текущая точка истории")
        self.assertEqual(p["current_scene"]["title"],"Сцена 294")
        self.assertEqual([x["id"] for x in p["participants"]],[P1,P2])
        self.assertEqual([x["id"] for x in p["threads"]],[THREAD])
        self.assertEqual([x["id"] for x in p["causal_predecessors"]],PREDS[:3])
        self.assertEqual(p["omitted_predecessor_ids"],PREDS[3:])
        self.assertTrue(p["canonical"])
        self.assertFalse(p["write_allowed"])
        from core.turns import digest
        self.assertEqual(result["hash"],digest(p))
        self.assertTrue(all(method=="GET" for method,_ in self.http.calls))

    def test_story_context_requires_exact_current_scene_pointer(self):
        self.http.blocks[(POINT,None)]={"results":[],"has_more":False,"next_cursor":None}
        with self.assertRaisesRegex(ArchiveError,"does not reference"):
            self.reader().read_story_context(current_point_id=POINT,current_scene_id=SCENE)

    def test_story_context_rejects_a_scene_not_marked_current(self):
        self.http.pages[SCENE]["properties"]["Статус"]["status"]["name"]="Отменена"
        with self.assertRaisesRegex(ArchiveError,"not marked as current"):
            self.reader().read_story_context(current_point_id=POINT,current_scene_id=SCENE)

    def test_public_summary_omits_raw_page_bodies(self):
        from integrations.notion_canon_reader import public_summary
        snapshot=self.reader().read_story_context(current_point_id=POINT,current_scene_id=SCENE)
        summary=public_summary(snapshot)
        self.assertFalse(summary["write_allowed"])
        self.assertEqual(summary["current_scene"]["title"],"Сцена 294")
        self.assertNotIn("blocks",summary["current_scene"])
        self.assertNotIn("properties",summary["current_scene"])
        self.assertEqual(summary["omitted_predecessor_count"],1)

    def test_entity_context_expands_scenes_world_threads_and_predecessors(self):
        entity="00000000-0000-4000-8000-000000000060"
        self.http.pages[entity]=page(entity,"Вельдора",{
            "Сцены":relation("Сцены","s1",[S1,S2]),
            "Мир":relation("Мир","w1",[WORLD]),
            "Нарративные нити":relation("Нарративные нити","t1",[THREAD]),
            "Причинные предшественники":relation("Причинные предшественники","p1",PREDS[:2])})
        for ident in (entity,S1,S2,WORLD):
            self.http.pages.setdefault(ident,page(ident,"Связанная страница"))
            add_empty_blocks(self.http,ident)
        result=self.reader().read_entity_context(entity)
        related=result["packet"]["related"]
        self.assertEqual([x["id"] for x in related["Сцены"]["pages"]],[S1,S2])
        self.assertEqual([x["id"] for x in related["Мир"]["pages"]],[WORLD])
        self.assertEqual([x["id"] for x in related["Нарративные нити"]["pages"]],[THREAD])
        self.assertEqual([x["id"] for x in related["Причинные предшественники"]["pages"]],PREDS[:2])

    def test_relation_property_pagination_is_fully_read(self):
        self.http.pages[SCENE]["properties"]["Персонажи"]["relation"]=[{"id":P1}]
        self.http.pages[SCENE]["properties"]["Персонажи"]["has_more"]=True
        self.http.pages[SCENE]["properties"]["Персонажи"]["id"]="people"
        self.http.property_pages[(SCENE,"people",None)]={
            "results":[{"type":"relation","relation":{"id":P1}},
                       {"type":"relation","relation":{"id":P2}}],
            "has_more":False,"next_cursor":None}
        page_result=self.reader().read_page(SCENE)
        self.assertEqual(page_result["relations"]["Персонажи"],[P1,P2])

    def test_block_pagination_and_nested_children_preserve_order(self):
        child="00000000-0000-4000-8000-000000000070"
        nested="00000000-0000-4000-8000-000000000071"
        nested_child="00000000-0000-4000-8000-000000000072"
        self.http.blocks[(SCENE,None)]={"results":[block(child,"toggle","Подробности",children=True)],
            "has_more":True,"next_cursor":"next"}
        self.http.blocks[(SCENE,"next")]={"results":[block(nested,"paragraph","Вторая часть")],
            "has_more":False,"next_cursor":None}
        self.http.blocks[(child,None)]={"results":[block(nested_child,"paragraph","Вложенная запись")],
            "has_more":False,"next_cursor":None}
        result=self.reader().read_page(SCENE)
        self.assertEqual([x["id"] for x in result["blocks"]],[child,nested])
        self.assertEqual(result["blocks"][0]["children"][0]["text"],"Вложенная запись")

    def test_archived_or_mismatched_page_is_rejected(self):
        self.http.pages[SCENE]["archived"]=True
        with self.assertRaises(ArchiveError):
            self.reader().read_page(SCENE)
        self.http.pages[SCENE]["archived"]=False
        self.http.pages[SCENE]["id"]=POINT
        with self.assertRaises(ArchiveError):
            self.reader().read_page(SCENE)

    def test_page_and_block_budgets_are_enforced(self):
        with self.assertRaises(ArchiveError):
            self.reader(max_pages=3).read_story_context(current_point_id=POINT,current_scene_id=SCENE)
        self.http.blocks[(SCENE,None)]={"results":[
            block("00000000-0000-4000-8000-000000000081","paragraph","First"),
            block("00000000-0000-4000-8000-000000000082","paragraph","Second")],
            "has_more":False,"next_cursor":None}
        with self.assertRaises(ArchiveError):
            self.reader(max_blocks=1).read_page(SCENE)

    def test_missing_relation_is_not_silently_guessed(self):
        self.http.pages[SCENE]["properties"].pop("Персонажи")
        with self.assertRaises(ArchiveError):
            self.reader().read_story_context(current_point_id=POINT,current_scene_id=SCENE)

    def test_reader_never_calls_a_write_method(self):
        self.reader().read_story_context(current_point_id=POINT,current_scene_id=SCENE)
        self.assertTrue(self.http.calls)
        self.assertEqual({method for method,_ in self.http.calls},{"GET"})


    def test_auto_resume_uses_active_pointer_not_historical_mention(self):
        from integrations.notion_canon_reader import ACTIVE_POINT_PREFIX
        historic=page_mention("00000000-0000-4000-8000-000000000080",PREDS[0])
        active=page_mention("00000000-0000-4000-8000-000000000081",SCENE)
        active["paragraph"]["rich_text"].insert(0,{"type":"text","plain_text":ACTIVE_POINT_PREFIX+" "})
        self.http.blocks[(POINT,None)]={"results":[historic,active],"has_more":False}
        snapshot=self.reader().read_story_context(current_point_id=POINT)
        self.assertEqual(snapshot["packet"]["current_scene"]["id"],SCENE)
        with self.assertRaisesRegex(ArchiveError,"does not reference"):
            self.reader().read_story_context(current_point_id=POINT,current_scene_id=PREDS[0])


    def test_history_index_reads_all_pages_without_mutating_sources(self):
        from unittest.mock import Mock
        source="00000000-0000-4000-8000-000000000090"
        parent={"data_source_id":source}
        def row(ident,order):
            return page(ident,"Старая сцена",{
                "Порядок":{"type":"number","number":order},
                "Статус":{"type":"select","select":{"name":"Канон"}}},parent=parent)
        http=Mock()
        http.call.side_effect=[page(SCENE,"Current",parent=parent),
            {"results":[row(PREDS[0],293)],"has_more":True,"next_cursor":"next"},
            {"results":[row(PREDS[1],17)],"has_more":False}]
        result=NotionCanonReader(http).history_index(SCENE,294)
        self.assertEqual([r["order"] for r in result["records"]],[293,17])
        self.assertEqual(result["source"],source)
        self.assertEqual(http.call.call_args_list[1].args[1],"/data_sources/"+source+"/query")
        self.assertEqual(http.call.call_args_list[2].args[2]["start_cursor"],"next")
        self.assertTrue(all(c.args[0]=="GET" or c.args[1].endswith("/query") for c in http.call.call_args_list))

if __name__=="__main__":
    unittest.main()
