"""Use existing Edward dramatic-direction contracts for Astra, not a second plotter.

All decisions remain with the native world. This is only an evidence-bound
performance brief for an ALREADY REVIEWED Ed-visible turn. The director
brief and validation reuse core.direction; *no* NPC private dossiers, world
facts or unearned canonical story obligations are used.
"""
from __future__ import annotations

from core.direction import director_brief,validate_direction
from core.turns import digest

_BEATS={
    "scene_resolution":"Показать именно наблюдаемое изменение и его непосредственное значение для Эда; не объяснять неизвестные причины.",
    "npc_resolution":"Передать совершённое действие и реплику NPC дословно. Не додумывать его мысли или необъявленные намерения.",
    "arrival":"Передать достигнутую точку и непосредственное восприятие; нельзя добавлять незафиксированную встречу или опасность.",
}
_STYLE={
    "perspective":"Присутствие внутри сцены глазами Эда; живые действия и реплики, не обзорный пересказ книги.",
    "npc":"Разные характеры обнаруживаются через поступки и речь; не надо объявлять черту характера или заранее объяснять мотив.",
    "agency":"Эд сам делает выбор. Нельзя решать за него, приписывать героизм, поклонение NPC или автоматически побеждать.",
    "tension":"Напряжение рождается из настоящего препятствия и цены действия. Без доказанного источника не выдумывать угрозу или предательство.",
    "rhythm":"Чередовать тихие, бытовые и насыщенные сцены по их реальным событиям; не создавать клиффхэнгер в каждом ответе.",
    "consequence":"Помнить прежние подтверждённые результаты, но не считать упоминание обещания его исполнением.",
    "ending":"Закончить на достоверном вопросе или естественной паузе, не выбирая следующее действие Эда.",
    "language":"Естественная русская речь, предметные детали только из источника; без бесконечных метафор, канцелярита и похвалы герою.",
}


def _mode(events):
    # This is presentation emphasis, not an NPC goal or plot prediction.
    if any(e["kind"]=="npc_resolution" for e in events):
        return "relationship"
    if any(e["kind"]=="arrival" for e in events):
        return "travel"
    return "quiet"


def direction(view):
    """Compile and VALIDATE one grounded beat per approved source event."""
    events=view["consequences"]
    history=view["recent_history"]
    recent=[_mode(h["witnessed"]) for h in history if h["witnessed"]]
    scene={"id":"ed-view-"+view["turn_hash"][:20],
           "revision":view["revision"],
           "events":[{"id":e["id"],"kind":e["kind"],
                      "actor":e["actor"],"text":e["text"]} for e in events]}
    brief=director_brief(scene,recent,view["viewer"])
    stop=("player_decision" if any(e["kind"]=="npc_resolution" for e in events)
          else "natural_pause")
    plan={"brief_hash":brief["hash"],"mode":_mode(events),
          "beats":[{"event_ids":[e["id"]],"emphasis":_BEATS[e["kind"]]}
                   for e in events],
          "stop_reason":stop}
    approved=validate_direction(plan,brief)
    return {"contract":"grounded_dramatic_direction_v1",
            "source_turn_hash":view["turn_hash"],
            "brief_hash":brief["hash"],
            "plan_hash":approved["hash"],
            "mode":plan["mode"],
            "stop_reason":stop,
            "repetition_warning":approved["repetition_warning"],
            "beats":[{"source_id":e["id"],
                      "source_hash":digest({"id":e["id"],"kind":e["kind"],
                                            "actor":e["actor"],"text":e["text"]}),
                      "emphasis":_BEATS[e["kind"]]} for e in events],
            "craft_rules":_STYLE.copy(),
            "role":"delivery_only_not_authority",
            "requires_independent_review":True}


def older_visible_echoes(turns,now,*,max_items=4):
    """Select distant witnessed history of currently encountered NPCs.

    Existing three most recent source turns are already passed separately.
    Earlier recall is based on actual named participants, NEVER private
    ledger contents, assumed old promises or whole Talemate memories.
    """
    from integrations.adventure_talemate_scene import checked_turn
    # Only an NPC with a VERIFIED spoken/acted resolution is a known
    # interlocutor. A generic scene actor such as "guard"/"weather" is
    # not grounds for recalling unrelated environmental notes as an arc.
    participants={e["actor"] for e in now["consequences"]
                  if e["kind"]=="npc_resolution" and e["actor"]!=now["viewer"]}
    if not participants or not turns or type(max_items) is not int or not 1<=max_items<=6:
        return []
    found=[]
    for raw in reversed(turns[:-4]):
        old=checked_turn(raw)
        if old["viewer"]!=now["viewer"]:
            raise ValueError("Earlier actor-visible history cannot cross viewers")
        for e in reversed(old["consequences"]):
            if (e["actor"] in participants and
                0<len(e["text"])<=1100):
                found.append({"revision":old["revision"],"id":e["id"],
                              "actor":e["actor"],"kind":e["kind"],
                              "text":e["text"],"source_hash":digest(e)})
                if len(found)==max_items:
                    break
        if len(found)==max_items:
            break
    return list(reversed(found))


def encounter_sources(turns,*,viewer,location,participants):
    """Bounded player-visible causal context BEFORE native foreground resolution.

    Select exact old encounters by actor identity or settled location, not
    lexical guesses about a promise. Keep both earliest and recent evidence
    for each group so a long gap or repetitive recent chat cannot erase all
    early history. No director plans, private NPC knowledge or world facts.
    """
    from integrations.adventure_talemate_scene import checked_turn
    if not isinstance(viewer,str) or not viewer or not isinstance(location,str) or not location:
        raise ValueError("Expected exact viewer and local native location")
    names=set(participants)-{viewer}
    groups={}
    for raw in turns:
        old=checked_turn(raw)
        if old["viewer"]!=viewer:
            raise ValueError("Encounter recall cannot cross viewers")
        for e in old["consequences"]:
            if e["kind"]=="npc_resolution" and e["actor"] in names:
                group=("actor",e["actor"])
            elif e["location_id"]==location and e["kind"] in ("scene_resolution","arrival"):
                group=("site",location)
            else:
                continue
            if len(e["text"])>700:
                continue
            a=old["action"]
            # The player's previous attempt is not evidence that the NPC
            # heard it or that it succeeded. Keep the actual result distinct.
            attempt=({"id":a["id"],"text":a["text"],"source_hash":digest(a)}
                     if a is not None and a["location_id"]==e["location_id"]
                     and len(a["text"])<=350 else None)
            row={"revision":old["revision"],"minute":old["minute"],
                 "event":{"id":e["id"],"kind":e["kind"],"actor":e["actor"],
                          "location_id":e["location_id"],"text":e["text"],"source_hash":digest(e)},
                 "player_attempt":attempt}
            if group not in groups:groups[group]=[row,row]
            else:groups[group][1]=row
    # Actor-specific encounters take precedence over a familiar site.
    # Among actors prefer the most recently encountered, while reserving
    # space for their earliest source. No more than 6 distinct events.
    ordered=sorted(groups,key=lambda g:(g[0]!="actor",-groups[g][1]["event"]["id"],g[1]))
    selected=[];used=set()
    import json
    for index in (1,0):
        for g in ordered:
            row=groups[g][index];ident=row["event"]["id"]
            if ident in used:continue
            if len(selected)>=6:break
            if len(json.dumps([*selected,row],ensure_ascii=False,separators=(",",":")))>3600:
                continue
            selected.append(row);used.add(ident)
    return sorted(selected,key=lambda r:r["event"]["id"])
