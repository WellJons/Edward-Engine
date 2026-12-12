import copy
import unittest
from core.archive import make_envelope, ArchiveError, DELTA_FIELDS, RELATION_FIELDS
from integrations.notion_canon_publish import CanonSceneTransport, scene_payload, RELATIONS, TEXT, DELTA

SOURCE="00000000-0000-4000-8000-000000000301"
ACTORS="00000000-0000-4000-8000-000000000302"
PREV="00000000-0000-4000-8000-000000000303"
NPC="00000000-0000-4000-8000-000000000304"
NEW="00000000-0000-4000-8000-000000000305"
OLD="00000000-0000-4000-8000-000000000306"

def envelope():
    return make_envelope({"world":"fixture","receipt":"r1","previous_source":PREV,
        "previous_scene":294,"scene_number":295,"title":"Следующий разговор",
        "world_date":"Утро","location":"Тыл","prose":"— Я помню.\n\nОн замолчал.",
        "endpoint":"Ответ ещё не прозвучал.","event_ids":[1],
        "relations":{k:[PREV] if k=="predecessors" else [NPC] if k=="actors" else [] for k in RELATION_FIELDS},
        "deltas":{k:["Сохранил обещание"] if k=="promises" else ["Узнал правду"] if k=="knowledge" else [] for k in DELTA_FIELDS}})

def property_(key,value):
    return {"type":key,key:value}

class FakeHTTP:
    def __init__(self):
        self.body=None
        self.schema={k:{"type":v} for k,v in {"Сцена":"title","Порядок":"number","Статус":"select","Якорное имя":"rich_text"}.items()}
        self.schema.update({v:{"type":"rich_text"} for k,v in TEXT.items() if k!="title"})
        self.schema.update({v:{"type":"rich_text"} for v in DELTA.values()})
        self.schema.update({v:{"type":"relation","relation":{"data_source_id":ACTORS if k=="actors" else SOURCE}} for k,v in RELATIONS.items()})
        self.old=[OLD]
        self.patches=0
    def call(self,method,path,body=None):
        if path=="/data_sources/"+SOURCE:
            return {"properties":self.schema}
        if path.endswith("/query"):
            return {"results":[{"id":NEW}] if self.body else [],"has_more":False}
        if method=="POST" and path=="/pages":
            self.body=copy.deepcopy(body)
            return {"id":NEW}
        if method=="PATCH" and path=="/pages/"+NPC:
            self.old=[x["id"] for x in body["properties"]["Сцены"]["relation"]]
            self.patches+=1
            return {}
        if path=="/pages/"+NPC:
            return {"parent":{"data_source_id":ACTORS},"properties":{"Сцены":property_("relation",[{"id":x} for x in self.old])}}
        if path=="/pages/"+PREV:
            return {"parent":{"data_source_id":SOURCE},"properties":{"Статус":{"select":{"name":"Текущая"}},"Порядок":{"number":294}}}
        if path=="/pages/"+NEW:
            return {"parent":self.body["parent"],"properties":{k:{"type":next(iter(v)),**v} for k,v in self.body["properties"].items()}}
        if path.startswith("/blocks/"+NEW+"/children"):
            return {"results":self.body["content"],"has_more":False}
        raise AssertionError(path)

class CanonPublicationTests(unittest.TestCase):
    def test_roundtrip_scene_and_additive_backlinks(self):
        http=FakeHTTP()
        e=envelope()
        t=CanonSceneTransport(http,SOURCE)
        self.assertEqual(t.create(e),NEW)
        self.assertEqual(t.read(NEW),e)
        self.assertEqual(http.body["properties"]["Персонажи"]["relation"],[{"id":NPC}])
        self.assertEqual(t.sync_backlinks(NEW,e)["verified_backlinks"],1)
        self.assertEqual(http.old,[OLD,NEW])
        t.sync_backlinks(NEW,e)
        self.assertEqual(http.patches,1)
    def test_does_not_replace_large_reverse_relation(self):
        http=FakeHTTP()
        http.old=[f"00000000-0000-4000-8000-{i:012d}" for i in range(1000,1100)]
        e=envelope()
        t=CanonSceneTransport(http,SOURCE)
        t.create(e)
        result=t.sync_backlinks(NEW,e)
        self.assertEqual(len(result["pending_backlinks"]),1)
        self.assertEqual(http.patches,0)
        self.assertEqual(len(http.old),100)
    def test_detects_missing_forward_relation(self):
        http=FakeHTTP()
        t=CanonSceneTransport(http,SOURCE)
        t.create(envelope())
        http.body["properties"]["Персонажи"]["relation"]=[]
        with self.assertRaises(ArchiveError):
            t.read(NEW)
    def test_preserves_prose_and_all_deltas(self):
        e=envelope()
        p=scene_payload(e,SOURCE)
        text=str(p["content"])
        self.assertIn("Сохранил обещание",text)
        self.assertIn("Он замолчал.",text)
