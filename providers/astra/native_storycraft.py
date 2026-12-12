"""Use existing Edward dramatic-direction contracts for Astra, not a second plotter.

All decisions remain with the native world. This is only an evidence-bound
performance brief for an ALREADY REVIEWED Ed-visible turn. The director
brief and validation reuse core.direction; *no* NPC private dossiers, world
facts or unearned canonical story obligations are used.
"""
from __future__ import annotations

import re
from core.direction import director_brief,validate_direction
from core.turns import digest

_BEATS={
    "scene_resolution":"Показать именно наблюдаемое изменение и его непосредственное значение для Эда; не объяснять неизвестные причины.",
    "npc_resolution":"Передать совершённое действие и реплику NPC дословно. Не додумывать его мысли или необъявленные намерения.",
    "arrival":"Передать достигнутую точку и непосредственное восприятие; нельзя добавлять незафиксированную встречу или опасность.",
}
_BATTLE_ACTION = re.compile(
    r"\b(?:attacks?|attacked|attacking|strikes?|struck|hits?|parries?|parried|"
    r"blocks?|blocked|dodges?|dodged|stabs?|stabbed|slashes?|slashed|fires?|fired|"
    r"shoots?|shot|charges?|charged|retreats?|retreated|fights?|fought|clashes?|clashed|"
    r"ambushes?|ambushed)\b|"
    r"(?:атак\w*|напал\w*|напад\w*|удар\w*|парир\w*|блокир\w*|отраз\w*|"
    r"уклон\w*|разруб\w*|пронз\w*|выстрел\w*|стрел\w*|сраж\w*|схват\w*|"
    r"отступ\w*|наступ\w*|окруж\w*|преслед\w*|обстрел\w*|прорыв\w*|"
    r"прорвал\w*|залп\w*|осад\w*)",
    re.IGNORECASE,
)

_BATTLE_CRAFT = {
    "exchange": "В каждом существенном подтверждённом обмене сохрани причинную цепочку: что создало возможность или угрозу → какое действие действительно произошло → как на него ответили → что изменилось после ответа.",
    "space": "Не сбрасывай геометрию между ударами: удерживай только установленные дистанции, направления, укрытия, линии атаки, препятствия и положение участников. Не выдумывай точные метры.",
    "impact": "Дай почувствовать подтверждённый контакт через звук, отдачу, баланс, сопротивление, жар, давление или повреждение окружения. Не объявляй рану, смерть, расход маны или разрушение, которых нет в источнике.",
    "group": "Союзники и противники не стоят очередью: показывай их уже совершённые тактические ответы и то, как прикрытие, приказ, строй или помощь меняют доступные действия.",
    "stakes": "Каждый важный обмен должен менять подтверждённое положение дел — инициативу, дистанцию, строй, укрытие, доступ к цели или риск. Не повторяй одинаковый обмен без изменения.",
    "agency": "Не выбирай за Эда следующую добровольную атаку, способность, цель, отступление или сдачу. Заверши на реальном изменении и оставь следующий осознанный выбор игроку.",
    "evidence": "Не добавляй новых ударов, контратак, участников или исходов ради зрелищности. Если источник не подтверждает результат, сохрани неопределённость.",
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


def battle_choreography(events):
    """Return prose-only battle constraints when an approved physical event confirms combat."""
    if any(e["kind"]=="scene_resolution" and _BATTLE_ACTION.search(e["text"])
           for e in events):
        return _BATTLE_CRAFT.copy()
    return None


def _mode(events):
    # This is presentation emphasis, not an NPC goal or plot prediction.
    # Only an approved physical scene-resolution cue can select battle;
    # dialogue about a past fight is not enough.
    if battle_choreography(events) is not None:
        return "battle"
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
    result={"contract":"grounded_dramatic_direction_v1",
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
    if plan["mode"]=="battle":
        result["battle_choreography"]=_BATTLE_CRAFT.copy()
    return result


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


def _cue_terms(text):
    """Cheap lexical anchors; no inference that a matching word is a fact."""
    import re
    # Prefixes allow common inflections in Russian without another model.
    return {word[:5] for word in re.findall(r"[^\W\d_]+",text.casefold())
            if len(word)>=5 and word not in {"который","которая","которые","сейчас",
                "почему","поэтому","просто","снова","очень","посмотреть","сказать",
                "after","before","there","about","would","could","their","which"}}


def _visible_excerpt(text,terms,*,limit=700):
    """Keep verbatim evidence even when its original scene exceeds the budget.

    The full text stays in the archive. A marked excerpt is never a summary
    and cannot represent an entire scene or an unobserved follow-up.
    """
    import re
    if len(text)<=limit:return text,None,len(_cue_terms(text)&terms)
    # Prefer contiguous paragraphs near the actual cue; if none match,
    # preserve the final frame. A long unbroken paragraph uses a bounded
    # window near a matching token, or its end. Never insert invented words.
    spans=[(m.start(),m.end()) for m in re.finditer(r"\S(?:[\s\S]*?\S)?(?=\n[ \t]*\n|\Z)",text)]
    if not spans:spans=[(0,len(text))]
    ranked=[]
    for start,end in spans:
        n=len(_cue_terms(text[start:end])&terms)
        ranked.append((n,end,start))
    score,end,start=max(ranked)
    if end-start>limit:
        import re
        hits=[m.start() for m in re.finditer(r"[^\W\d_]+",text[start:end])
            if m.group().casefold()[:5] in terms and len(m.group())>=5]
        start=max(start,min(end-limit,start+hits[0]-limit//3)) if hits else end-limit
        end=start+limit
    # Expand backward within budget to retain the nearby preceding action.
    if end-start<limit:
        previous=[a for a,b in spans if a<start and end-a<=limit]
        if previous:start=min(previous)
    excerpt=text[start:end]
    return excerpt,{"start":start,"end":end,"original_length":len(text)},len(_cue_terms(excerpt)&terms)


def checked_anchor_refs(refs):
    """Small optional source-reference list, not a private plan packet."""
    import re
    if not isinstance(refs,(list,tuple)) or len(refs)>12:
        raise ValueError("Expected bounded historical anchor references")
    seen=set()
    for ref in refs:
        if (not isinstance(ref,dict) or set(ref)!={"id","hash"}
            or type(ref["id"]) is not int or ref["id"]<1 or ref["id"] in seen
            or not isinstance(ref["hash"],str) or not re.fullmatch(r"[a-f0-9]{64}",ref["hash"])):
            raise ValueError("Invalid historical anchor reference")
        seen.add(ref["id"])
    return list(refs)


def encounter_sources(turns,*,viewer,location,participants,cue="",actor_only=False,anchor_refs=()):
    """Bounded player-visible causal context BEFORE native foreground resolution.

    Preserve earliest/latest actual encounters and reserve space for a cue-
    relevant earlier episode even when many routine interactions followed.
    Strong explicit lexical cues can also recall a witnessed distant site.
    A lexical match merely retrieves historical evidence, not a payoff.
    No private NPC memories, future plans or global journal are included.
    """
    from integrations.adventure_talemate_scene import checked_turn
    if not isinstance(viewer,str) or not viewer or not isinstance(location,str) or not location:
        raise ValueError("Expected exact viewer and local native location")
    if not isinstance(cue,str):raise ValueError("Expected player-visible recall cue")
    terms=_cue_terms(cue[:4000])
    names=set(participants)-{viewer}
    groups={}
    relevant=[];anchored=[];distant=[]
    anchors={x["id"]:x["hash"] for x in checked_anchor_refs(anchor_refs)}
    for raw in turns:
        old=checked_turn(raw)
        if old["viewer"]!=viewer:
            raise ValueError("Encounter recall cannot cross viewers")
        for e in old["consequences"]:
            if e["kind"]=="npc_resolution" and e["actor"] in names:
                group=("actor",e["actor"])
            elif not actor_only and e["location_id"]==location and e["kind"] in ("scene_resolution","arrival"):
                group=("site",location)
            else:
                # The player's explicit cue can recall a witnessed episode
                # from elsewhere. Require at least two distinct lexical
                # anchors to avoid a single generic word pulling in a city,
                # battle or person. Never do this in an NPC-only context.
                if actor_only or len(terms)<2 or len(_cue_terms(e["text"])&terms)<2:
                    continue
                group=None
            text,span,score=_visible_excerpt(e["text"],terms)
            if group is None and score<2:
                continue
            a=old["action"]
            # The player's previous attempt is not evidence that the NPC
            # heard it or that it succeeded. Keep the actual result distinct.
            attempt=({"id":a["id"],"text":a["text"],"source_hash":digest(a)}
                     if not actor_only and a is not None and a["location_id"]==e["location_id"]
                     and len(a["text"])<=350 else None)
            event={"id":e["id"],"kind":e["kind"],"actor":e["actor"],
                "location_id":e["location_id"],"text":text,"source_hash":digest(e)}
            if span is not None:event["excerpt"]=span
            row={"revision":old["revision"],"minute":old["minute"],
                 "event":event,"player_attempt":attempt}
            if group is None:
                # This is an old observation by Ed, not evidence that an
                # actor here knows it or that its old state persists.
                distant.append((score,anchors.get(e["id"])==event["source_hash"],row))
                continue
            if group not in groups:groups[group]=[row,row]
            else:groups[group][1]=row
            if score:
                relevant.append((score,group[0]=="actor",row))
            if anchors.get(e["id"])==event["source_hash"]:
                anchored.append(row)
    ordered=sorted(groups,key=lambda g:(g[0]!="actor",-groups[g][1]["event"]["id"],g[1]))
    selected=[];used=set()
    import json
    def add(row):
        ident=row["event"]["id"]
        if ident in used or len(selected)>=6:return
        if len(json.dumps([*selected,row],ensure_ascii=False,separators=(",",":")))>3600:
            return
        selected.append(row);used.add(ident)
    # Preserve the latest encounter, then reserve one slot for a strong
    # explicit recall from another site before routine founding context
    # consumes the existing budget. It is not a new world event.
    if ordered:
        add(groups[ordered[0]][1])
    for _,_,row in sorted(distant,key=lambda x:(-x[0],not x[1],-x[2]["event"]["id"])):
        before=len(selected);add(row)
        if len(selected)>before:break
    if ordered:
        add(groups[ordered[0]][0])
    # A reviewed plan can point us back to a real earlier scene. Do not
    # transmit its proposed payoff, status or private significance. One
    # relevant anchor shares the original history budget with normal recall.
    for row in sorted(anchored,key=lambda x:x["event"]["id"],reverse=True):
        before=len(selected);add(row)
        if len(selected)>before:break
    for _,_,row in sorted(relevant,key=lambda x:(-x[0],not x[1],-x[2]["event"]["id"]))[:2]:
        add(row)
    for index in (1,0):
        for g in ordered:add(groups[g][index])
    return sorted(selected,key=lambda r:r["event"]["id"])
