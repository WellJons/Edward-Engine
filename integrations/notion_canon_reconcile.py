"""Complete the existing committed-scene projection, with no extra model calls.

The inputs are explicit scene-compiler card deltas, not guesses from prose.
Only a committed SQL scene is eligible at the public entrypoint. This adapter
does not advance SQL or claim a canonical source reimport.
"""
from pathlib import Path
from core.archive import ArchiveError, ArchiveOutbox, make_envelope
from core.turns import digest, canonical_json
import json
from integrations.notion_stage import uuid_id, rich
from integrations.notion_canon_reader import (
    NotionCanonReader, active_point_block, ACTIVE_POINT_PREFIX, _rich_text,
)
from integrations.notion_canon_publish import CanonSceneTransport, RELATIONS
from integrations.postgres_archive import stage_envelope, pending_scene

# Existing Notion schema; descriptive identity, powers, and lore are not
# silently rewritten as side effects of a scene.
CARD_FIELDS={
    "actors":frozenset(("Знания / границы","Состояние","Текущая локация",
        "Связи внутри группы","Эмоциональная память","Текущий внутренний конфликт",
        "Личная цель / желание","Что история в нём изменила","Переломные точки развития",
        "Эволюция — раньше → сейчас","Точка канона")),
    "places":frozenset(("Кратко","Точка канона")),
    "threads":frozenset(("Кратко","Драматический долг","Эмоциональный смысл",
        "Эскалация","Цена игнорирования","Когда учитывать")),
    "arcs":frozenset(("Кратко","Драматический долг","Наследие / что тянется дальше",
        "Открытые долгие линии")),
}


def card_plan(envelope,updates):
    """Bind old/new text to actual participants/related pages."""
    if not isinstance(updates,list):raise ArchiveError("Explicit card changes required")
    result=[]
    seen=set()
    for change in updates:
        if not isinstance(change,dict) or set(change)!={"group","page","fields"}:
            raise ArchiveError("Invalid card change")
        group=change["group"]
        page=uuid_id(change["page"])
        fields=change["fields"]
        if (group not in CARD_FIELDS or page not in envelope["payload"]["relations"][group]
            or page in seen or not isinstance(fields,dict) or not fields):
            raise ArchiveError("Card must belong to this committed scene")
        seen.add(page)
        normalized={}
        for name,value in fields.items():
            if (name not in CARD_FIELDS[group] or not isinstance(value,dict)
                or set(value)!={"before","after"}
                or any(not isinstance(x,str) or len(x)>18000 for x in value.values())
                or value["before"]==value["after"] or not value["after"].strip()):
                raise ArchiveError("Invalid reviewed card delta")
            normalized[name]=dict(value)
        result.append({"group":group,"page":page,"fields":normalized})
    return sorted(result,key=lambda x:x["page"])


def _paragraph(items):
    return {"object":"block","type":"paragraph","paragraph":{"rich_text":items}}


def _mention(ident):
    return {"type":"mention","mention":{"type":"page","page":{"id":ident}}}


def _read_point(http,point):
    reader=NotionCanonReader(http,max_blocks=10000)
    page=reader.read_page(point)
    block=active_point_block(page)
    if block is None:
        raise ArchiveError("No explicit active scene paragraph")
    return block


def _check_card(transport,change):
    page=transport._raw(change["page"])
    dest=transport.schema[RELATIONS[change["group"]]]["relation"].get("data_source_id")
    if not dest or page.get("parent",{}).get("data_source_id")!=dest:
        raise ArchiveError("Wrong card data source")
    for name,value in change["fields"].items():
        prop=page["properties"].get(name,{})
        if prop.get("type")!="rich_text" or _rich_text(prop["rich_text"]) not in (value["before"],value["after"]):
            raise ArchiveError("Card field changed outside the reviewed scene: "+name)
    return page


def _apply_card(transport,ident,envelope,change):
    # All fields use expected-old or exact-new values. Retain the old text
    # in an append-only, receipt-addressed card note before updating summaries.
    # After an ambiguous append, re-read; do not generate or overwrite history.
    page=_check_card(transport,change)
    http=transport.http
    marker="Хроники — изменение карточки ["+envelope["key"]+"]"
    note=marker+"\n"
    for name,value in sorted(change["fields"].items()):
        note+=name+"\nДо: "+value["before"]+"\nПосле: "+value["after"]+"\n\n"
    items=rich(note.rstrip())
    if len(items)>99:raise ArchiveError("Card history note exceeds Notion budget")
    reader=NotionCanonReader(http,max_blocks=10000,max_bytes=20_000_000)
    def matching():
        body=NotionCanonReader(http,max_blocks=10000,max_bytes=20_000_000).read_page(change["page"])
        return [b for b in body["blocks"] if b["text"].startswith(marker)]
    matches=matching()
    if not matches:
        http.call("PATCH","/blocks/"+change["page"]+"/children",
            {"children":[_paragraph(items+[_mention(ident)])]})
        matches=matching()
    # Notion includes the page mention's display name in the text, so compare
    # the exact note prefix and separately verify the actual mention identity.
    if len(matches)!=1 or not matches[0]["text"].startswith(note.rstrip()) or matches[0]["mentions"]!=[ident]:
        raise ArchiveError("Card history receipt mismatch")
    page=_check_card(transport,change)
    props={name:{"rich_text":rich(v["after"])} for name,v in change["fields"].items()
        if _rich_text(page["properties"][name]["rich_text"])!=v["after"]}
    if props:http.call("PATCH","/pages/"+change["page"],{"properties":props})
    after=_check_card(transport,change)
    if any(_rich_text(after["properties"][name]["rich_text"])!=v["after"] for name,v in change["fields"].items()):
        raise ArchiveError("Card change readback mismatch")


def _status(transport,ident,number):
    page=transport._raw(ident)
    if (page.get("parent",{}).get("data_source_id")!=transport.source
        or page["properties"]["Порядок"]["number"]!=number):
        raise ArchiveError("Scene status source mismatch")
    value=page["properties"]["Статус"]["select"]["name"]
    if value not in ("Канон","Текущая"):
        raise ArchiveError("Historical/cancelled scene cannot become current")
    return value


def _set_status(transport,ident,number,wanted):
    if _status(transport,ident,number)!=wanted:
        transport.http.call("PATCH","/pages/"+ident,{"properties":{"Статус":{"select":{"name":wanted}}}})
    if _status(transport,ident,number)!=wanted:
        raise ArchiveError("Scene status readback mismatch")


def finish_projection(transport,ident,envelope,*,point,updates):
    """Idempotent single-writer completion; no cross-page transaction exists."""
    ident=uuid_id(ident)
    point=uuid_id(point)
    p=envelope["payload"]
    prev=uuid_id(p["previous_source"])
    if transport.read(ident)!=envelope:
        raise ArchiveError("Scene receipt mismatch")
    changes=card_plan(envelope,updates)
    pointer=_read_point(transport.http,point)
    if pointer["mentions"] not in ([prev],[ident]):
        raise ArchiveError("Current point has moved elsewhere")
    old_status=_status(transport,prev,p["previous_scene"])
    new_status=_status(transport,ident,p["scene_number"])
    if old_status=="Канон" and new_status=="Канон":
        raise ArchiveError("Both scenes are noncurrent")
    # Validate all mutable summary values before writing any card.
    for change in changes:_check_card(transport,change)
    links=transport.sync_backlinks(ident,envelope)
    for change in changes:_apply_card(transport,ident,envelope,change)
    if links["pending_backlinks"]:
        return {"status":"pending_backlinks","scene_page_id":ident,**links,
                "canonical_ack_allowed":False}
    # Promote new, update exact pointer, then demote old. If interrupted,
    # retry observes the same receipt and completes the remaining operations.
    # The explicit pointer is authoritative during the brief overlap.
    _set_status(transport,ident,p["scene_number"],"Текущая")
    pointer=_read_point(transport.http,point)
    if pointer["mentions"] not in ([prev],[ident]):
        raise ArchiveError("Current point changed during publication")
    suffix="\n"+p["world_date"]+" · "+p["location"]+"\n"+p["endpoint"]+"\nОстальные записи страницы — исторический контекст."
    prefix=ACTIVE_POINT_PREFIX+" "
    if pointer["mentions"]!=[ident] or not pointer["text"].startswith(prefix) or not pointer["text"].endswith(suffix):
        items=rich(prefix)+[_mention(ident)]+rich(suffix)
        transport.http.call("PATCH","/blocks/"+pointer["id"],{"paragraph":{"rich_text":items}})
    fresh=_read_point(transport.http,point)
    if fresh["mentions"]!=[ident] or not fresh["text"].startswith(prefix) or not fresh["text"].endswith(suffix):
        raise ArchiveError("Current pointer readback mismatch")
    _set_status(transport,prev,p["previous_scene"],"Канон")
    return {"status":"notion_projection_complete","scene_page_id":ident,**links,
            "updated_cards":len(changes),"canonical_ack_allowed":False}


def attach_publication_plan(review,committed,metadata,updates):
    """Attach the existing scene compiler's explicit changes before SQL commit.

    The legacy SQL archive preserves additional review keys. This helper
    adds no inference or new acceptance decision. The caller still owns
    the existing review/commit transaction.
    """
    if not isinstance(review,dict) or "notion_projection" in review:
        raise ArchiveError("Expected unmodified scene review")
    if not isinstance(metadata,dict) or set(metadata)&set(committed):
        raise ArchiveError("Metadata cannot override committed scene")
    envelope=make_envelope(committed|metadata)
    changes=card_plan(envelope,updates)
    return json.loads(canonical_json(review|{"notion_projection":{"envelope_hash":envelope["hash"],
        "metadata":metadata,"updates":changes}}))


def committed_publication_plan(conn,world):
    """Recover the exact saved scene plan, never infer missing changes."""
    committed,review=pending_scene(conn,world,with_review=True)
    plan=review.get("notion_projection") if isinstance(review,dict) else None
    if not isinstance(plan,dict) or set(plan)!={"envelope_hash","metadata","updates"}:
        raise ArchiveError("Committed scene has no saved Notion projection")
    metadata=plan["metadata"]
    if not isinstance(metadata,dict) or set(metadata)&set(committed):
        raise ArchiveError("Invalid saved projection metadata")
    envelope=make_envelope(committed|metadata)
    if envelope["hash"]!=plan["envelope_hash"]:
        raise ArchiveError("Saved projection belongs to a different scene")
    return envelope,card_plan(envelope,plan["updates"])


def publish_and_reconcile(conn,world,metadata=None,*,http,source,point,updates=None,outbox_dir):
    """Use only the original pending SQL receipt and stable reviewed metadata.

    A retry must reuse the same metadata and card plan. Store its fingerprint
    in the existing archive outbox directory before any Notion request.
    """
    if metadata is None and updates is None:
        envelope,changes=committed_publication_plan(conn,world)
    elif metadata is not None and updates is not None:
        envelope=stage_envelope(conn,world,metadata)
        changes=card_plan(envelope,updates)
    else:
        raise ArchiveError("Supply both explicit review fields or use saved plan")
    folder=Path(outbox_dir).resolve()
    if folder.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ArchiveError("Keep canonical outbox outside checkout")
    folder.mkdir(parents=True,exist_ok=True)
    source=uuid_id(source);point=uuid_id(point)
    box=ArchiveOutbox(folder/("canon-"+source+".sqlite3"))
    box.enqueue(envelope)
    fingerprint=digest({"envelope":envelope["hash"],"point":point,"updates":changes})
    with box.db() as db:
        db.execute("CREATE TABLE IF NOT EXISTS canon_review (key TEXT PRIMARY KEY, fingerprint TEXT NOT NULL)")
        row=db.execute("SELECT fingerprint FROM canon_review WHERE key=?",(envelope["key"],)).fetchone()
        if row and row[0]!=fingerprint:
            raise ArchiveError("Committed scene card plan changed on retry")
        db.execute("INSERT OR IGNORE INTO canon_review VALUES (?,?)",(envelope["key"],fingerprint))
    transport=CanonSceneTransport(http,source)
    result=box._deliver(envelope,transport)
    return finish_projection(transport,result["stage_page_id"],envelope,point=point,updates=changes)
