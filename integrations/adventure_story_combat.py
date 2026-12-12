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
COUNTER="Ответный учебный импульс"
PLAYER_WARD="Учебная защита Эда"
COUNTER_SOURCE="fixture:visible-training-counter"
DEFEND_ACTION="Эд ставит учебный барьер"
DECLINE_ACTION="Эд не защищается от учебного импульса"
SOURCE="fixture:visible-training-exchange"
REFLEX="integration-test-training-ward"
DODGE_REFLEX="integration-test-training-dodge"

def training_intent(action):
    """Recognize ordinary explicit actions for the existing authored encounters.

    Return (target, voluntary_sparring), not a new physical outcome. Unknown,
    compound, quoted, conditional and negated attempts remain narrative input.
    """
    import re
    if not isinstance(action,str) or len(action)>240 or any(c in action for c in "\r\n?!"):
        return None
    text=_normalized(action).replace("ё","е")
    if text==_normalized(ACTION):return ("Mera",False)
    if text==_normalized(DODGE_ACTION):return ("Tarin",False)
    suffix=" в свободном спарринге"
    free=text.endswith(suffix)
    if free:text=text[:-len(suffix)]
    target=None
    patterns=(
        r"(?:(?:эд|эдвард) (?:направляет|выпускает|посылает)|(?:я )?(?:направляю|выпускаю|посылаю)) учебный импульс (?:в|на) (меру|тарина)",
        r"(?:(?:эд|эдвард) атакует|(?:я )?атакую) (меру|тарина) учебным импульсом",
        r"(?:(?:эд|эдвард) применяет|(?:я )?применяю) учебный импульс (?:против|в сторону) (меры|тарина|меру)",
    )
    for pattern in patterns:
        match=re.fullmatch(pattern,text)
        if match:
            target="Mera" if match.group(1) in ("меру","меры") else "Tarin"
            break
    if target is None or (free and target!="Mera"):return None
    return (target,free)


def training_target(action):
    intent=training_intent(action)
    return intent[0] if intent else None


def extend_profiles(profiles,player):
    profiles[player]["abilities"][ATTACK]={"status":"established","source":SOURCE,
        "limits":"Безопасный видимый учебный магический импульс, только в тренировке с Mera или Tarin.",
        "cost":{"mana":2}}
    profiles[player]["abilities"][PLAYER_WARD]={"status":"established","source":COUNTER_SOURCE,
        "limits":"Защита от видимого ответного учебного импульса.","cost":{"mana":1}}
    profiles["Mera"]={"holder":"body:mera","abilities":{
        COUNTER:{"status":"established","source":COUNTER_SOURCE,
            "limits":"Безвредный видимый ответный импульс в учебном спарринге.","cost":{"mana":1}},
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
class DefenseOption:
    ability: str
    source: str
    contact: Contact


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
    alternatives: tuple[DefenseOption,...] = ()


def defense_options(exchange):
    """Exact authored options; an alternative is never a guessed counter."""
    from integrations.adventure_physical import CONTACT_RESULTS
    if not isinstance(exchange,Exchange):
        raise TypeError("Expected authored exchange")
    if (not isinstance(exchange.alternatives,tuple) or len(exchange.alternatives)>19
        or any(not isinstance(o,DefenseOption) for o in exchange.alternatives)
        or (exchange.alternatives and exchange.declined is None)):
        raise ValueError("Multiple defenses require an authored voluntary encounter")
    options=(DefenseOption(exchange.defense,exchange.defense_source,exchange.defended),*exchange.alternatives)
    if (any(not isinstance(o.ability,str) or not o.ability.strip()
            or not isinstance(o.source,str) or not o.source.strip()
            or not isinstance(o.contact,Contact) for o in options)
        or len({o.ability for o in options})!=len(options)):
        raise ValueError("Distinct source-backed defense options required")
    for contact in (*[o.contact for o in options],exchange.exhausted,exchange.declined):
        if contact is not None and (not isinstance(contact,Contact)
            or contact.result not in CONTACT_RESULTS
            or not isinstance(contact.visible,str) or not contact.visible.strip()
            or (contact.injury is not None and (not isinstance(contact.injury,InjuryEffect)
                or contact.result not in ("contact","partial_contact")))):
            raise ValueError("Invalid authored contact consequence")
    return options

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

def resolve_authored_exchange(session,*,actor,target,action,exchange,witnesses=()):
    """Apply one authored, perceived, immediate exchange on a stopped fork.

    The caller supplies the actual chosen action (human or world controlled),
    known contact law and perceived cue. No free model text becomes a law.
    Reflex exchanges need no extra inference. An authored declined branch
    instead uses the original NPC choice once; no critic or rewriter. The same native ledger
    retains attempts, reactions, outcomes, injuries and witness receipts.
    Caller must discard the whole disposable fork on unexpected failure.
    """
    from integrations.adventure_physical import (InteractionRule,deceased,
        propose_npc_physical_attempt,execute_npc_physical_proposal)
    sim,_,routes,_,_=session
    w=sim.ledger;bound=routes.physical
    options=defense_options(exchange)
    player=w.player_name
    controller="player" if actor==player else "world"
    known=bound._profiles.get(actor,{}).get("abilities",{}).get(exchange.attack,{})
    guards=bound._profiles.get(target,{}).get("abilities",{})
    if known.get("source")!=exchange.attack_source or any(
            guards.get(o.ability,{}).get("source")!=o.source for o in options):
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
    statuses={o.ability:bound.eligibility(target,o.ability,"world") for o in options}
    eligible=[o.ability for o in options if statuses[o.ability]["status"]=="eligible"]
    can_defend=bool(eligible)
    contact=exchange.defended if can_defend else exchange.exhausted
    if contact is None or (not can_defend and any(
            v.get("reason")!=exchange.exhausted_reason for v in statuses.values())):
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
            allowed=eligible,scope="synthetic",reaction_to=ident,cue=exchange.cue)
        response=execute_npc_physical_proposal(bound,proposal,id=reaction_id,evidence=exchange.source)
        if response.ability is None:
            contact=exchange.declined
        else:
            contact=next(o.contact for o in options if o.ability==response.ability)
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
    observed=[]
    for viewer in dict.fromkeys((actor,target,*witnesses)):
        # Extra witnesses must be explicitly supplied by the authored scene,
        # not inferred from every person in the same location.
        if viewer not in (actor,target):
            rec=w.get_npc(viewer)
            if (rec is None or rec.tier.value!="hot" or deceased(w,viewer)
                or rec.location_id!=outcome.place or sim.roster.get_live_entity(viewer) is None):
                continue
            observed.append(viewer)
        bound.publish_recognized_outcome(sim,incoming=ident,viewer=viewer,
            evidence=exchange.source,scope="synthetic")
    return {"result":outcome.result,"visible":contact.visible,"target":target,
        **({"witnesses":observed} if observed else {})}

def resolve_training(session,action):
    intent=training_intent(action)
    if intent is None:
        return None
    target,free=intent
    sim,resources,routes,_,_=session
    # Authored noncanonical practice: Tarin is the on-site observer of the
    # free drill, if actually present and active. Other fights do not gain
    # a witness merely from sharing a map node.
    result=resolve_authored_exchange(session,actor=sim.ledger.player_name,target=target,
        action=action,exchange=FREE_TRAINING if free else TRAINING[target],
        witnesses=("Tarin",) if free else ())
    if result["result"]!="unavailable":
        result["player_mana"]=resources.ledger.stock("body:player","mana")
    return result


def _normalized(action):
    return " ".join(action.strip().casefold().split()).removesuffix(".")

def pending_counter(packet):
    """Derive a pending player response from existing physical attempts.

    No second turn state or queue. Ignore other specialist exchanges.
    Only a live, same-minute authored counter is an actionable boundary.
    """
    physical=packet.get("physical") or {}
    answered={r["incoming"] for r in physical.get("reactions",[])}
    candidates=[a for a in physical.get("attempts",[])
        if a["evidence"]==COUNTER_SOURCE and a["ability"]==COUNTER
        and a["controller"]=="world" and a["target"]==packet["player"]
        and a["minute"]==packet["minute"] and a["id"] not in answered]
    return candidates[0] if candidates else None

def response_choice(action):
    if not isinstance(action,str) or len(action)>240 or any(c in action for c in "\r\n?!"):
        return None
    normalized=_normalized(action).replace("ё","е")
    if normalized in (
        _normalized(DEFEND_ACTION),"ставлю учебный барьер","я ставлю учебный барьер",
        "эдвард ставит учебный барьер","эд поднимает учебный барьер",
        "поднимаю учебный барьер","я поднимаю учебный барьер",
        "эд выставляет учебный барьер","выставляю учебный барьер",
        "эд применяет учебный барьер","применяю учебный барьер",
    ):
        return "ward"
    if normalized in (
        _normalized(DECLINE_ACTION),"не защищаюсь от учебного импульса",
        "я не защищаюсь от учебного импульса",
        "эдвард не защищается от учебного импульса",
        "эд принимает учебный импульс без защиты",
        "принимаю учебный импульс без защиты",
    ):
        return "decline"
    return None


RESPONSE_HINT="Мера уже начала ответный учебный импульс. Можно написать «"+DEFEND_ACTION+"» или «"+DECLINE_ACTION+"»."

def counter_opportunity(session,action,prior_result):
    """A real NPC choice after the explicitly selected free practice attack.

    Called after normal native scene resolution, immediately before saving.
    The actual actor may decline. An incoming attempt spends their own stock
    once and stops at the current native minute; do not advance time again.
    """
    if training_intent(action)!=("Mera",True) or not prior_result or prior_result["result"]=="unavailable":
        return False
    from integrations.adventure_physical import (deceased,propose_npc_physical_attempt,
        execute_npc_physical_proposal)
    sim,_,routes,_,_=session
    w=sim.ledger;bound=routes.physical;player=w.player_name
    npc=w.get_npc("Mera")
    if (npc is None or npc.tier.value!="hot" or npc.location_id!=w.player_location_id
        or deceased(w,player) or deceased(w,"Mera")
        or bound._profiles.get("Mera",{}).get("abilities",{}).get(COUNTER,{}).get("source")!=COUNTER_SOURCE
        or bound._profiles.get(player,{}).get("abilities",{}).get(PLAYER_WARD,{}).get("source")!=COUNTER_SOURCE
        or bound.eligibility("Mera",COUNTER,"world")["status"]!="eligible"):
        return False
    ident="integration-test-counter-"+digest({"minute":w.clock_minutes,"step":sim.player_steps_completed,
        "actor":"Mera","target":player})[:20]
    proposal=propose_npc_physical_attempt(sim,id=ident,actor="Mera",target=player,
        allowed=[COUNTER],scope="synthetic")
    attempt=execute_npc_physical_proposal(bound,proposal,id=ident,evidence=COUNTER_SOURCE)
    if attempt is None:return False
    w.append_narrative_entry(kind="npc_resolution",actor="Mera",location_id=attempt.place,
        text="Мера вскинула ладонь.\n\nК Эду уже летит ответный учебный импульс.")
    return True

def resolve_counter(session,action):
    """Consume only the player's explicit decision at the stopped boundary."""
    from integrations.adventure_physical import InteractionRule
    sim,_,routes,_,_=session
    w=sim.ledger;bound=routes.physical
    # A cheap native lookup, not a full physical snapshot on every turn.
    from dataclasses import asdict
    pending=next((asdict(a) for a in bound._attempts.values()
        if a.evidence==COUNTER_SOURCE and a.ability==COUNTER
        and a.controller=="world" and a.target==w.player_name
        and a.minute==w.clock_minutes and a.id not in bound._reactions),None)
    if pending is None:return None
    choice=response_choice(action)
    if choice is None:raise ValueError(RESPONSE_HINT)
    incoming=pending["id"];player=w.player_name
    ability=PLAYER_WARD if choice=="ward" and bound.eligibility(player,PLAYER_WARD,"player")["status"]=="eligible" else None
    # Failed explicit ward attempt is not a successful defense. The authored
    # pulse is harmless; no inference that this applies to a lethal attack.
    ident="integration-test-response-"+digest({"incoming":incoming,"action":action})[:20]
    bound.authorize_player_response(incoming=incoming,id=ident,ability=ability,action=action)
    response=bound.respond(incoming=incoming,id=ident,actor=player,ability=ability,
        controller="player",action=action,cue="Видимый ответный учебный импульс.",evidence=COUNTER_SOURCE)
    result="blocked" if response.ability else "contact"
    law=InteractionRule("integration-test-counter-"+result,pending["actor"],COUNTER,
        player,response.ability,("training_counter",),result,COUNTER_SOURCE)
    bound.resolve_interaction(incoming,rules=[law],facts={"training_counter":COUNTER_SOURCE},evidence=COUNTER_SOURCE)
    for viewer in (player,pending["actor"]):
        bound.publish_recognized_outcome(sim,incoming=incoming,viewer=viewer,evidence=COUNTER_SOURCE,scope="synthetic")
    visible=("Учебный барьер Эда остановил ответный импульс." if response.ability else
        "Эд не смог поднять учебный барьер. Безвредный импульс коснулся одежды и рассеялся." if choice=="ward" else
        "Эд не стал защищаться. Безвредный импульс коснулся одежды и рассеялся.")
    return {"result":result,"visible":visible,"target":player,
        "player_mana":bound.resources.ledger.stock("body:player","mana")}


def combat_baseline(world):
    """Existing completed physical IDs at the start of this proposal."""
    bound=getattr(getattr(world,"_edward_route_binding",None),"physical",None)
    return frozenset(bound._outcomes) if bound is not None else frozenset()


def recognized_combat_frame(world,*,viewer,location,before):
    """Read only newly resolved, explicitly recognized local contacts.

    This is director context for the acting character's resolution. A witness
    receipt means an observation was queued, not that they understood a hidden
    technique or acquired a permanent memory. Do not copy the attack profile,
    opponent stocks, hidden injury, rule, or another person's witness receipt.
    """
    bound=getattr(getattr(world,"_edward_route_binding",None),"physical",None)
    if bound is None:
        return []
    rows=[]
    for (incoming,audience),receipt in bound._witnesses.items():
        if audience!=viewer or incoming in before or receipt.place!=location:
            continue
        attempt=bound._attempts.get(incoming)
        outcome=bound._outcomes.get(incoming)
        if attempt is None or outcome is None or outcome.place!=location:
            continue
        rows.append((outcome.minute,incoming,{"attacker":attempt.actor,
            "target":attempt.target,"result":outcome.result,"minute":outcome.minute,
            "recognized_observation":receipt.text}))
    rows.sort(key=lambda r:(r[0],r[1]))
    return [r[2] for r in rows[-3:]]
