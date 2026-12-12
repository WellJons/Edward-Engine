"""A small authored synthetic combat exercise on the existing physical engine.

This is not a new combat system or an Edward canon power. The explicit test
action invokes a native paid attempt, a trained visible-cue reflex and the
authored contact rule before the existing GM writes the result. Normal prose
actions are unchanged. No extra inference or arbitrary model-written damage.
"""
from core.turns import digest

ACTION="Тренировка: Импульс → Mera"
ATTACK="Учебный импульс"
DEFENSE="Учебный барьер"
SOURCE="fixture:visible-training-exchange"
REFLEX="integration-test-training-ward"


def extend_profiles(profiles,player):
    profiles[player]["abilities"][ATTACK]={"status":"established","source":SOURCE,
        "limits":"Безопасный видимый учебный магический импульс, только в тренировке с Mera.",
        "cost":{"mana":2}}
    profiles["Mera"]={"holder":"body:mera","abilities":{
        DEFENSE:{"status":"established","source":SOURCE,
            "limits":"Короткий учебный барьер против видимого учебного импульса.",
            "cost":{"mana":1}}},
        "reflexes":{REFLEX:{"cue_kind":"training_pulse","ability":DEFENSE,"source":SOURCE}}}
    return profiles


def seed_resources(resources):
    resources.ledger.deposit("body:player","mana",6)
    resources.ledger.deposit("body:mera","mana",3)


def resolve_training(session,action):
    if action.strip().casefold()!=ACTION.casefold():
        return None
    from integrations.adventure_physical import InteractionRule,deceased
    sim,_,routes,_,_=session
    w=sim.ledger;bound=routes.physical
    player=w.player_name
    # Only the expressly authored test exercise. Existing saves without
    # these abilities are not silently upgraded or given new powers.
    known=bound._profiles.get(player,{}).get("abilities",{}).get(ATTACK,{})
    guard=bound._profiles.get("Mera",{}).get("abilities",{}).get(DEFENSE,{})
    if known.get("source")!=SOURCE or guard.get("source")!=SOURCE:
        return {"result":"unavailable","visible":"Эта учебная техника пока не установлена в данном сохранении."}
    npc=w.get_npc("Mera")
    if (npc is None or npc.location_id!=w.player_location_id or npc.tier.value!="hot"
        or deceased(w,"Mera") or deceased(w,player)):
        return {"result":"unavailable","visible":"Учебная дуэль здесь сейчас недоступна: Мера не участвует."}
    if bound.eligibility(player,ATTACK,"player")["status"]!="eligible":
        return {"result":"unavailable","visible":"На учебный импульс сейчас не хватает сил. Заклинание не было выпущено."}
    if bound.eligibility("Mera",DEFENSE,"world")["status"]!="eligible":
        return {"result":"unavailable","visible":"Учебный барьер сейчас недоступен. Без него эта безопасная тренировка не начинается."}
    # IDs derive from the existing human action count and actual clock.
    suffix=digest({"actor":player,"action":action,"minute":w.clock_minutes,
                   "step":sim.player_steps_completed})[:20]
    ident="integration-test-pulse-"+suffix
    reaction_id="integration-test-ward-"+suffix
    bound.authorize_player(id=ident,ability=ATTACK,target="Mera",action=action)
    bound.attempt(id=ident,actor=player,ability=ATTACK,target="Mera",controller="player",
                  action=action,evidence=SOURCE)
    response=bound.react_to_perceived_cue(incoming=ident,id=reaction_id,actor="Mera",
        cue_kind="training_pulse",cue="Видимый учебный импульс направлен прямо к барьеру.",
        perceived=True,evidence=SOURCE)
    if response is None:
        raise RuntimeError("Authored training reflex failed; discard speculative turn")
    law=InteractionRule("integration-test-training-law",player,ATTACK,"Mera",DEFENSE,
                        ("training_cue",),"blocked",SOURCE)
    outcome=bound.resolve_interaction(ident,rules=[law],
        facts={"training_cue":SOURCE},evidence=SOURCE)
    if outcome is None:
        raise RuntimeError("Authored training contact rule failed")
    bound.publish_recognized_outcome(sim,incoming=ident,viewer=player,evidence=SOURCE,scope="synthetic")
    bound.publish_recognized_outcome(sim,incoming=ident,viewer="Mera",evidence=SOURCE,scope="synthetic")
    return {"result":outcome.result,
            "visible":"Учебный магический импульс Эда столкнулся с барьером Меры и был остановлен. Никто не получил ранения.",
            "player_mana":bound.resources.ledger.stock("body:player","mana")}
