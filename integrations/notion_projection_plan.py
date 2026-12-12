"""Build the existing Notion publication plan from one resolved scene.

The director supplies explicit relations, factual deltas and replacement
summaries as part of its existing output. Old values and the predecessor
come from the private Notion cache, not from a model's memory. This is
a local transformation, not a second model call.
"""
from core.archive import ArchiveError, make_envelope
from integrations.notion_stage import uuid_id
from integrations.notion_canon_reconcile import CARD_FIELDS, card_plan
from local_web import canon_memory


def prepare_projection(memory,committed,authored):
    pages={p["id"]:p for p in canon_memory.validate(memory)}
    current=memory["packet"]["story"]["packet"]["current_scene"]
    if (committed.get("previous_source")!=current["id"]
        or committed.get("previous_scene")!=canon_memory._scene_order(current)):
        raise ArchiveError("Notion cache belongs to another scene")
    if not isinstance(authored,dict) or set(authored)!={"title","world_date","location","relations","deltas","card_changes"}:
        raise ArchiveError("Expected complete authored scene publication fields")
    relations=authored["relations"]
    if not isinstance(relations,dict) or set(relations)!={"actors","places","threads","predecessors","arcs"}:
        raise ArchiveError("Expected authored relation groups")
    normalized={}
    for group,values in relations.items():
        if not isinstance(values,list):
            raise ArchiveError("Expected explicit relation identities")
        ids=[uuid_id(i) for i in values]
        if len(set(ids))!=len(ids) or any(i not in pages for i in ids):
            raise ArchiveError("Relation must resolve to a cached source page")
        if group=="predecessors":
            for ident in ids:
                if ident!=current["id"]:
                    canon_memory._historical_scene(memory,ident)
            ids=list(dict.fromkeys([current["id"],*ids]))
        normalized[group]=ids
    metadata={k:authored[k] for k in ("title","world_date","location","deltas")}
    metadata["relations"]=normalized
    if not isinstance(authored["card_changes"],list):
        raise ArchiveError("Expected explicit changed card summaries")
    updates=[]
    for change in authored["card_changes"]:
        if not isinstance(change,dict) or set(change)!={"group","page","fields"}:
            raise ArchiveError("Invalid authored card change")
        group=change["group"]
        ident=uuid_id(change["page"])
        fields=change["fields"]
        if (group not in CARD_FIELDS or ident not in normalized[group]
            or not isinstance(fields,dict) or not fields):
            raise ArchiveError("Changed card must belong to the scene")
        old=pages[ident]["properties"]
        values={}
        for name,after in fields.items():
            if name not in CARD_FIELDS[group] or name not in old:
                raise ArchiveError("Unknown existing card field")
            before=old[name]
            if not isinstance(before,str) or not isinstance(after,str):
                raise ArchiveError("Expected exact text values")
            if before!=after:values[name]={"before":before,"after":after}
        if values:updates.append({"group":group,"page":ident,"fields":values})
    envelope=make_envelope(committed|metadata)
    return metadata,card_plan(envelope,updates)
