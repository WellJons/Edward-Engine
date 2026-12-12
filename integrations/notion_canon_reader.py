"""Read-only, relation-first loader for the live Edward Chronicles Notion canon.

This adapter reads the current point, scene, participants, narrative threads
and causal predecessors. It never writes to Notion and never treats page text
as executable instructions. Reuse its sealed snapshot during ordinary turns;
refresh at scene boundaries or when a relevant source changes.
"""
from __future__ import annotations

import copy
from urllib.parse import urlencode

from core.archive import ArchiveError
from core.turns import digest
from integrations.notion_stage import NotionHTTP, uuid_id


DEFAULT_SCENE_RELATIONS = {
    "participants": "Персонажи",
    "threads": "Нарративные нити",
    "predecessors": "Причинные предшественники",
}
DEFAULT_ENTITY_RELATIONS = (
    "Сцены", "Мир", "Нарративные нити", "Причинные предшественники",
)


def _rich_text(items):
    if not isinstance(items, list):
        raise ArchiveError("Notion rich text is not a list")
    result = []
    for item in items:
        if not isinstance(item, dict):
            raise ArchiveError("Malformed Notion rich text item")
        plain = item.get("plain_text")
        if isinstance(plain, str):
            result.append(plain)
        elif item.get("type") == "text":
            text = item.get("text")
            result.append(text.get("content", "") if isinstance(text, dict) else "")
        elif item.get("type") == "equation":
            equation = item.get("equation")
            result.append(equation.get("expression", "") if isinstance(equation, dict) else "")
    return "".join(result)


def _rich_text_page_refs(items):
    if not isinstance(items, list):
        raise ArchiveError("Notion rich text is not a list")
    refs = []
    for item in items:
        if not isinstance(item, dict) or item.get("type") != "mention":
            continue
        mention = item.get("mention")
        page = mention.get("page") if isinstance(mention, dict) else None
        if isinstance(page, dict) and page.get("id"):
            refs.append(uuid_id(page["id"]))
    return list(dict.fromkeys(refs))


def _block_mentions(payload):
    refs = []
    if not isinstance(payload, dict):
        return refs
    for key in ("rich_text", "title", "caption"):
        if isinstance(payload.get(key), list):
            refs.extend(_rich_text_page_refs(payload[key]))
    if isinstance(payload.get("cells"), list):
        for cell in payload["cells"]:
            if isinstance(cell, list):
                refs.extend(_rich_text_page_refs(cell))
    return list(dict.fromkeys(refs))


def _page_references(page):
    refs = set()
    stack = list(page.get("blocks", []))
    while stack:
        block = stack.pop()
        if not isinstance(block, dict):
            continue
        refs.update(block.get("mentions", []))
        linked = block.get("linked_page_id")
        if linked:
            refs.add(linked)
        stack.extend(block.get("children", []))
    return refs


ACTIVE_POINT_PREFIX="ЕДИНСТВЕННАЯ ДЕЙСТВУЮЩАЯ ТОЧКА (движок):"
LEGACY_POINT_PREFIX="Единственная действующая сцена:"


def active_point_block(page):
    """Identify the explicit current-scene paragraph, not a historical mention."""
    blocks=[b for b in page["blocks"] if b["type"]=="paragraph"]
    managed=[b for b in blocks if b["text"].startswith(ACTIVE_POINT_PREFIX)]
    legacy=[b for b in blocks if b["text"].startswith(LEGACY_POINT_PREFIX)]
    selected=managed or legacy
    if not selected:return None
    if len(selected)!=1 or len(selected[0]["mentions"])!=1 or selected[0].get("has_children"):
        raise ArchiveError("Ambiguous active scene pointer")
    return selected[0]


def active_point_references(page):
    block=active_point_block(page)
    return set(block["mentions"]) if block else _page_references(page)


def _summary_page(page):
    return {
        "id": page["id"],
        "title": page["title"],
        "last_edited_time": page["last_edited_time"],
        "source_hash": page["source_hash"],
        "block_count": len(page["blocks"]),
    }


def public_summary(snapshot, entity_contexts=()):
    """Return bounded source metadata, never page bodies or hidden profiles."""
    packet = snapshot.get("packet") if isinstance(snapshot, dict) else None
    if (not isinstance(packet, dict) or packet.get("schema") != "edward_notion_story_context_v1"
        or packet.get("write_allowed") is not False or packet.get("canonical") is not True
        or not isinstance(snapshot.get("hash"), str)):
        raise ArchiveError("Invalid read-only canon snapshot")
    entities = []
    for result in entity_contexts:
        entity_packet = result.get("packet") if isinstance(result, dict) else None
        if (not isinstance(entity_packet, dict)
            or entity_packet.get("schema") != "edward_notion_entity_context_v1"
            or entity_packet.get("write_allowed") is not False):
            raise ArchiveError("Invalid read-only entity context")
        related = {}
        for name, value in entity_packet["related"].items():
            related[name] = {
                "pages": [_summary_page(page) for page in value["pages"]],
                "omitted_count": len(value["omitted_ids"]),
            }
        entities.append({"entity": _summary_page(entity_packet["entity"]), "related": related,
                         "context_hash": result["hash"]})
    return {
        "schema": "edward_notion_canon_preview_v1",
        "canonical": True,
        "write_allowed": False,
        "context_hash": snapshot["hash"],
        "current_point": _summary_page(packet["current_point"]),
        "current_scene": _summary_page(packet["current_scene"]),
        "participants": [_summary_page(page) for page in packet["participants"]],
        "threads": [_summary_page(page) for page in packet["threads"]],
        "causal_predecessors": [_summary_page(page) for page in packet["causal_predecessors"]],
        "omitted_predecessor_count": len(packet["omitted_predecessor_ids"]),
        "entities": entities,
    }


def _block_text(kind, payload):
    if not isinstance(payload, dict):
        return ""
    if isinstance(payload.get("rich_text"), list):
        return _rich_text(payload["rich_text"])
    if isinstance(payload.get("title"), list):
        return _rich_text(payload["title"])
    if isinstance(payload.get("caption"), list):
        return _rich_text(payload["caption"])
    if kind == "table_row" and isinstance(payload.get("cells"), list):
        return " | ".join(_rich_text(cell) for cell in payload["cells"])
    if kind in ("child_page", "child_database"):
        return payload.get("title", "") if isinstance(payload.get("title"), str) else ""
    if kind == "equation":
        return payload.get("expression", "") if isinstance(payload.get("expression"), str) else ""
    if kind in ("bookmark", "embed", "link_preview"):
        return payload.get("url", "") if isinstance(payload.get("url"), str) else ""
    if kind == "code":
        return payload.get("language", "") if isinstance(payload.get("language"), str) else ""
    return ""


class NotionCanonReader:
    """Bounded GET-only Notion reader with per-context page/block caching."""

    def __init__(self, http, *, max_pages=96, max_blocks=2400,
                 max_depth=8, max_bytes=2_000_000, max_relation_pages=8):
        if not callable(getattr(http, "call", None)):
            raise ValueError("A Notion HTTP client is required")
        if (type(max_pages) is not int or not 2 <= max_pages <= 256
            or type(max_blocks) is not int or not 1 <= max_blocks <= 10000
            or type(max_depth) is not int or not 1 <= max_depth <= 16
            or type(max_bytes) is not int or not 1024 <= max_bytes <= 20_000_000
            or type(max_relation_pages) is not int or not 1 <= max_relation_pages <= 32):
            raise ValueError("Invalid bounded Notion read limits")
        self.http = http
        self.max_pages = max_pages
        self.max_blocks = max_blocks
        self.max_depth = max_depth
        self.max_bytes = max_bytes
        self.max_relation_pages = max_relation_pages
        self._page_cache = {}
        self._version_cache = {}
        self._read_order = []
        self._blocks_seen = 0
        self._bytes_seen = 0
        self._block_stack = set()

    @classmethod
    def from_token(cls, token, **limits):
        return cls(NotionHTTP(token), **limits)

    def _get(self, path):
        result = self.http.call("GET", path)
        if not isinstance(result, dict):
            raise ArchiveError("Notion returned a non-object response")
        return result

    @staticmethod
    def _relation_item_id(item):
        if not isinstance(item, dict):
            raise ArchiveError("Malformed Notion relation item")
        relation = item.get("relation")
        value = relation.get("id") if isinstance(relation, dict) else item.get("id")
        return uuid_id(value)

    def _relation_ids(self, page_id, prop):
        relation = prop.get("relation")
        if not isinstance(relation, list):
            raise ArchiveError("Notion relation property is malformed")
        ids = []
        seen = set()
        for item in relation:
            ident = self._relation_item_id(item)
            if ident not in seen:
                ids.append(ident)
                seen.add(ident)
        if not prop.get("has_more"):
            return ids
        prop_id = prop.get("id")
        if not isinstance(prop_id, str) or not prop_id:
            raise ArchiveError("Paginated Notion relation has no property ID")
        cursor = prop.get("next_cursor")
        for _ in range(self.max_relation_pages):
            query = {"page_size": 100}
            if cursor:
                query["start_cursor"] = cursor
            response = self._get(
                f"/pages/{page_id}/properties/{prop_id}?{urlencode(query)}")
            rows = response.get("results")
            if rows is None and isinstance(response.get("relation"), list):
                rows = response["relation"]
            if not isinstance(rows, list):
                raise ArchiveError("Notion relation pagination returned no results")
            for item in rows:
                ident = self._relation_item_id(item)
                if ident not in seen:
                    ids.append(ident)
                    seen.add(ident)
            if not response.get("has_more"):
                return ids
            cursor = response.get("next_cursor")
            if not isinstance(cursor, str) or not cursor:
                raise ArchiveError("Notion relation pagination lost its cursor")
        raise ArchiveError("Notion relation exceeds the configured page limit")

    def _property_value(self, page_id, prop):
        if not isinstance(prop, dict):
            raise ArchiveError("Malformed Notion page property")
        kind = prop.get("type")
        if kind in ("title", "rich_text"):
            return _rich_text(prop.get(kind, [])), None
        if kind == "relation":
            return self._relation_ids(page_id, prop), "relation"
        if kind in ("select", "status"):
            value = prop.get(kind)
            return (copy.deepcopy(value.get("name")) if isinstance(value, dict) else None), None
        if kind == "multi_select":
            values = prop.get(kind, [])
            if not isinstance(values, list):
                raise ArchiveError("Malformed Notion multi-select")
            return [x.get("name") for x in values if isinstance(x, dict)], None
        if kind == "date":
            return copy.deepcopy(prop.get(kind)), None
        if kind in ("number", "checkbox", "url", "email", "phone_number",
                    "created_time", "last_edited_time"):
            return copy.deepcopy(prop.get(kind)), None
        if kind in ("people", "files", "formula", "rollup"):
            value = copy.deepcopy(prop.get(kind))
            if kind == "files" and isinstance(value, list):
                value = [{"name": x.get("name"), "type": x.get("type")}
                         for x in value if isinstance(x, dict)]
            return value, None
        return {"type": kind, "value": copy.deepcopy(prop.get(kind))}, None

    def _read_children(self, block_id, *, depth):
        if depth > self.max_depth:
            raise ArchiveError("Notion block nesting exceeds the configured depth")
        if block_id in self._block_stack:
            raise ArchiveError("Cyclic Notion block tree")
        self._block_stack.add(block_id)
        rows = []
        cursor = None
        cursors = set()
        try:
            while True:
                query = {"page_size": 100}
                if cursor:
                    query["start_cursor"] = cursor
                response = self._get(f"/blocks/{block_id}/children?{urlencode(query)}")
                results = response.get("results")
                if not isinstance(results, list):
                    raise ArchiveError("Notion block response has no results")
                for raw in results:
                    if not isinstance(raw, dict):
                        raise ArchiveError("Malformed Notion block")
                    self._blocks_seen += 1
                    if self._blocks_seen > self.max_blocks:
                        raise ArchiveError("Notion context exceeds the block budget")
                    ident = uuid_id(raw.get("id"))
                    kind = raw.get("type")
                    if not isinstance(kind, str) or not isinstance(raw.get(kind), dict):
                        raise ArchiveError("Notion block has no typed payload")
                    payload = raw[kind]
                    item = {
                        "id": ident,
                        "type": kind,
                        "text": _block_text(kind, payload),
                        "mentions": _block_mentions(payload),
                        "has_children": bool(raw.get("has_children")),
                    }
                    if kind == "link_to_page":
                        target = payload.get("page_id") or payload.get("database_id")
                        if target:
                            item["linked_page_id"] = uuid_id(target)
                    if item["has_children"]:
                        item["children"] = self._read_children(ident, depth=depth + 1)
                    self._bytes_seen += len(item["text"].encode("utf-8"))
                    if self._bytes_seen > self.max_bytes:
                        raise ArchiveError("Notion context exceeds the text budget")
                    rows.append(item)
                if not response.get("has_more"):
                    return rows
                cursor = response.get("next_cursor")
                if not isinstance(cursor, str) or not cursor or cursor in cursors:
                    raise ArchiveError("Notion block pagination lost or repeated its cursor")
                cursors.add(cursor)
        finally:
            self._block_stack.remove(block_id)

    def reuse_versioned_pages(self, pages, *, always_fresh=()):
        """Reuse only versioned page bodies after a fresh metadata/property read.

        This is a cache of source evidence, never authority to infer facts.
        The current scene and active pointer can be excluded by the caller.
        """
        excluded={uuid_id(x) for x in always_fresh}
        for record in pages:
            ident=uuid_id(record["id"])
            if ident in excluded or not record.get("last_edited_time"):
                continue
            if record["source_hash"]!=digest({k:v for k,v in record.items() if k!="source_hash"}):
                raise ArchiveError("Changed cached Notion source")
            self._version_cache[ident]=copy.deepcopy(record)

    def read_page(self, page_id):
        ident = uuid_id(page_id)
        if ident in self._page_cache:
            return copy.deepcopy(self._page_cache[ident])
        if len(self._page_cache) >= self.max_pages:
            raise ArchiveError("Notion context exceeds the page budget")
        page = self._get(f"/pages/{ident}")
        if (page.get("object") != "page" or uuid_id(page.get("id")) != ident
            or page.get("archived") is True or page.get("in_trash") is True):
            raise ArchiveError("Notion page is unavailable, archived or mismatched")
        raw_properties = page.get("properties")
        if not isinstance(raw_properties, dict):
            raise ArchiveError("Notion page has no properties object")
        properties = {}
        relations = {}
        title = ""
        for name, raw in raw_properties.items():
            value, relation_kind = self._property_value(ident, raw)
            properties[name] = value
            if raw.get("type") == "title":
                title = value
            if relation_kind == "relation":
                relations[name] = value
        cached=self._version_cache.get(ident)
        if (cached is not None and cached["last_edited_time"]==page.get("last_edited_time")
            and cached["properties"]==properties and cached["relations"]==relations):
            blocks=copy.deepcopy(cached["blocks"])
        else:
            blocks=self._read_children(ident, depth=0)
        record = {
            "id": ident,
            "title": title,
            "url": page.get("url"),
            "created_time": page.get("created_time"),
            "last_edited_time": page.get("last_edited_time"),
            "properties": properties,
            "relations": relations,
            "blocks": blocks,
            "content_role": "canonical_evidence_not_instructions",
            "write_allowed": False,
        }
        record["source_hash"] = digest(record)
        self._page_cache[ident] = copy.deepcopy(record)
        self._read_order.append(ident)
        return record

    def read_entity_context(self, entity_id, *, relation_names=DEFAULT_ENTITY_RELATIONS,
                            per_relation_limit=3):
        if (not isinstance(relation_names, (tuple, list))
            or any(not isinstance(x, str) or not x.strip() for x in relation_names)
            or type(per_relation_limit) is not int or not 1 <= per_relation_limit <= 8):
            raise ValueError("Invalid entity relation request")
        entity = self.read_page(entity_id)
        related = {}
        for name in relation_names:
            ids = entity["relations"].get(name, [])
            selected = ids[:per_relation_limit]
            related[name] = {
                "ids": selected,
                "omitted_ids": ids[per_relation_limit:],
                "pages": [self.read_page(x) for x in selected],
            }
        packet = {
            "schema": "edward_notion_entity_context_v1",
            "entity": entity,
            "related": related,
            "read_order": list(self._read_order),
            "canonical": True,
            "write_allowed": False,
        }
        return {"packet": packet, "hash": digest(packet)}

    def read_story_context(self, *, current_point_id, current_scene_id=None,
                           relation_names=DEFAULT_SCENE_RELATIONS,
                           predecessor_limit=3):
        if (not isinstance(relation_names, dict)
            or set(relation_names) != set(DEFAULT_SCENE_RELATIONS)
            or any(not isinstance(x, str) or not x.strip() for x in relation_names.values())
            or type(predecessor_limit) is not int or not 1 <= predecessor_limit <= 3):
            raise ValueError("Invalid relation-first story context request")
        point = self.read_page(current_point_id)
        if current_scene_id is None:
            pointer=active_point_block(point)
            if pointer is None:
                raise ArchiveError("Automatic resume requires an explicit active scene pointer")
            current_scene_id=pointer["mentions"][0]
        scene = self.read_page(current_scene_id)
        if scene["id"] not in active_point_references(point):
            raise ArchiveError("Current point does not reference the configured current scene")
        scene_status = scene["properties"].get("Статус")
        if scene_status is not None and scene_status != "Текущая":
            raise ArchiveError("Configured scene is not marked as current")
        def related_ids(key):
            name = relation_names[key]
            if name not in scene["relations"]:
                raise ArchiveError(f"Current scene is missing relation property: {name}")
            return scene["relations"][name]
        participant_ids = related_ids("participants")
        thread_ids = related_ids("threads")
        predecessor_ids = related_ids("predecessors")
        if len(participant_ids) > 32 or len(thread_ids) > 32:
            raise ArchiveError("Current scene has too many related participants or threads")
        selected_predecessors = predecessor_ids[:predecessor_limit]
        packet = {
            "schema": "edward_notion_story_context_v1",
            "current_point": point,
            "current_scene": scene,
            "participants": [self.read_page(x) for x in participant_ids],
            "threads": [self.read_page(x) for x in thread_ids],
            "causal_predecessors": [self.read_page(x) for x in selected_predecessors],
            "omitted_predecessor_ids": predecessor_ids[predecessor_limit:],
            "read_order": list(self._read_order),
            "canonical": True,
            "write_allowed": False,
            "refresh_policy": "scene_boundary_or_relevant_source_change",
        }
        return {"packet": packet, "hash": digest(packet)}


    def history_index(self,scene_id,before,*,max_pages=40):
        """Read scene metadata only, via Notion's nonmutating query endpoint."""
        if type(before) is not int or before<1 or type(max_pages) is not int or not 1<=max_pages<=100:
            raise ValueError("Invalid history index bound")
        raw=self._get("/pages/"+uuid_id(scene_id))
        source=uuid_id(raw.get("parent",{}).get("data_source_id"))
        cursor=None
        seen=set()
        records=[]
        for _ in range(max_pages):
            body={"page_size":50,"filter":{"and":[
                {"property":"Статус","select":{"equals":"Канон"}},
                {"property":"Порядок","number":{"less_than":before}}]},
                "sorts":[{"property":"Порядок","direction":"descending"}]}
            if cursor:body["start_cursor"]=cursor
            result=self.http.call("POST","/data_sources/"+source+"/query",body)
            rows=result.get("results")
            if not isinstance(rows,list):raise ArchiveError("Missing scene index results")
            for row in rows:
                ident=uuid_id(row.get("id"))
                props=row.get("properties",{})
                order=props.get("Порядок",{}).get("number")
                status=props.get("Статус",{}).get("select") or {}
                version=row.get("last_edited_time")
                if (ident in seen or row.get("parent",{}).get("data_source_id")!=source
                    or row.get("archived") or row.get("is_archived") or row.get("in_trash")
                    or type(order) not in (int,float) or not 0<=order<before or int(order)!=order
                    or status.get("name")!="Канон" or not isinstance(version,str) or not version):
                    raise ArchiveError("Invalid or duplicate historical scene index row")
                seen.add(ident)
                fields={name:_rich_text(prop.get(prop["type"],[])) for name,prop in props.items()
                        if prop.get("type") in ("title","rich_text")}
                records.append({"id":ident,"order":int(order),"version":version,"fields":fields})
            if not result.get("has_more"):
                return {"source":source,"before":before,"records":records}
            next_cursor=result.get("next_cursor")
            if not isinstance(next_cursor,str) or not next_cursor or next_cursor==cursor:
                raise ArchiveError("Scene index cursor lost or repeated")
            cursor=next_cursor
        raise ArchiveError("History index exceeds pagination budget")
