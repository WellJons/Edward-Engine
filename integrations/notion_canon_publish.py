"""Publish a committed scene to the existing Notion scene schema.

Uses the same immutable archive receipt/outbox, not a new story engine.
No current-pointer change, card rewriting or SQL acknowledgement here.
"""
import json
from pathlib import Path
from core.archive import ArchiveError, ArchiveOutbox, verify_envelope
from core.turns import canonical_json
from integrations.notion_stage import uuid_id, rich, plain
from integrations.notion_canon_reader import NotionCanonReader
from integrations.postgres_archive import stage_envelope

RELATIONS={"actors":"Персонажи","places":"Объекты мира","threads":"Нарративные нити",
           "predecessors":"Причинные предшественники","arcs":"Арка"}
TEXT={"title":"Сцена","world_date":"Дата мира","location":"Место","endpoint":"Конечная секунда"}
DELTA={"knowledge":"Изменение знаний","injuries":"Ранения / потери",
       "world":"Цена / последствия","threads":"Открытые нити"}
ALL_DELTA={"knowledge":"Изменение знаний","relationships":"Изменения отношений",
    "emotional_memory":"Эмоциональная память","injuries":"Ранения / потери",
    "world":"Последствия для мира","threads":"Сюжетные нити","promises":"Обещания"}


def scene_payload(envelope,source):
    verify_envelope(envelope)
    p=envelope["payload"]
    source=uuid_id(source)
    props={"Сцена":{"title":rich(p["title"])},
           "Порядок":{"number":p["scene_number"]},
           # The scene is already committed in SQL, but does not become the
           # current Notion scene until the separate pointer reconciliation.
           "Статус":{"select":{"name":"Канон"}},
           "Якорное имя":{"rich_text":rich("№"+str(p["scene_number"])+" — "+p["title"]+" ["+envelope["key"]+"]")}}
    for field,name in TEXT.items():
        if field!="title":props[name]={"rich_text":rich(p[field])}
    for field,name in DELTA.items():
        props[name]={"rich_text":rich("\n".join(p["deltas"][field]))}
    for field,name in RELATIONS.items():
        ids=[uuid_id(i) for i in p["relations"][field]]
        if len(set(ids))!=len(ids) or len(ids)>100:
            raise ArchiveError("Invalid scene relation "+name)
        props[name]={"relation":[{"id":i} for i in ids]}
    def para(text):
        return {"object":"block","type":"paragraph","paragraph":{"rich_text":rich(text)}}
    body=[para(p["prose"])]
    for field,name in ALL_DELTA.items():
        if p["deltas"][field]:body.append(para(name+"\n"+"\n".join(p["deltas"][field])))
    body.append(para("Конечная секунда\n"+p["endpoint"]))
    body.append({"object":"block","type":"code","code":{"language":"json","rich_text":rich(canonical_json(envelope))}})
    if any(len(x)>100 for v in props.values() for x in v.values() if isinstance(x,list)) or any(
        len(b[b["type"]]["rich_text"])>100 for b in body):
        raise ArchiveError("Scene exceeds Notion property/block budget")
    return {"parent":{"type":"data_source_id","data_source_id":source},
            "properties":props,"content":body}


class CanonSceneTransport:
    def __init__(self,http,source):
        self.http=http
        self.source=uuid_id(source)
        schema=http.call("GET","/data_sources/"+self.source)["properties"]
        types={"Сцена":"title","Порядок":"number","Статус":"select","Якорное имя":"rich_text"}
        types.update({name:"rich_text" for field,name in TEXT.items() if field!="title"})
        types.update({name:"rich_text" for name in DELTA.values()})
        types.update({name:"relation" for name in RELATIONS.values()})
        if any(schema.get(name,{}).get("type")!=kind for name,kind in types.items()):
            raise ArchiveError("Notion scene schema differs")
        self.schema=schema

    def find(self,key):
        page=self.http.call("POST","/data_sources/"+self.source+"/query",
            {"filter":{"property":"Якорное имя","rich_text":{"contains":"["+key+"]"}},"page_size":2})
        if page.get("has_more") or not isinstance(page.get("results"),list):
            raise ArchiveError("Ambiguous canonical scene receipt")
        return [uuid_id(p["id"]) for p in page["results"]]

    def _raw(self,ident):
        page=self.http.call("GET","/pages/"+uuid_id(ident))
        if page.get("archived") or page.get("is_archived") or page.get("in_trash"):
            raise ArchiveError("Archived relation target")
        return page

    def create(self,envelope):
        body=scene_payload(envelope,self.source)
        prev=self._raw(envelope["payload"]["previous_source"])
        if (prev.get("parent",{}).get("data_source_id")!=self.source
            or prev["properties"]["Статус"]["select"]["name"]!="Текущая"
            or prev["properties"]["Порядок"]["number"]!=envelope["payload"]["previous_scene"]):
            raise ArchiveError("Previous scene is not the expected current source")
        return uuid_id(self.http.call("POST","/pages",body)["id"])

    def read(self,ident):
        ident=uuid_id(ident)
        page=self._raw(ident)
        if page.get("parent",{}).get("data_source_id")!=self.source:
            raise ArchiveError("Wrong scene data source")
        response=self.http.call("GET","/blocks/"+ident+"/children?page_size=100")
        blocks=response.get("results")
        if response.get("has_more") or not isinstance(blocks,list) or not blocks or blocks[-1].get("type")!="code" or any(b.get("has_children") for b in blocks):
            raise ArchiveError("Missing complete scene body")
        envelope=json.loads(plain(blocks[-1]["code"]["rich_text"]))
        expected=scene_payload(envelope,self.source)
        actual=page["properties"]
        reader=NotionCanonReader(self.http,max_relation_pages=32)
        for name,value in expected["properties"].items():
            k,v=next(iter(value.items()))
            prop=actual[name]
            if k=="relation":
                if set(reader._relation_ids(ident,prop))!={x["id"] for x in v}:
                    raise ArchiveError("Scene relation readback mismatch: "+name)
            elif k in ("title","rich_text"):
                if plain(prop[k])!=plain(v):raise ArchiveError("Scene text mismatch: "+name)
            elif k=="select":
                if prop[k]["name"] not in (v["name"],"Текущая"):raise ArchiveError("Scene status mismatch")
            elif prop[k]!=v:raise ArchiveError("Scene property mismatch: "+name)
        if len(blocks)!=len(expected["content"]):
            raise ArchiveError("Scene body count mismatch")
        for actual_block,wanted in zip(blocks,expected["content"]):
            k=wanted["type"]
            if actual_block["type"]!=k or plain(actual_block[k]["rich_text"])!=plain(wanted[k]["rich_text"]):
                raise ArchiveError("Scene body readback mismatch")
        return envelope

    def sync_backlinks(self,ident,envelope):
        """Preserve existing links; never replace a truncated relation list.

        Dual relations normally already contain the new page. For independent
        reciprocal properties, add only the exact committed scene. Large
        one-way relations cannot safely be replaced via the 100-item API.
        """
        ident=uuid_id(ident)
        if self.read(ident)!=envelope:
            raise ArchiveError("Backlinks belong to a different committed scene")
        reader=NotionCanonReader(self.http,max_relation_pages=32)
        pending=[]
        count=0
        for field in ("actors","places","threads","arcs"):
            target_source=self.schema[RELATIONS[field]]["relation"].get("data_source_id")
            for target in envelope["payload"]["relations"][field]:
                target=uuid_id(target)
                page=self._raw(target)
                if page.get("parent",{}).get("data_source_id")!=target_source:
                    raise ArchiveError("Wrong relation target source")
                prop=page["properties"].get("Сцены")
                if not prop or prop.get("type")!="relation":
                    pending.append({"page":target,"reason":"missing_reverse_relation"});continue
                old=reader._relation_ids(target,prop)
                if ident not in old:
                    if len(old)>=100:
                        pending.append({"page":target,"reason":"reverse_relation_exceeds_api_limit"});continue
                    self.http.call("PATCH","/pages/"+target,{"properties":{"Сцены":{"relation":[{"id":i} for i in [*old,ident]]}}})
                    fresh=self._raw(target)["properties"]["Сцены"]
                    if not set([*old,ident])<=set(reader._relation_ids(target,fresh)):
                        raise ArchiveError("Backlink readback mismatch")
                count+=1
        return {"verified_backlinks":count,"pending_backlinks":pending}


def publish_pending_scene(conn,world,metadata,*,http,source,outbox_dir):
    """Call only for the existing committed SQL scene, not synthetic drafts."""
    envelope=stage_envelope(conn,world,metadata)
    folder=Path(outbox_dir).resolve()
    if folder.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ArchiveError("Keep canonical outbox outside checkout")
    transport=CanonSceneTransport(http,source)
    # Dedicated outbox per canonical destination, not the staging archive.
    result=ArchiveOutbox(folder/("canon-"+transport.source+".sqlite3"))._deliver(envelope,transport)
    ident=result["stage_page_id"]
    links=transport.sync_backlinks(ident,envelope)
    return {"scene_page_id":ident,"envelope_hash":envelope["hash"],**links,
            "status":"scene_projection_written","canonical_ack_allowed":False}
