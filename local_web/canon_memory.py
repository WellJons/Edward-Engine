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
    return list(result.values())

def prepare(reader,*,runbook,protocol,v5,narrative_package,current_point,current_scene,predecessors=3):
    methods=[uuid_id(x) for x in (runbook,protocol,v5,narrative_package)]
    if len(set(methods+[uuid_id(current_point),uuid_id(current_scene)]))!=6:
        raise ArchiveError("Distinct methodological and scene pages required")
    # Order matters: the project protocol precedes the narrative sources.
    methodology=[reader.read_page(ident) for ident in methods]
    story=reader.read_story_context(current_point_id=current_point,
        current_scene_id=current_scene,predecessor_limit=predecessors)
    scene=story["packet"]["current_scene"]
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

def refresh(data,reader,**kwargs):
    path=_path(data)
    # Fetch and serialize everything before replacing the previous snapshot.
    memory=prepare(reader,**kwargs)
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
