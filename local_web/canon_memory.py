"""Private, reusable Notion source memory for the local director.

Refresh explicitly at scene boundaries. Neither a source snapshot nor a
retrieval result authorizes a live turn, an actor's knowledge, or an Astra prompt.
"""
from pathlib import Path
import json
import os
import tempfile
from core.archive import ArchiveError
from core.turns import canonical_json, digest
from core.retrieval import split_sources, verify_coverage, retrieve
from integrations.notion_stage import uuid_id
from integrations.notion_canon_reader import public_summary

MAX_BYTES=32*1024*1024
ROOT=Path(__file__).resolve().parents[1]
METHOD_NAMES=("runbook","protocol","v5","narrative_package")
SCENE_LINKS=("Сцены","Эталонные сцены","Причинные предшественники")
EXPANSION_RELATIONS=(*SCENE_LINKS,"Мир","Нарративные нити","Объекты мира","Связанные статьи","Персонажи","Арка")

def _path(data):
    data=Path(data).resolve()
    if data.is_relative_to(ROOT):
        raise ArchiveError("Keep private Notion memory outside checkout")
    return data/"notion-director-memory.json"

def _pages(packet):
    story=packet["story"]["packet"]
    groups=[packet["methodology"],[story["current_point"],story["current_scene"]],
        story["participants"],story["threads"],story["causal_predecessors"],
        packet["related_world"],packet["related_arcs"]]
    result={}
    for group in groups:
        for page in group:
            ident=uuid_id(page["id"])
            if page["source_hash"]!=digest({k:v for k,v in page.items() if k!="source_hash"}):
                raise ArchiveError("Changed source page")
            if ident in result and result[ident]!=page:
                raise ArchiveError("Conflicting copies of source page")
            result.setdefault(ident,page)
    # Optional on-demand expansions use the existing sealed snapshot and
    # retain the exact relation that established each source's relevance.
    for entry in packet.get("linked_sources",[]):
        if not isinstance(entry,dict) or set(entry)!={"entity","relation","page"}:
            raise ArchiveError("Invalid linked source")
        origin=result.get(entry["entity"])
        page=entry["page"]
        ident=uuid_id(page["id"])
        if (origin is None or entry["relation"] not in EXPANSION_RELATIONS
            or ident not in origin["relations"].get(entry["relation"],[])
            or ident in result
            or page["source_hash"]!=digest({k:v for k,v in page.items() if k!="source_hash"})):
            raise ArchiveError("Changed or unrelated linked source")
        result[ident]=page
    return list(result.values())

def prepare(reader,*,runbook,protocol,v5,narrative_package,current_point,current_scene=None,predecessors=3):
    methods=[uuid_id(x) for x in (runbook,protocol,v5,narrative_package)]
    base_ids=[*methods,uuid_id(current_point)]
    if current_scene is not None:base_ids.append(uuid_id(current_scene))
    if len(set(base_ids))!=len(base_ids):
        raise ArchiveError("Distinct methodological and scene pages required")
    # Order matters: the project protocol precedes the narrative sources.
    methodology=[reader.read_page(ident) for ident in methods]
    story=reader.read_story_context(current_point_id=current_point,
        current_scene_id=current_scene,predecessor_limit=predecessors)
    scene=story["packet"]["current_scene"]
    if scene["id"] in base_ids[:5]:
        raise ArchiveError("Distinct methodological and scene pages required")
    world=scene["relations"].get("Объекты мира",[])
    arcs=scene["relations"].get("Арка",[])
    if len(world)>16 or len(arcs)>8:
        raise ArchiveError("Too many scene-related world or arc pages")
    packet={"schema":"notion_director_memory_v1","scope":"private_director",
        "methodology":methodology,"story":story,
        "related_world":[reader.read_page(ident) for ident in world],
        "related_arcs":[reader.read_page(ident) for ident in arcs],
        "read_only":True,"model_export_allowed":False,"canonical_activation_allowed":False}
    _pages(packet)
    return {"packet":packet,"hash":digest(packet)}

def validate(memory):
    if not isinstance(memory,dict) or set(memory)!={"packet","hash"}:
        raise ArchiveError("Invalid director memory")
    p=memory["packet"]
    if (not isinstance(p,dict) or p.get("schema")!="notion_director_memory_v1"
        or p.get("scope")!="private_director" or p.get("read_only") is not True
        or p.get("model_export_allowed") is not False
        or p.get("canonical_activation_allowed") is not False
        or memory["hash"]!=digest(p)):
        raise ArchiveError("Changed director memory")
    if len(p["methodology"])!=len(METHOD_NAMES) or p["story"]["hash"]!=digest(p["story"]["packet"]):
        raise ArchiveError("Changed methodology or story context")
    return _pages(p)

def _save(data,memory):
    path=_path(data)
    validate(memory)
    raw=canonical_json(memory).encode("utf-8")
    if len(raw)>MAX_BYTES:
        raise ArchiveError("Private Notion memory exceeds file budget")
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".notion-memory-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(raw);stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return summary(memory)

def refresh(data,reader,**kwargs):
    # A full explicit refresh starts a new capture; old linked pages are
    # not silently carried across changed scene/relationship boundaries.
    return _save(data,prepare(reader,**kwargs))

def load(data):
    with _path(data).open("rb") as stream:
        raw=stream.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ArchiveError("Private Notion memory exceeds file budget")
    memory=json.loads(raw)
    validate(memory)
    return memory

def summary(memory):
    pages=validate(memory)
    p=memory["packet"]
    s=public_summary(p["story"])
    # Do not expose participant names, hidden profiles, source text or even
    # page identifiers in a public player status; this is CLI-only metadata.
    return {"status":"cached_source_snapshot","snapshot_hash":memory["hash"],
        "source_count":len(pages),"participant_count":len(s["participants"]),
        "thread_count":len(s["threads"]),"predecessor_count":len(s["causal_predecessors"]),
        "world_count":len(p["related_world"]),"arc_count":len(p["related_arcs"]),
        "scene_source_hash":s["current_scene"]["source_hash"],
        "freshness":"last_explicit_refresh","canonical_activation_allowed":False}

def related_index(memory,entity_id,relation):
    """List actual cached relation IDs without fetching hundreds of scenes."""
    pages={p["id"]:p for p in validate(memory)}
    ident=uuid_id(entity_id)
    if ident not in pages or relation not in EXPANSION_RELATIONS:
        raise ArchiveError("Unknown cached entity or supported relation")
    ids=pages[ident]["relations"].get(relation,[])
    return {"scope":"private_director","snapshot_hash":memory["hash"],
        "entity":ident,"relation":relation,
        "sources":[{"id":i,"cached":i in pages,
                    **({"title":pages[i]["title"]} if i in pages else {})} for i in ids],
        "model_export_allowed":False}


def expand(data,reader,*,entity_id,relation,page_ids):
    """Fetch only explicitly selected actual links; persist once, not per turn.

    Cached links establish selection, not temporal truth or actor knowledge.
    Expanded pages are private evidence and never enter a model automatically.
    """
    memory=load(data)
    index=related_index(memory,entity_id,relation)
    if not isinstance(page_ids,(list,tuple)) or not 1<=len(page_ids)<=16:
        raise ValueError("Select 1–16 related page IDs")
    ids=[uuid_id(i) for i in page_ids]
    eligible={row["id"]:row["cached"] for row in index["sources"]}
    if len(set(ids))!=len(ids) or any(i not in eligible for i in ids):
        raise ArchiveError("Selection contains duplicate or unrelated sources")
    packet=memory["packet"]
    added=[]
    for ident in ids:
        if eligible[ident]:continue
        page=reader.read_page(ident)
        added.append({"entity":index["entity"],"relation":relation,"page":page})
    if added:
        packet["linked_sources"]=[*packet.get("linked_sources",[]),*added]
        memory={"packet":packet,"hash":digest(packet)}
        result=_save(data,memory)
    else:
        result=summary(memory)
    return {**result,"added_count":len(added),
            "linked_source_count":len(packet.get("linked_sources",[]))}


def _scene_order(page):
    value=page["properties"].get("Порядок")
    if type(value) not in (int,float) or not 0<=value<10**9 or int(value)!=value:
        return None
    return int(value)


def _historical_scene(memory,scene_id):
    """Use only a captured earlier scene, not a future/cancelled card."""
    p=memory["packet"];story=p["story"]["packet"]
    current=story["current_scene"]
    scenes={x["id"]:x for x in story["causal_predecessors"]}
    for e in p.get("linked_sources",[]):
        if e["relation"] in SCENE_LINKS:scenes[e["page"]["id"]]=e["page"]
    scene=scenes.get(uuid_id(scene_id))
    stop=_scene_order(current)
    order=_scene_order(scene) if scene else None
    if (scene is None or scene["id"]==current["id"] or stop is None or order is None
        or order>=stop or scene["properties"].get("Статус")!="Канон"):
        raise ArchiveError("Not a captured earlier canonical scene")
    return scene


def excerpts(memory,query,*,limit=6):
    """Reuse exact existing source retrieval locally; never send to shared Astra."""
    if not isinstance(query,str) or not query.strip() or len(query)>2000 or type(limit) is not int or not 1<=limit<=16:
        raise ValueError("Invalid local memory search")
    pages=validate(memory)
    # Readable lossless JSON representation of the captured source record;
    # all text, block IDs, properties and relations remain in the local file.
    sources=[{"id":page["id"],"rank":i+1,"hash":page["source_hash"],
        "body":json.dumps(page,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)}
        for i,page in enumerate(pages)]
    chunks=split_sources(sources,max_chars=2400)
    verify_coverage(sources,chunks)
    return {"scope":"private_director","snapshot_hash":memory["hash"],
        "model_export_allowed":False,"excerpts":retrieve(chunks,query,limit=limit)}


def resume_anchor(memory,scene_id,quote,*,block_id=None):
    """Locate a reviewed historical stopping point in the cached source.

    An exact quote identifies a position, not authorization to roll back.
    Only the current scene or its captured causal predecessors are eligible.
    The returned metadata contains no source text or future events.
    """
    validate(memory)
    ident=uuid_id(scene_id)
    wanted=uuid_id(block_id) if block_id is not None else None
    if not isinstance(quote,str) or not quote.strip() or len(quote)>4000:
        raise ValueError("Provide a nonempty exact scene excerpt of at most 4000 characters")
    story=memory["packet"]["story"]["packet"]
    scenes={p["id"]:p for p in [story["current_scene"],*story["causal_predecessors"]]}
    page=scenes.get(ident)
    if page is None:
        page=_historical_scene(memory,ident)
    def ordered(blocks):
        for block in blocks:
            yield block
            yield from ordered(block.get("children",[]))
    blocks=list(ordered(page["blocks"]))
    matches=[]
    for index,block in enumerate(blocks):
        if wanted is not None and block["id"]!=wanted:continue
        text=block["text"]
        start=text.find(quote)
        while start>=0:
            matches.append((index,block,start,start+len(quote)))
            if len(matches)>1:
                raise ArchiveError("Scene excerpt is ambiguous; use a unique exact excerpt or block ID")
            start=text.find(quote,start+1)
    if not matches:
        raise ArchiveError("Exact scene excerpt not found in the captured source")
    index,block,start,end=matches[0]
    # The prefix digest deliberately excludes subsequent blocks and text,
    # even when the same Notion scene page was later appended to.
    prefix=[{"id":b["id"],"text":b["text"]} for b in blocks[:index]]
    prefix.append({"id":block["id"],"text":block["text"][:end]})
    return {"schema":"notion_scene_resume_anchor_v1","scope":"private_director",
        "snapshot_hash":memory["hash"],"scene_id":ident,"scene_source_hash":page["source_hash"],
        "block_id":block["id"],"start":start,"end":end,"quote_hash":digest(quote),
        "prefix_hash":digest(prefix),"following_block_count":len(blocks)-index-1,
        "following_character_count_in_block":len(block["text"])-end,
        "canonical_activation_allowed":False,"model_export_allowed":False}


def history_document(memory,scene_id,quote,*,block_id=None):
    """Exact excerpt document for the EXISTING prepare_live_history pipeline.

    Explicit human/director review is still needed for scope, stopping point
    and provenance. A page order/status alone cannot establish that appended
    text belongs to the old moment or that the protagonist witnessed it.
    """
    validate(memory)
    page=_historical_scene(memory,scene_id)
    anchor=resume_anchor(memory,page["id"],quote,block_id=block_id)
    if not page.get("last_edited_time"):
        raise ArchiveError("Historical scene has no source version")
    return {"source_id":page["id"],
        "page_url":"https://app.notion.com/p/"+page["id"].replace("-",""),
        "source_version":page["last_edited_time"],"scene_order":_scene_order(page),
        "canon_status":"Канон","excerpt":quote,
        "evidence":f"Cached Notion source {page['source_hash']}; block {anchor['block_id']}; offsets {anchor['start']}:{anchor['end']}; snapshot {memory['hash']}. Exact excerpt; chronology and audience require review."}


def migration_documents(memory,boundary,selections):
    """Batch exact cached excerpts for the existing stopped migration.

    IDs/order must agree, but Notion page hashes and legacy database source
    hashes are different formats. This is source preparation, not proof that
    the current endpoint or viewer perspective has been semantically reviewed.
    """
    validate(memory)
    current=memory["packet"]["story"]["packet"]["current_scene"]
    if (not isinstance(boundary,dict)
        or boundary.get("source_id")!=current["id"]
        or type(boundary.get("source_scene")) is not int
        or boundary["source_scene"]!=_scene_order(current)):
        raise ArchiveError("Cached Notion scene differs from migration boundary")
    if not isinstance(selections,list) or not 1<=len(selections)<=500:
        raise ValueError("Select 1–500 historical excerpts")
    documents=[]
    seen=set()
    for selection in selections:
        if (not isinstance(selection,dict)
            or set(selection)-{"block_id"}!={"scene_id","quote"}):
            raise ValueError("Each selection requires scene_id, quote and optional block_id")
        sid=uuid_id(selection["scene_id"])
        if sid in seen:
            raise ValueError("Select one excerpt document per historical scene")
        seen.add(sid)
        documents.append(history_document(memory,sid,selection["quote"],
            block_id=selection.get("block_id")))
    return documents


def reviewed_resume_boundary(memory,status):
    """Match the stopped runtime against the exact cached current scene.

    Only used once during migration preparation. A matching scene number alone
    is insufficient: old branches can reuse the same number. Notion's exact
    endpoint is the cross-source anchor; the database hash is retained in its
    original format. Does not grant authority to activate or advance play.
    """
    validate(memory)
    current=memory["packet"]["story"]["packet"]["current_scene"]
    props=current["properties"]
    if props.get("Статус")!="Текущая":
        raise ArchiveError("Expected the current Notion scene")
    endpoint=props.get("Конечная секунда")
    if not isinstance(endpoint,str) or not endpoint.strip():
        raise ArchiveError("Current Notion scene has no exact endpoint")
    if not isinstance(status,dict):
        raise ArchiveError("Missing stopped database runtime")
    world,runtime=status.get("world"),status.get("runtime")
    if not isinstance(world,dict) or not isinstance(runtime,dict):
        raise ArchiveError("Missing stopped database runtime")
    if (runtime.get("source_id")!=current["id"]
        or runtime.get("source_scene")!=_scene_order(current)
        or runtime.get("endpoint")!=endpoint):
        raise ArchiveError("Runtime and Notion disagree on the exact current scene/endpoint")
    boundary={"world":world["id"],"revision":world["revision"],"minute":world["minute"],
        "source_scene":runtime["source_scene"],"source_id":runtime["source_id"],
        "source_hash":runtime["source_hash"],"endpoint":runtime["endpoint"]}
    from integrations.postgres_migration_source import _status
    _status(status,boundary)
    return boundary


def recall_related(data,reader,query,*,limit=6,max_new=8):
    """Automatic bounded relation-first recall for the private director.

    Resolve exact related page IDs from the existing snapshot, without asking
    the player for page IDs. Prefer explicitly mentioned entities, otherwise
    the current cast/threads/world/arc. Read only uncached candidate bodies.
    This is retrieval, not proof of what any character knows.
    """
    import re
    if not isinstance(query,str) or not query.strip() or len(query)>2000:
        raise ValueError("Invalid recall cue")
    if type(max_new) is not int or not 1<=max_new<=16 or type(limit) is not int or not 1<=limit<=16:
        raise ValueError("Invalid recall budget")
    memory=load(data)
    pages=validate(memory)
    packet=memory["packet"]
    story=packet["story"]["packet"]
    stop=_scene_order(story["current_scene"])
    if stop is None:
        raise ArchiveError("Current scene has no numeric order")
    def words(value):
        return {w[:5] for w in re.findall(r"[^\W\d_]+",value.casefold().replace("ё","е")) if len(w)>=4}
    terms=words(query)
    roots=[*story["participants"],*story["threads"],*packet["related_world"],*packet["related_arcs"]]
    root_ids={p["id"] for p in roots}
    matched=[p for p in pages if p["id"] not in root_ids and any(p["relations"].get(r) for r in SCENE_LINKS)
             and words(p["title"]) & terms and p not in packet["methodology"]]
    roots=list({p["id"]:p for p in [*roots,*matched]}.values())
    ranked=sorted(roots,key=lambda p:-len(words(p["title"]) & terms))
    matched=[p for p in ranked if words(p["title"]) & terms]
    if matched:ranked=matched
    known={p["id"] for p in pages}
    known_relations=set(known)
    # Round-robin across relevant cards, so a protagonist with hundreds of
    # scenes cannot monopolize the recall budget. Notion relation order is
    # not a chronology guarantee; inspect actual order/status after reading.
    queues=[]
    for p in ranked:
        links=[]
        for rel in ("Причинные предшественники","Эталонные сцены","Сцены"):
            links.extend((p["id"],rel,i) for i in p["relations"].get(rel,[]) if i not in known)
        if links:queues.append(iter(links))
    selected=[]
    seen=set(known_relations)
    while queues and len(selected)<max_new:
        active=[]
        for q in queues:
            for origin,rel,ident in q:
                if ident in seen:continue
                seen.add(ident);selected.append((origin,rel,ident));active.append(q);break
            if len(selected)>=max_new:break
        queues=active
    added=[]
    skipped=0
    for origin,rel,ident in selected:
        page=reader.read_page(ident)
        order=_scene_order(page)
        if order is None or order>=stop or page["properties"].get("Статус")!="Канон":
            skipped+=1
            continue
        added.append({"entity":origin,"relation":rel,"page":page})
    if added:
        packet["linked_sources"]=[*packet.get("linked_sources",[]),*added]
        memory={"packet":packet,"hash":digest(packet)}
        _save(data,memory)
    result=excerpts(memory,query,limit=limit)
    return {**result,"fetched_count":len(selected),"added_count":len(added),
            "skipped_nonhistorical_count":skipped,
            "search_scope":"cached_and_bounded_related_scenes"}


def _archive_path(data):
    return _path(data).with_name("notion-history-index.json")


def _archive_read(data):
    path=_archive_path(data)
    if not path.exists():return None
    with path.open("rb") as stream:raw=stream.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ArchiveError("History index cache exceeds budget")
    saved=json.loads(raw)
    if not isinstance(saved,dict) or set(saved)!={"packet","hash"} or saved["hash"]!=digest(saved["packet"]):
        raise ArchiveError("Changed historical index")
    return saved["packet"]


def _archive_save(data,packet):
    path=_archive_path(data)
    raw=canonical_json({"packet":packet,"hash":digest(packet)}).encode("utf-8")
    if len(raw)>MAX_BYTES:raise ArchiveError("History index cache exceeds budget")
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".notion-history-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(raw);stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def recall_archive(data,reader,query,*,limit=6,max_new=8,refresh_index=False):
    """Search the entire earlier scene metadata index, then read relevant bodies.

    Current cast is not a restriction: absent characters and old arcs can
    be recalled. The index is cached per scene; unchanged historical bodies
    survive refreshes of the current canon. This is private source retrieval,
    not knowledge attribution or exhaustive search of unread prose.
    """
    import re
    if not isinstance(query,str) or not query.strip() or len(query)>2000:
        raise ValueError("Invalid archive query")
    if type(limit) is not int or not 1<=limit<=16 or type(max_new) is not int or not 0<=max_new<=16:
        raise ValueError("Invalid archive lookup budget")
    memory=load(data)
    current=memory["packet"]["story"]["packet"]["current_scene"]
    stop=_scene_order(current)
    if stop is None:raise ArchiveError("Current scene has no numeric order")
    anchor={"id":current["id"],"hash":current["source_hash"],"before":stop}
    prior=_archive_read(data)
    if prior and prior.get("anchor")==anchor and not refresh_index:
        index=prior["index"]
    else:
        index=reader.history_index(current["id"],stop)
    if index["before"]!=stop:raise ArchiveError("Archive index boundary mismatch")
    rows={r["id"]:r for r in index["records"]}
    if len(rows)!=len(index["records"]) or any(not 0<=r["order"]<stop for r in rows.values()):
        raise ArchiveError("Invalid historical index entries")
    cached={}
    candidates=list((prior or {}).get("pages",[])) if prior and prior["index"]["source"]==index["source"] else []
    candidates.extend(p for p in validate(memory) if p["id"] in rows)
    def usable(page):
        row=rows.get(page["id"])
        return (row is not None and row["version"]==page.get("last_edited_time")
            and row["order"]==_scene_order(page) and page["properties"].get("Статус")=="Канон"
            and page["source_hash"]==digest({k:v for k,v in page.items() if k!="source_hash"}))
    for page in candidates:
        if usable(page):cached[page["id"]]=page
    def tokens(text):
        return {w[:5] for w in re.findall(r"[^\W\d_]+",text.casefold().replace("ё","е")) if len(w)>=4}
    terms=tokens(query)
    def score(row):
        fields=row["fields"]
        return (3*len(terms & tokens(fields.get("Сцена",""))) +
            len(terms & tokens(" ".join(fields.values()))))
    ranked=sorted((r for r in rows.values() if score(r)),key=lambda r:(-score(r),-r["order"],r["id"]))
    fetched=0
    for row in ranked:
        if fetched>=max_new:break
        if row["id"] in cached:continue
        page=reader.read_page(row["id"])
        if not usable(page):
            raise ArchiveError("Historical scene changed during retrieval; refresh index")
        cached[page["id"]]=page;fetched+=1
    # Match body text, not just titles or metadata. Include a relevant scene
    # even when its exact prose uses an inflected or synonymous expression.
    sources=[{"id":p["id"],"rank":i+1,"hash":p["source_hash"],
        "body":json.dumps(p,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)}
        for i,p in enumerate(sorted(cached.values(),key=lambda p:(-score(rows[p["id"]]),-rows[p["id"]]["order"])))]
    chunks=split_sources(sources,max_chars=2400)
    verify_coverage(sources,chunks)
    matches=retrieve(chunks,query,limit=limit)
    if not matches and terms:
        matches=sorted((c for c in chunks if terms & tokens(c["text"])),
            key=lambda c:(-len(terms & tokens(c["text"])),c["rank"],c["start"]))[:limit]
    # Keep only verified historical pages; cap the disk footprint without
    # mutating Notion or the separate current-scene cache.
    saved={"anchor":anchor,"index":index,"pages":list(cached.values())}
    while saved["pages"] and len(canonical_json(saved).encode("utf-8"))>MAX_BYTES-1024:
        saved["pages"].pop(0)
    _archive_save(data,saved)
    return {"scope":"private_director","model_export_allowed":False,
        "search_scope":"all_earlier_scene_metadata_and_cached_bodies",
        "indexed_scene_count":len(rows),"cached_body_count":len(saved["pages"]),
        "fetched_count":fetched,"excerpts":matches}


def recall_for_scene(data,reader,*,source_id,source_scene,player_input,events,max_new=4):
    """Use actual player input and observed events to recall historical sources.

    Invoked by the existing prepared-context path when private Notion memory
    is configured. No extra model call, no automatic actor knowledge, and no
    change to the authoritative SQL source manifest.
    """
    if not isinstance(player_input,str) or not player_input.strip() or not isinstance(events,list):
        raise ArchiveError("Missing scene recall cues")
    memory=load(data)
    current=memory["packet"]["story"]["packet"]["current_scene"]
    source_id=uuid_id(source_id)
    if current["id"]!=source_id:
        # Reuse the existing method and point IDs. Refresh once when SQL
        # moves to a new scene, not for each conversational turn. Save only
        # after Notion has independently confirmed the exact new boundary.
        packet=memory["packet"]
        methods={name:p["id"] for name,p in zip(METHOD_NAMES,packet["methodology"])}
        point_id=packet["story"]["packet"]["current_point"]["id"]
        # Recheck page versions and relations without rereading unchanged
        # historical bodies. The authoritative current pointer and new scene
        # are always fetched in full. Readers without cache support retain
        # their previous behavior (including fixture readers).
        reuse=getattr(reader,"reuse_versioned_pages",None)
        if callable(reuse):
            reuse(validate(memory),always_fresh=(point_id,source_id))
        replacement=prepare(reader,**methods,current_point=point_id,current_scene=source_id)
        fresh=replacement["packet"]["story"]["packet"]["current_scene"]
        if fresh["id"]!=source_id or _scene_order(fresh)!=source_scene:
            raise ArchiveError("New Notion scene differs from prepared SQL boundary")
        _save(data,replacement)
        memory=replacement;current=fresh
    if _scene_order(current)!=source_scene:
        raise ArchiveError("Private Notion cache is not at the prepared scene boundary")
    # Keep the player's words first. Only the exact visible reports supplied
    # by the prepared scene are eligible as additional search cues.
    story=memory["packet"]["story"]["packet"]
    reports=[e.get("report","") for e in events if isinstance(e,dict)]
    cues=[player_input[:1000],*[r[:160] for r in reports if isinstance(r,str) and r.strip()][:4]]
    # A short reply ("Да", silence, a gesture) still needs context. The
    # current cast and threads are director-side search cues, never player
    # knowledge or additional facts in the scene.
    cues.append(" ".join(p["title"] for p in [*story["participants"],*story["threads"]])[:300])
    query="\n".join(cues)[:2000]
    from core.archive import ArchivePending
    status="ready"
    try:
        archive=recall_archive(data,reader,query,limit=8,max_new=max_new)
    except (ArchivePending,TimeoutError):
        # Optional historical recall should not block an already prepared
        # scene on temporary network failure. Only use the exact same anchor.
        saved=_archive_read(data)
        anchor={"id":current["id"],"hash":current["source_hash"],"before":source_scene}
        if saved and saved.get("anchor")==anchor:
            archive=recall_archive(data,reader,query,limit=8,max_new=0)
            status="cached_offline"
        else:
            archive={"indexed_scene_count":0,"cached_body_count":0,"fetched_count":0,"excerpts":[]}
            status="temporarily_unavailable"
    return {"scope":"private_director","model_export_allowed":False,"status":status,
        "boundary":{"id":current["id"],"order":source_scene,"source_hash":current["source_hash"]},
        "query_hash":digest(query),"indexed_scene_count":archive["indexed_scene_count"],
        "cached_body_count":archive["cached_body_count"],"fetched_count":archive["fetched_count"],
        "excerpts":archive["excerpts"]}
