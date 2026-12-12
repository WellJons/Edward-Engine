"""Astra-generated ordinary local NPCs, retained in the native roster.

Generated local history is not source canon. No separate generation or
independent-review claim. The immutable migrated source remains untouched.
"""
import copy
from core.turns import digest
from integrations.adventure_npc_debut import validate_profile,apply_debut
from integrations.adventure_talemate_scene import _entry
from integrations.canon_migration_perception import local_known_name_policy,_contains_identity

MAX_LOCAL_CAST=12

def cast_profile(value,location):
    """Reuse the established native biography contract."""
    if not isinstance(value,dict):return None
    keys={"name","role_summary","goal","traits","formative_memories","secret","wound","public_label","comprehension"}
    if set(value)!=keys:return None
    label=value["public_label"]
    if not isinstance(label,str) or not 1<=len(label.strip())<=120 or label!=label.strip():return None
    if value["comprehension"] not in ("direct","translation_required","unknown"):return None
    try:
        profile=validate_profile({k:value[k] for k in keys-{"public_label","comprehension"}}|{
            "location_id":location,"tier":"hot","relationships":{},"faction":""})
    except (TypeError,ValueError):return None
    identity={"native_name":profile["name"],"source_name":profile["name"]}
    if _contains_identity(label,identity):return None
    return {"profile":profile,"public_label":label,"comprehension":value["comprehension"]}

def cast_policy(original,cast,revealed=()):
    """Extend encounter dispositions without mutating the source binding."""
    result=copy.deepcopy(original)
    if not isinstance(cast,list) or len(cast)>MAX_LOCAL_CAST:raise ValueError("Invalid generated local cast")
    if not cast:return local_known_name_policy(result,revealed)
    actors=result["review"]["packet"]["actors"]
    names={a[k].casefold() for a in actors+result["hidden"] for k in ("native_name","source_name") if k in a}
    labels={a["public_label"].casefold() for a in actors}
    for row in cast:
        p=row["profile"]
        normalized=cast_profile({k:p[k] for k in ("name","role_summary","goal","traits","formative_memories","secret","wound")}|
            {"public_label":row["public_label"],"comprehension":row["comprehension"]},p["location_id"])
        if normalized is None or any(row[k]!=normalized[k] for k in normalized):
            raise ValueError("Invalid generated biography")
        if p["name"].casefold() in names or row["public_label"].casefold() in labels:
            raise ValueError("Generated actor collides with existing encounter")
        actor={"actor":"generated-"+digest(p["name"])[:24],"native_name":p["name"],"source_name":p["name"],
            "public_label":row["public_label"],"name_known":False,"access":"same_room",
            "comprehension":row["comprehension"],"speech_mode":"spoken","translation_sources":[]}
        actors.append(actor)
        result["hidden"].append(actor.copy())
        names.add(p["name"].casefold());labels.add(row["public_label"].casefold())
    return local_known_name_policy(result,revealed)

def validate_cast_extension(old,new,world,original):
    if not isinstance(old,list) or not isinstance(new,list) or new[:len(old)]!=old:
        raise ValueError("Generated cast history cannot be rewritten")
    cast_policy(original,new)
    log={e["id"]:e for e in world["narrative_log"]}
    for row in new:
        p=row["profile"]
        current=world["npcs"].get(p["name"])
        if not current or current["location_id"]!=p["location_id"]:
            raise ValueError("Generated actor absent from native roster")
        if row not in old:
            source=log.get(row["source_id"])
            if not source or source["kind"] not in ("scene_resolution","npc_resolution") or digest(_entry(source))!=row["source_hash"]:
                raise ValueError("Generated actor lacks actual causal source")
    return new

def install_cast(sim,value,after_id,original):
    """One optional native debut tied to the just-resolved scene event."""
    w=sim.ledger
    old=getattr(sim,"_edward_generated_cast",[])
    if value is None or len(old)>=MAX_LOCAL_CAST:return None
    row=cast_profile(value,w.player_location_id)
    if row is None:return None
    name=row["profile"]["name"]
    if name.casefold() in {n.casefold() for n in [w.player_name,*w.all_npcs()]}:return None
    source=next((e for e in reversed(w.get_narrative_log()) if e["id"]>after_id
        and e["kind"]=="scene_resolution" and e["location_id"]==w.player_location_id),None)
    if source is None:return None
    row|={"source_id":source["id"],"source_hash":digest(_entry(source))}
    try:policy=cast_policy(original,old+[row],getattr(sim,"_edward_revealed_names",[]))
    except ValueError:return None
    apply_debut(sim,source_id=row["source_id"],source_hash=row["source_hash"],profile=row["profile"],
        reviewer="Astra shared local director; generated, not independently reviewed",scope="synthetic",shared_local=True)
    sim._edward_generated_cast=old+[row]
    inbox=sim._edward_reviewed_observations
    inbox.policy=policy
    inbox._names.add(name)
    inbox._locations[name]=w.player_location_id
    return name
