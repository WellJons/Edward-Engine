"""Authored synthetic magic practice using the original physical engine.

The exercises deliberately establish harmless contact rules and distinct
trained reactions. They are NOT general combat laws or Edward canon.
Recognize only complete, explicit supported player actions; ordinary prose
goes through the existing GM. No extra inference or parallel resource store.
"""
from core.turns import digest

ACTION="Тренировка: Импульс → Mera"
DODGE_ACTION="Тренировка: Импульс → Tarin"
ATTACK="Учебный импульс"
DEFENSE="Учебный барьер"
DODGE="Учебное уклонение"
SOURCE="fixture:visible-training-exchange"
REFLEX="integration-test-training-ward"
DODGE_REFLEX="integration-test-training-dodge"

def training_target(action):
    if not isinstance(action,str):
        return None
    # Deliberately narrow natural phrasing: neither a question, conditional
    # suggestion, negation, quotation nor another person's action is consent.
    normalized=" ".join(action.strip().casefold().split()).removesuffix(".")
    for target,phrases in (
        ("Mera",(ACTION,"Эд направляет учебный импульс в Меру",
                 "Направляю учебный импульс в Меру")),
        ("Tarin",(DODGE_ACTION,"Эд направляет учебный импульс в Тарина",
                  "Направляю учебный импульс в Тарина")),
    ):
        if normalized in {p.casefold() for p in phrases}:
            return target
    return None

def extend_profiles(profiles,player):
    profiles[player]["abilities"][ATTACK]={"status":"established","source":SOURCE,
        "limits":"Безопасный видимый учебный магический импульс, только в тренировке с Mera или Tarin.",
        "cost":{"mana":2}}
    profiles["Mera"]={"holder":"body:mera","abilities":{
        DEFENSE:{"status":"established","source":SOURCE,
            "limits":"Короткий учебный барьер против видимого учебного импульса.",
            "cost":{"mana":1}}},
        "reflexes":{REFLEX:{"cue_kind":"training_pulse","ability":DEFENSE,"source":SOURCE}}}
    profiles["Tarin"]["abilities"][DODGE]={"status":"established","source":SOURCE,
        "limits":"Отработанный уход с линии видимого учебного импульса.",
        "cost":{"stamina":1}}
    profiles["Tarin"]["reflexes"]={DODGE_REFLEX:{"cue_kind":"training_pulse","ability":DODGE,"source":SOURCE}}
    return profiles


def seed_resources(resources):
    resources.ledger.deposit("body:player","mana",6)
    resources.ledger.deposit("body:mera","mana",3)
    resources.ledger.deposit("body:tarin","stamina",1)


def resolve_training(session,action):
    target=training_target(action)
    if target is None:
        return None
    from integrations.adventure_physical import InteractionRule,deceased
    sim,_,routes,_,_=session
    w=sim.ledger;bound=routes.physical
    player=w.player_name
    defense=DEFENSE if target=="Mera" else DODGE
    known=bound._profiles.get(player,{}).get("abilities",{}).get(ATTACK,{})
    guard=bound._profiles.get(target,{}).get("abilities",{}).get(defense,{})
    if known.get("source")!=SOURCE or guard.get("source")!=SOURCE:
        return {"result":"unavailable","visible":"Эта учебная техника пока не установлена в данном сохранении."}
    npc=w.get_npc(target)
    if (npc is None or npc.location_id!=w.player_location_id or npc.tier.value!="hot"
        or deceased(w,target) or deceased(w,player)):
        return {"result":"unavailable","visible":"Выбранный участник учебной дуэли сейчас недоступен."}
    if bound.eligibility(player,ATTACK,"player")["status"]!="eligible":
        return {"result":"unavailable","visible":"Эд не смог выпустить учебный импульс: техника сейчас недоступна."}
    can_defend=bound.eligibility(target,defense,"world")["status"]=="eligible"
    # This is an authored practice, not an NPC's inferred decision or a
    # universal rule that failure to defend guarantees a hit. For Mera
    # a ward is required; Tarin's harmless pulse may make contact if the
    # practiced dodge is unavailable due specifically to spent stamina.
    if not can_defend:
        status=bound.eligibility(target,defense,"world")
        if target!="Tarin" or status.get("reason")!="insufficient_resources":
            return {"result":"unavailable","visible":"Защитная техника сейчас недоступна. Тренировка не началась."}
    suffix=digest({"actor":player,"action":action,"minute":w.clock_minutes,
                   "step":sim.player_steps_completed})[:20]
    ident="integration-test-pulse-"+suffix
    reaction_id="integration-test-ward-"+suffix
    bound.authorize_player(id=ident,ability=ATTACK,target=target,action=action)
    bound.attempt(id=ident,actor=player,ability=ATTACK,target=target,controller="player",
                  action=action,evidence=SOURCE)
    cue="Видимый безвредный учебный импульс направлен к партнёру."
    if can_defend:
        response=bound.react_to_perceived_cue(incoming=ident,id=reaction_id,actor=target,
            cue_kind="training_pulse",cue=cue,perceived=True,evidence=SOURCE)
        if response is None:
            raise RuntimeError("Authored training reflex failed; discard speculative turn")
        result="blocked" if target=="Mera" else "avoided"
        visible=("Учебный магический импульс Эда столкнулся с барьером Меры и был остановлен. Никто не получил ранения."
                 if target=="Mera" else "Тарин ушёл с линии учебного импульса. Заклинание прошло мимо.")
    else:
        response=bound.respond(incoming=ident,id=reaction_id,actor=target,
            ability=None,controller="world",action="Учебное уклонение недоступно: выносливость исчерпана.",
            cue=cue,evidence=SOURCE)
        result="contact"
        visible="Тарин не смог повторить учебное уклонение. Безвредный импульс коснулся его одежды и рассеялся. Ранения нет."
    law=InteractionRule("integration-test-training-"+result,player,ATTACK,target,response.ability,
                        ("training_cue",),"blocked" if result=="blocked" else result,SOURCE)
    outcome=bound.resolve_interaction(ident,rules=[law],
        facts={"training_cue":SOURCE},evidence=SOURCE)
    if outcome is None:
        raise RuntimeError("Authored training contact rule failed")
    bound.publish_recognized_outcome(sim,incoming=ident,viewer=player,evidence=SOURCE,scope="synthetic")
    bound.publish_recognized_outcome(sim,incoming=ident,viewer=target,evidence=SOURCE,scope="synthetic")
    return {"result":outcome.result,"visible":visible,"target":target,
            "player_mana":bound.resources.ledger.stock("body:player","mana")}
