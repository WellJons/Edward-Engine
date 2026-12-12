"""Local authored encounter data for synthetic story play.

No new combat simulator. The existing Exchange adapter and native profile,
choice, stock and injury bindings determine all consequences. Only complete
explicit commands authored for the actual player, target and location match.
"""
from dataclasses import dataclass
from integrations.adventure_story_combat import (
    Contact,DefenseOption,Exchange,InjuryEffect,defense_options,resolve_authored_exchange,
    resolve_training,training_intent,_normalized)


@dataclass(frozen=True)
class Encounter:
    actor: str
    target: str
    location: str
    actions: tuple[str,...]
    exchange: Exchange
    witnesses: tuple[str,...]=()


def _text(x,n=256):
    return isinstance(x,str) and bool(x.strip()) and len(x)<=n and x==x.strip()


def _contact(row):
    if row is None:return None
    if not isinstance(row,dict) or not {"result","visible"}<=set(row) or set(row)-{"result","visible","injury"}:
        raise ValueError("Invalid authored contact")
    injury=row.get("injury")
    if injury is not None:
        if not isinstance(injury,dict) or not {"description"}<=set(injury) or set(injury)-{
                "description","blocks","prevents_movement","min_recovery_minutes"}:
            raise ValueError("Invalid authored injury")
        injury=InjuryEffect(**(injury|{"blocks":tuple(injury.get("blocks",[]))}))
        if (not _text(injury.description,4000) or any(not _text(b) for b in injury.blocks)
            or len(set(injury.blocks))!=len(injury.blocks) or type(injury.prevents_movement) is not bool
            or (injury.min_recovery_minutes is not None and (type(injury.min_recovery_minutes) is not int
                or not 1<=injury.min_recovery_minutes<=525600))):
            raise ValueError("Invalid authored injury fields")
    if not _text(row["visible"],4000):raise ValueError("Expected visible contact description")
    return Contact(row["result"],row["visible"],injury)


def decode_catalog(data):
    """Decode trusted local JSON, not user prose or an Astra-generated rule."""
    if (not isinstance(data,dict) or set(data)!={"scope","encounters"}
        or data["scope"]!="synthetic" or not isinstance(data["encounters"],list)
        or len(data["encounters"])>64):
        raise ValueError("Expected bounded synthetic encounter catalog")
    result=[];seen=set()
    for row in data["encounters"]:
        if (not isinstance(row,dict) or not {"actor","target","location","actions","exchange"}<=set(row)
            or set(row)-{"actor","target","location","actions","exchange","witnesses"}
            or any(not _text(row[k]) for k in ("actor","target","location"))
            or row["actor"]==row["target"] or not isinstance(row["actions"],list)
            or not 1<=len(row["actions"])<=16
            or any(not _text(a,240) or any(c in a for c in "\r\n?!") or training_intent(a) is not None for a in row["actions"])):
            raise ValueError("Expected explicit non-training encounter commands")
        witnesses=row.get("witnesses",[])
        if (not isinstance(witnesses,list) or len(witnesses)>16
            or any(not _text(w) for w in witnesses) or len(set(witnesses))!=len(witnesses)):
            raise ValueError("Invalid authored witnesses")
        x=row["exchange"]
        required={"attack","defense","source","attack_source","defense_source","cue_kind","cue","defended"}
        if (not isinstance(x,dict) or not required<=set(x) or set(x)-required-{
                "exhausted","exhausted_reason","declined","alternatives"}
            or any(not _text(x[k],4000 if k=="cue" else 256) for k in required-{"defended"})):
            raise ValueError("Expected exact authored encounter law")
        alternatives=x.get("alternatives",[])
        if not isinstance(alternatives,list) or len(alternatives)>19:raise ValueError("Invalid alternatives")
        options=[]
        for option in alternatives:
            if not isinstance(option,dict) or set(option)!={"ability","source","contact"}:
                raise ValueError("Invalid defense option")
            options.append(DefenseOption(option["ability"],option["source"],_contact(option["contact"])))
        exchange=Exchange(**({k:v for k,v in x.items() if k not in ("defended","exhausted","declined","alternatives")}
            |{k:_contact(x.get(k)) for k in ("defended","exhausted","declined")}
            |{"alternatives":tuple(options)}))
        defense_options(exchange)
        commands=tuple(_normalized(a) for a in row["actions"])
        for command in commands:
            key=(row["actor"],row["location"],command)
            if key in seen:raise ValueError("Ambiguous authored encounter command")
            seen.add(key)
        result.append(Encounter(row["actor"],row["target"],row["location"],commands,exchange,tuple(witnesses)))
    return tuple(result)


def select_encounter(catalog,*,actor,location,action):
    if not isinstance(action,str) or len(action)>240 or any(c in action for c in "\r\n?!"):
        return None
    command=_normalized(action)
    return next((e for e in catalog if e.actor==actor and e.location==location and command in e.actions),None)


def resolve_player_exchange(session,action,*,catalog=()):
    """Existing practice remains compatible; other encounters are data-driven."""
    result=resolve_training(session,action)
    if result is not None:return result
    w=session[0].ledger
    match=select_encounter(catalog,actor=w.player_name,location=w.player_location_id,action=action)
    if match is None:return None
    return resolve_authored_exchange(session,actor=match.actor,target=match.target,action=action,
        exchange=match.exchange,witnesses=match.witnesses)
