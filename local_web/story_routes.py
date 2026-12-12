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
    if model_profile(w)["mode"]!="astra_shared_synthetic":return []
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
