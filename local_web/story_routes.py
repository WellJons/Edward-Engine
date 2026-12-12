"""Explicit player-selected local travel over the existing native route table.

Exact natural-language route labels only; no intent guessing, new map edges, teleport, second clock,
or hidden route disclosure. Only the current settled synthetic scene.
"""
from integrations.adventure_turn_review import _native_ledger,model_profile

PREFIX="Перейти: "

def requested_destination(text):
    if not isinstance(text,str) or not text.casefold().startswith(PREFIX.casefold()):
        return None
    target=text[len(PREFIX):].strip()
    if not target or len(target)>160 or "\n" in target or "\r" in target:
        raise ValueError("Выберите один известный маршрут")
    return target

def choices(base):
    if base is None:return []
    w=base["packet"]["world"]["packet"]
    from integrations.adventure_story_combat import pending_counter
    if model_profile(w)["mode"]!="astra_shared_synthetic" or pending_counter(w):return []
    native=_native_ledger(w)
    origin=native["player_location_id"]
    node=native["locations"].get(origin)
    if node is None:return []
    exits=set(node["exits"].values())
    result=[]
    for route in w["routes"]:
        target=route["destination"]
        if route["origin"]!=origin or not route["open"] or target not in exits:continue
        dest=native["locations"].get(target)
        if dest is None:continue
        result.append({"id":target,"name":dest["name"],"minutes":route["minutes"]})
    return sorted(result,key=lambda r:(r["name"],r["id"]))

def _normal_label(value):
    return " ".join(value.casefold().replace("ё","е").split())


def natural_destination(action):
    """Recognize only a complete voluntary departure sentence.

    The destination still has to match one exact actual route name or ID.
    No fuzzy matching, compound actions, questions, conditional intent,
    quoted speech, or arbitrary route creation.
    """
    import re
    if not isinstance(action,str) or len(action)>240 or any(x in action for x in ("\n","\r","?","!")):
        return None
    text=_normal_label(action.strip().removesuffix("."))
    match=re.fullmatch(
        r"(?:(?:эд|эдвард) (?:идет|направляется|отправляется|движется)|(?:я )?(?:иду|направляюсь|отправляюсь|двигаюсь)) (?:в|к|на|до) (.+)",text)
    if match is None:
        match=re.fullmatch(r"(?:i go|i head|go|head) to (.+)",text)
    if match is None:return None
    target=match.group(1).strip()
    if not target or len(target)>160:return None
    return target


def resolve(base,action):
    target=requested_destination(action)
    if target is not None:
        match=[r for r in choices(base) if r["id"]==target]
        if len(match)!=1:raise ValueError("Этот путь сейчас недоступен")
        return match[0]
    target=natural_destination(action)
    if target is None:return None
    match=[r for r in choices(base) if target in (_normal_label(r["id"]),_normal_label(r["name"]))]
    # A missing/ambiguous name is normal narrative input, not authorization.
    # The existing GM receives no route permit in that case.
    return match[0] if len(match)==1 else None


PHYSICAL_PROJECTION="synthetic structural projection v2"

def own_condition(packet):
    """Project only the current protagonist's established abilities and active
    mechanical restrictions. No raw resources, hidden causes or NPC profiles.
    """
    physical=packet.get("physical") or {}
    player=packet["player"]
    profile=physical.get("profiles",{}).get(player)
    if profile is None:return {"condition":None,"abilities":None}
    abilities=profile["abilities"]
    known=[name+(" (условное применение)" if a["status"]=="conditional" else "")
        for name,a in sorted(abilities.items())
        if a["status"] in ("established","conditional")]
    # The existing atlas is bounded; disclose omission instead of failing
    # a turn or silently labelling unknown techniques as unavailable.
    if len(known)>100:known=known[:99]+["Другие установленные способности не показаны."]
    if any(d["actor"]==player for d in physical.get("deaths",[])):
        condition="Гибель подтверждена."
    else:
        active=[i for i in physical.get("injuries",[]) if i["actor"]==player and i.get("recovered") is None]
        blocked=sorted({name for i in active for name in i["blocks"]
            if abilities.get(name,{}).get("status") in ("established","conditional")})
        parts=[]
        if any(i["prevents_movement"] for i in active):
            parts.append("Самостоятельное передвижение ограничено.")
        if blocked:
            names=", ".join(blocked)
            parts.append("Ограничены техники: "+(names if len(names)<=1800 else "несколько установленных техник")+".")
        if any(i.get("lost_parts") for i in active):
            parts.append("Сохраняются анатомические ограничения.")
        if active and not parts:parts.append("Есть активные физические последствия.")
        condition=" ".join(parts) if parts else "В движке нет активных зафиксированных физических ограничений."
    return {"condition":condition,"abilities":known}

def scene_reference(pair,turn,reference,*,version=1):
    """Minimal current-player projection, NOT a global atlas or NPC dossier.

    Only the settled location identity, native time, own carried objects,
    and its already described exit names are exposed. A roster entry alone
    does not establish that the hero knows someone's identity or motives.
    """
    from copy import deepcopy
    from local_web.world import validate_world
    w=pair["packet"]["world"]["packet"]
    native=_native_ledger(w)
    origin=native["player_location_id"]
    node=native["locations"][origin]
    result=deepcopy(reference)
    result["source"]="Текущий тестовый мир Concordia"
    if version not in (1,2):raise ValueError("Unknown story projection version")
    result["reviewer"]=PHYSICAL_PROJECTION if version==2 else "synthetic structural projection"
    result["scene"].update(title="Текущая сцена",place=node["name"],
        date=native["clock_formatted"])
    from integrations.adventure_story_combat import pending_counter,RESPONSE_HINT
    if pending_counter(w):
        result["scene"].update(description=RESPONSE_HINT,mood="danger")
    # Do not publish the world node description: it may be omniscient.
    # Keep the actual native viewer identity in the saved reference.
    result["hero"]["inventory"]=list(native["player_inventory"])
    if version==2:result["hero"].update(own_condition(w))
    result["places"]=[{"id":origin,"name":node["name"],"description":None,"kind":"other"}]
    for route in choices(pair):
        result["places"].append({"id":route["id"],"name":route["name"],"description":None,"kind":"other"})
        result["routes"].append({"from":origin,"to":route["id"],"label":str(route["minutes"])+" мин"})
    # Preserve the existing publication schema, never publish a raw ledger.
    validate_world(result)
    return result
