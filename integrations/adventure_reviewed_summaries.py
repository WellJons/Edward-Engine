"""Reviewed native Talemate audience summary layers over immutable sources.

Original summary_inputs, source perspectives, coverage and history selection
own the audience graph. This adapter does not generate facts or grant access.
Only the already reviewed viewer history is eligible in this synthetic path.
"""
from core.turns import digest
from integrations.adventure_talemate_scene import source_entries,first_source_id
from integrations.adventure_narrative_context import checked_context

MAX_LAYERS=2
MAX_RECORDS=64
MAX_TEXT=6000

def _range(context,first,last):
    prior=checked_context(context)["prior"]
    if (type(first) is not int or type(last) is not int
        or not 1<=first<=last<=len(prior) or last-first>=256):
        raise ValueError("Invalid completed summary span")
    turns=prior[first-1:last]
    if [t["packet"]["revision"] for t in turns]!=list(range(first,last+1)):
        raise ValueError("Summary source revision gap")
    return turns

def evidence(context,first,last):
    turns=_range(context,first,last)
    return {"scope":"synthetic","viewer":turns[0]["packet"]["viewer"],
        "run_id":turns[0]["packet"]["run_id"],"first":first,"last":last,
        "turns":turns,"source_hash":digest(turns)}

def reviewed(context,first,last,*,text,reviewer,reason,attest,children=()):
    if attest is not True:raise ValueError("Explicit semantic review required")
    e=evidence(context,first,last)
    p={k:e[k] for k in ("scope","viewer","run_id","first","last","source_hash")}
    p.update(text=text,reviewer=reviewer,reason=reason,children=list(children),level=int(bool(children)))
    result={"packet":p,"hash":digest(p)}
    _record(context,result)
    return result

def _record(context,record):
    if (not isinstance(record,dict) or set(record)!={"packet","hash"}
        or digest(record["packet"])!=record["hash"]):
        raise ValueError("Changed reviewed summary")
    p=record["packet"]
    if (set(p)!={"scope","viewer","run_id","first","last","source_hash","text","reviewer","reason","children","level"}
        or type(p["level"]) is not int or not 0<=p["level"]<MAX_LAYERS
        or not isinstance(p["children"],list) or bool(p["children"])!=bool(p["level"])
        or len(p["children"])>MAX_RECORDS or len(set(p["children"]))!=len(p["children"])
        or not isinstance(p["text"],str) or not p["text"].strip() or len(p["text"])>MAX_TEXT
        or not isinstance(p["reviewer"],str) or not 1<=len(p["reviewer"].strip())<=256
        or not isinstance(p["reason"],str) or not 15<=len(p["reason"].strip())<=2000):
        raise ValueError("Invalid reviewed summary record")
    e=evidence(context,p["first"],p["last"])
    if any(p[k]!=e[k] for k in ("scope","viewer","run_id","source_hash")):
        raise ValueError("Summary source or audience changed")
    if len(p["text"])>=sum(len(x["text"]) for t in e["turns"] for x in
            source_entries(t["packet"])):
        raise ValueError("Summary is not a reduction of source text")
    return p

def validate(context,records):
    if not isinstance(records,list) or len(records)>MAX_RECORDS:raise ValueError("Too many reviewed summary records")
    by_hash={};last={0:0,1:0}
    for record in records:
        p=_record(context,record)
        if record["hash"] in by_hash or p["first"]<=last[p["level"]]:
            raise ValueError("Duplicate or overlapping summary span")
        if p["level"]:
            if any(h not in by_hash for h in p["children"]):raise ValueError("Missing summary dependency")
            children=[by_hash[h] for h in p["children"]]
            if (len(children)<2 or any(x["level"]!=p["level"]-1 for x in children)
                or children[0]["first"]!=p["first"] or children[-1]["last"]!=p["last"]
                or any(a["last"]+1!=b["first"] for a,b in zip(children,children[1:]))
                or len(p["text"])>=sum(len(x["text"]) for x in children)):
                raise ValueError("Invalid layered summary coverage")
        last[p["level"]]=p["last"];by_hash[record["hash"]]=p
    return by_hash

def mount(context,scene,records):
    """Mount only reviewed text with native per-audience dependency graph."""
    from talemate.knowledge.summaries import summary_inputs,summary_coverage
    from talemate.knowledge.perspectives import (
        PerspectiveReadContext,source_reference,select_character_view,set_source_perspectives,view_staleness)
    known=validate(context,records)
    if scene.archived_history or scene.layered_history:raise ValueError("Expected unmodified native history")
    if not records:return {}
    viewer=checked_context(context)["turn"]["packet"]["viewer"]
    if set(scene.character_data)!={viewer}:raise ValueError("Expected viewer-only summary archive")
    turns=checked_context(context)["prior"]
    positions={}
    for i,m in enumerate(scene.history):
        marker=(m.meta or {}).get("edward_source")
        if marker:positions[marker["entry_id"]]=i
    def start_of(revision):
        pos=positions[first_source_id(turns[revision-1]["packet"])]
        if pos and scene.history[pos-1].typ=="time":
            return pos-1
        return pos
    native={}
    for record in records:
        h=record["hash"];p=known[h];layer=p["level"]
        if layer==0:
            start=start_of(p["first"])
            end=positions[turns[p["last"]-1]["packet"]["consequences"][-1]["id"]]
            target=scene.archived_history
        else:
            children=[native[x] for x in p["children"]]
            start,end=children[0]["index"],children[-1]["index"]
            if end-start+1!=len(children):raise ValueError("Noncontiguous native summary children")
            if not scene.layered_history:scene.layered_history=[[]]
            target=scene.layered_history[0]
        identity="edward-reviewed-"+h
        item={"id":identity,"text":p["text"],"start":start,"end":end,
              "ts":turns[p["last"]-1]["packet"]["minute"]*60,
              "ts_start":turns[p["first"]-1]["packet"]["minute"]*60,
              "ts_end":turns[p["last"]-1]["packet"]["minute"]*60}
        target.append(item)
        inputs=summary_inputs(scene,item,layer)
        if set(inputs)!={viewer} or inputs[viewer].status!="ready":
            raise ValueError("Native summary inputs not ready for exact viewer")
        set_source_perspectives(scene,"summary",identity,[{"audience":[viewer],"status":"ready",
            "text":p["text"],"sources":inputs[viewer].sources}],layer=layer)
        read=PerspectiveReadContext(scene)
        ref=source_reference(scene,"summary",identity,layer=layer,read=read)
        view=select_character_view(scene,ref,viewer,read=read)
        if view.status!="ready" or view.text!=p["text"] or view_staleness(scene,ref,viewer,read=read) is not None:
            raise ValueError("Native summary view is stale or unavailable")
        covered=summary_coverage(view.source,viewer,read=read,cache={})
        expected={scene.history[i].id for i in range(
            start_of(p["first"]),
            positions[turns[p["last"]-1]["packet"]["consequences"][-1]["id"]]+1)}
        # Every actual reviewed event must be covered. Native elapsed-time
        # records may also be present; no external source is permitted.
        event_ids={scene.history[i].id for i in positions.values()}&expected
        if not event_ids<=covered or not covered<=expected:
            raise ValueError("Native summary lost or gained source events")
        native[h]={"identity":identity,"index":len(target)-1,"layer":layer,"covered":covered}
    return native
