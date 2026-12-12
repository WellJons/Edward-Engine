"""Explicit player-selected local travel over the existing native route table.

No natural-language intent guessing, new map edges, teleport, second clock,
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

def resolve(base,action):
    target=requested_destination(action)
    if target is None:return None
    match=[r for r in choices(base) if r["id"]==target]
    if len(match)!=1:raise ValueError("Этот путь сейчас недоступен")
    return match[0]


def scene_reference(pair,turn,reference):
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
    result["reviewer"]="synthetic structural projection"
    result["scene"].update(title="Текущая сцена",place=node["name"],
        date=native["clock_formatted"])
    from integrations.adventure_story_combat import pending_counter,RESPONSE_HINT
    if pending_counter(w):
        result["scene"].update(description=RESPONSE_HINT,mood="danger")
    # Do not publish the world node description: it may be omniscient.
    # Keep the actual native viewer identity in the saved reference.
    result["hero"]["inventory"]=list(native["player_inventory"])
    result["places"]=[{"id":origin,"name":node["name"],"description":None,"kind":"other"}]
    for route in choices(pair):
        result["places"].append({"id":route["id"],"name":route["name"],"description":None,"kind":"other"})
        result["routes"].append({"from":origin,"to":route["id"],"label":str(route["minutes"])+" мин"})
    # Preserve the existing publication schema, never publish a raw ledger.
    validate_world(result)
    return result
