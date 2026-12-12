"""Authored synthetic magic practice using the original physical engine.

The exercises deliberately establish harmless contact rules and distinct
trained reactions. They are NOT general combat laws or Edward canon.
Recognize only complete, explicit supported player actions; ordinary prose
goes through the existing GM. No extra inference or parallel resource store.
"""
from core.turns import digest

ACTION="Тренировка: Импульс → Mera"
DODGE_ACTION="Тренировка: Импульс → Tarin"
FREE_ACTION="Эд направляет учебный импульс в Меру в свободном спарринге"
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
        ("Mera",(ACTION,FREE_ACTION,"Эд направляет учебный импульс в Меру",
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


# These are authored exercise data, not hardcoded branches of the resolver.
from dataclasses import dataclass,replace

@dataclass(frozen=True)
class InjuryEffect:
    description: str
    blocks: tuple[str,...] = ()
    prevents_movement: bool = False
    min_recovery_minutes: int | None = None

@dataclass(frozen=True)
class Contact:
    result: str
    visible: str
    injury: InjuryEffect | None = None

@dataclass(frozen=True)
class Exchange:
    attack: str
    defense: str
    source: str
    attack_source: str
    defense_source: str
    cue_kind: str
    cue: str
    defended: Contact
    exhausted: Contact | None = None
    exhausted_reason: str = "insufficient_resources"
    declined: Contact | None = None  # enables an actual native voluntary choice

TRAINING={
    "Mera":Exchange(ATTACK,DEFENSE,SOURCE,SOURCE,SOURCE,"training_pulse",
        "Видимый безвредный учебный импульс направлен к партнёру.",
        Contact("blocked","Учебный магический импульс Эда столкнулся с барьером Меры и был остановлен. Никто не получил ранения.")),
    "Tarin":Exchange(ATTACK,DODGE,SOURCE,SOURCE,SOURCE,"training_pulse",
        "Видимый безвредный учебный импульс направлен к партнёру.",
        Contact("avoided","Тарин ушёл с линии учебного импульса. Заклинание прошло мимо."),
        Contact("contact","Тарин не смог повторить учебное уклонение. Безвредный импульс коснулся его одежды и рассеялся. Ранения нет.")),
}

FREE_TRAINING=replace(TRAINING["Mera"],declined=Contact("contact",
    "Мера не стала поднимать барьер. Безвредный учебный импульс коснулся её одежды и рассеялся."))

def resolve_authored_exchange(session,*,actor,target,action,exchange):
    """Apply one authored, perceived, immediate exchange on a stopped fork.

    The caller supplies the actual chosen action (human or world controlled),
    known contact law and perceived cue. No free model text becomes a law.
    Reflex exchanges need no extra inference. An authored declined branch
    instead uses the original NPC choice once; no critic or rewriter. The same native ledger
    retains attempts, reactions, outcomes, injuries and witness receipts.
    Caller must discard the whole disposable fork on unexpected failure.
    """
    from integrations.adventure_physical import (InteractionRule,deceased,CONTACT_RESULTS,
        propose_npc_physical_attempt,execute_npc_physical_proposal)
    sim,_,routes,_,_=session
    w=sim.ledger;bound=routes.physical
    if not isinstance(exchange,Exchange):
        raise TypeError("Expected authored exchange")
    for contact in (exchange.defended,exchange.exhausted,exchange.declined):
        if contact is not None and (contact.result not in CONTACT_RESULTS or
            (contact.injury is not None and contact.result not in ("contact","partial_contact"))):
            raise ValueError("Invalid authored contact consequence")
    player=w.player_name
    controller="player" if actor==player else "world"
    known=bound._profiles.get(actor,{}).get("abilities",{}).get(exchange.attack,{})
    guard=bound._profiles.get(target,{}).get("abilities",{}).get(exchange.defense,{})
    if known.get("source")!=exchange.attack_source or guard.get("source")!=exchange.defense_source:
        return {"result":"unavailable","visible":"Необходимая техника пока не установлена в данном сохранении."}
    # This adapter only covers actual world-controlled trained defenders.
    # A conscious player defense must remain a separate explicit decision.
    npc=w.get_npc(target)
    if (actor==target or target==player or npc is None or npc.tier.value!="hot"
        or deceased(w,target) or deceased(w,actor)
        or (actor!=player and (w.get_npc(actor) is None or w.get_npc(actor).tier.value!="hot"))
        or npc.location_id!=routes._origin(actor)):
        return {"result":"unavailable","visible":"Участники столкновения сейчас не находятся в подходящей позиции."}
    if bound.eligibility(actor,exchange.attack,controller)["status"]!="eligible":
        return {"result":"unavailable","visible":"Не удалось применить технику: сейчас она недоступна."}
    status=bound.eligibility(target,exchange.defense,"world")
    can_defend=status["status"]=="eligible"
    contact=exchange.defended if can_defend else exchange.exhausted
    if contact is None or (not can_defend and status.get("reason")!=exchange.exhausted_reason):
        return {"result":"unavailable","visible":"Защитная техника сейчас недоступна. Это столкновение не началось."}
    if can_defend and exchange.declined is None and not any(r["cue_kind"]==exchange.cue_kind and r["ability"]==exchange.defense
        for r in bound._profiles[target].get("reflexes",{}).values()):
        return {"result":"unavailable","visible":"Для этого столкновения не установлена соответствующая защитная реакция."}
    suffix=digest({"actor":actor,"target":target,"action":action,"minute":w.clock_minutes,
                   "step":sim.player_steps_completed})[:20]
    ident="integration-test-pulse-"+suffix
    reaction_id="integration-test-ward-"+suffix
    if controller=="player":
        bound.authorize_player(id=ident,ability=exchange.attack,target=target,action=action)
    bound.attempt(id=ident,actor=actor,ability=exchange.attack,target=target,controller=controller,
                  action=action,evidence=exchange.source)
    if can_defend and exchange.declined is not None:
        proposal=propose_npc_physical_attempt(sim,id=reaction_id,actor=target,target=actor,
            allowed=[exchange.defense],scope="synthetic",reaction_to=ident,cue=exchange.cue)
        response=execute_npc_physical_proposal(bound,proposal,id=reaction_id,evidence=exchange.source)
        if response.ability is None:contact=exchange.declined
    elif can_defend:
        response=bound.react_to_perceived_cue(incoming=ident,id=reaction_id,actor=target,
            cue_kind=exchange.cue_kind,cue=exchange.cue,perceived=True,evidence=exchange.source)
        if response is None:
            raise RuntimeError("Authored reflex failed; discard speculative turn")
    else:
        response=bound.respond(incoming=ident,id=reaction_id,actor=target,
            ability=None,controller="world",action="Established defensive technique unavailable.",
            cue=exchange.cue,evidence=exchange.source)
    law=InteractionRule("integration-test-exchange-"+contact.result.replace("_","-"),
        actor,exchange.attack,target,response.ability,("perceived_cue",),contact.result,exchange.source)
    outcome=bound.resolve_interaction(ident,rules=[law],
        facts={"perceived_cue":exchange.source},evidence=exchange.source)
    if outcome is None:
        raise RuntimeError("Authored contact rule failed")
    # A wound is a separate authored consequence, never inferred from contact.
    if contact.injury is not None:
        i=contact.injury
        bound.record_injury(id="integration-test-wound-"+suffix,attempt=ident,
            description=i.description,blocks=i.blocks,prevents_movement=i.prevents_movement,
            min_recovery_minutes=i.min_recovery_minutes,evidence=exchange.source)
    # Both participants actually perceive this explicitly authored exchange.
    # No automatic witness broadcast, including to a distant player.
    for viewer in (actor,target):
        bound.publish_recognized_outcome(sim,incoming=ident,viewer=viewer,
            evidence=exchange.source,scope="synthetic")
    return {"result":outcome.result,"visible":contact.visible,"target":target}

def resolve_training(session,action):
    target=training_target(action)
    if target is None:
        return None
    sim,resources,routes,_,_=session
    result=resolve_authored_exchange(session,actor=sim.ledger.player_name,target=target,
        action=action,exchange=FREE_TRAINING if " ".join(action.strip().casefold().split()).removesuffix(".")==FREE_ACTION.casefold() else TRAINING[target])
    if result["result"]!="unavailable":
        result["player_mana"]=resources.ledger.stock("body:player","mana")
    return result
