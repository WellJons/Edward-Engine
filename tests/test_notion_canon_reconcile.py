import copy
import unittest
from core.archive import ArchiveError
from integrations.notion_canon_publish import CanonSceneTransport
from integrations.notion_canon_reconcile import finish_projection
from integrations.notion_canon_reader import ACTIVE_POINT_PREFIX
from test_notion_canon_publish import FakeHTTP, envelope, SOURCE, ACTORS, PREV, NPC, NEW, OLD

POINT="00000000-0000-4000-8000-000000000311"
POINTER="00000000-0000-4000-8000-000000000312"
NOTE="00000000-0000-4000-8000-000000000313"

def rtext(s):
    return [{"type":"text","text":{"content":s},"plain_text":s}]

def mention(id):
    return {"type":"mention","mention":{"type":"page","page":{"id":id}},"plain_text":"Scene"}

def block(id,items):
    return {"id":id,"type":"paragraph","has_children":False,"paragraph":{"rich_text":items}}

class ReconcileHTTP(FakeHTTP):
    def __init__(self):
        super().__init__()
        self.prev_status="Текущая"
        self.card="Старое знание."
        self.notes=[]
        self.point=block(POINTER,rtext("Единственная действующая сцена: ")+[mention(PREV)])
        self.note_writes=0
        self.card_writes=0
        self.pointer_writes=0
    def decorate(self,row,ident):
        return {"object":"page","id":ident,"created_time":"2026-01-01","last_edited_time":"2026-01-02","url":"https://www.notion.so/"+ident,"archived":False,"in_trash":False,**row}
    def call(self,method,path,body=None):
        if path=="/pages/"+POINT:
            return self.decorate({"properties":{"title":{"type":"title","title":rtext("Текущая точка истории")}}},POINT)
        if path.startswith("/blocks/"+POINT+"/children"):
            return {"results":[self.point],"has_more":False}
        if method=="PATCH" and path=="/blocks/"+POINTER:
            self.point=block(POINTER,copy.deepcopy(body["paragraph"]["rich_text"]))
            for item in self.point["paragraph"]["rich_text"]:
                if item["type"]=="mention":item["plain_text"]="Scene"
            self.pointer_writes+=1
            return {}
        if method=="PATCH" and path=="/pages/"+PREV:
            self.prev_status=body["properties"]["Статус"]["select"]["name"]
            return {}
        if method=="PATCH" and path=="/pages/"+NEW:
            self.body["properties"]["Статус"]=copy.deepcopy(body["properties"]["Статус"])
            return {}
        if method=="PATCH" and path=="/blocks/"+NPC+"/children":
            self.note_writes+=1
            items=copy.deepcopy(body["children"][0]["paragraph"]["rich_text"])
            for item in items:
                if item["type"]=="mention":item["plain_text"]="Scene"
            self.notes.append(block(NOTE,items))
            return {}
        if path.startswith("/blocks/"+NPC+"/children"):
            return {"results":self.notes,"has_more":False}
        if method=="PATCH" and path=="/pages/"+NPC and "Знания / границы" in body["properties"]:
            self.card="".join(i["text"]["content"] for i in body["properties"]["Знания / границы"]["rich_text"])
            self.card_writes+=1
            return {}
        result=super().call(method,path,body)
        if method=="GET" and path=="/pages/"+NPC:
            result["properties"]["Знания / границы"]={"type":"rich_text","rich_text":rtext(self.card)}
            result["properties"]["Name"]={"type":"title","title":rtext("NPC")}
            result=self.decorate(result,NPC)
        if method=="GET" and path=="/pages/"+PREV:
            result["properties"]["Статус"]["select"]["name"]=self.prev_status
        return result

def changes():
    return [{"group":"actors","page":NPC,"fields":{"Знания / границы":{"before":"Старое знание.","after":"Старое знание. Новое свидетельство."}}}]

class ReconcileTests(unittest.TestCase):
    def test_promote_and_replay_without_duplicates(self):
        h=ReconcileHTTP()
        t=CanonSceneTransport(h,SOURCE)
        e=envelope()
        t.create(e)
        result=finish_projection(t,NEW,e,point=POINT,updates=changes())
        self.assertEqual(result["status"],"notion_projection_complete")
        self.assertFalse(result["canonical_ack_allowed"])
        self.assertEqual(h.prev_status,"Канон")
        self.assertEqual(h.body["properties"]["Статус"]["select"]["name"],"Текущая")
        self.assertEqual(h.old,[OLD,NEW])
        self.assertIn("Новое свидетельство.",h.card)
        self.assertIn("Старое знание.",str(h.notes))
        self.assertTrue(h.point["paragraph"]["rich_text"][0]["text"]["content"].startswith(ACTIVE_POINT_PREFIX))
        self.assertEqual(t.read(NEW),e)
        finish_projection(t,NEW,e,point=POINT,updates=changes())
        self.assertEqual((h.note_writes,h.card_writes,h.pointer_writes),(1,1,1))
    def test_changed_card_is_not_overwritten(self):
        h=ReconcileHTTP()
        t=CanonSceneTransport(h,SOURCE)
        e=envelope()
        t.create(e)
        h.card="Независимое исправление пользователя."
        with self.assertRaises(ArchiveError):
            finish_projection(t,NEW,e,point=POINT,updates=changes())
        self.assertEqual(h.card_writes,0)
        self.assertEqual(h.pointer_writes,0)
    def test_blocked_backlink_does_not_move_current_point(self):
        h=ReconcileHTTP()
        h.old=[f"00000000-0000-4000-8000-{i:012d}" for i in range(1000,1100)]
        t=CanonSceneTransport(h,SOURCE)
        e=envelope()
        t.create(e)
        r=finish_projection(t,NEW,e,point=POINT,updates=changes())
        self.assertEqual(r["status"],"pending_backlinks")
        self.assertEqual(h.pointer_writes,0)
        self.assertEqual(h.prev_status,"Текущая")


class CommittedPlanTests(unittest.TestCase):
    def setUp(self):
        self.payload=envelope()["payload"]
        self.metadata={k:self.payload[k] for k in ("title","world_date","location","relations","deltas")}
        self.committed={k:v for k,v in self.payload.items() if k not in self.metadata}

    def connection(self,review,*,prose=None):
        from unittest.mock import Mock
        p=self.committed
        conn=Mock()
        conn.execute.return_value.fetchall.return_value=[(p["previous_source"],p["previous_scene"],
            p["receipt"],p["endpoint"],p["prose"] if prose is None else prose,p["endpoint"],
            p["event_ids"],"request-1",review)]
        return conn

    def test_saved_plan_roundtrip(self):
        from integrations.notion_canon_reconcile import attach_publication_plan,committed_publication_plan
        original={"canon":True}
        review=attach_publication_plan(original,self.committed,self.metadata,changes())
        self.assertNotIn("notion_projection",original)
        conn=self.connection(review)
        e,u=committed_publication_plan(conn,self.committed["world"])
        self.assertEqual(e,envelope())
        self.assertEqual(u,changes())
        self.assertIn("a.review",conn.execute.call_args.args[0])

    def test_missing_or_changed_committed_scene_is_not_published(self):
        from integrations.notion_canon_reconcile import attach_publication_plan,committed_publication_plan
        with self.assertRaises(ArchiveError):
            committed_publication_plan(self.connection({}),self.committed["world"])
        review=attach_publication_plan({"canon":True},self.committed,self.metadata,changes())
        with self.assertRaises(ArchiveError):
            committed_publication_plan(self.connection(review,prose="Different scene"),self.committed["world"])
