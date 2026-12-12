"""Mount upstream Island emotional components on the native Adventure NPC.

Uses NpcEntity.extra_components and the original RosterManager lifecycle.
Only the pinned AdventureSimulation's NPC builder selection is extended;
no second agent, personality formula, clock, memory bank or action engine.
"""
from __future__ import annotations

SALIENT_TAG="[reviewed personal turning point]"
DEVELOPMENT_TAG="Reviewed personal development: "
DIRECT_SPEECH_TAG="[direct local speech]"


def current_developments(memory):
    """Read latest reviewed first-person changes from the original private bank."""
    import json
    latest={}
    for raw in memory.scan(lambda m:m.startswith(DEVELOPMENT_TAG)):
        try:
            item=json.loads(raw[len(DEVELOPMENT_TAG):])
        except (ValueError,TypeError):
            continue
        if (not isinstance(item,dict) or set(item)!={"topic","source_id","interpretation"}
            or not isinstance(item["topic"],str) or type(item["source_id"]) is not int
            or item["source_id"]<1 or not isinstance(item["interpretation"],str)):
            continue
        previous=latest.get(item["topic"])
        if previous is None or item["source_id"]>previous[0]:
            latest[item["topic"]]=(item["source_id"],raw)
    return [v[1] for v in sorted(latest.values(),key=lambda v:v[0],reverse=True)]

def relevant_developments(memory, cues, *, limit=4):
    """Select reviewed individual developments with native associative recall.

    A source learned by this character years ago must not disappear merely
    because four unrelated later events were reviewed. Query the existing
    private native memory against *personally received* recent cues, then
    fill the remaining bounded context with the latest per-topic changes.
    An older superseded belief can never win even when it is semantically
    similar; this adds no separate memory bank or global-knowledge path.
    """
    if type(limit) is not int or not 1 <= limit <= 12:
        raise ValueError("Bounded native personal continuity budget required")
    if not isinstance(cues, (list, tuple)) or any(not isinstance(x, str) for x in cues):
        raise ValueError("Expected individual observed narrative cues")
    retained = current_developments(memory)
    if not retained:
        return []
    available = set(retained)
    selected = []
    for cue in cues[:3]:
        if not cue.strip():
            continue
        for item in memory.retrieve_associative(query=cue[:6000], limit=min(36, limit*8)):
            if item in available and item not in selected:
                selected.append(item)
                if len(selected) == limit:
                    break
        if len(selected) == limit:
            break
    # Reserve one currently retained personal obligation even when all
    # associative slots were filled by routine beliefs. A newer reviewed
    # interpretation of the same topic has already superseded the old one.
    import json
    commitments=[item for item in retained
                 if json.loads(item[len(DEVELOPMENT_TAG):])["topic"].startswith("commitment:")]
    if commitments and not any(item in commitments for item in selected):
        if len(selected)==limit:
            selected[-1]=commitments[0]
        else:
            selected.append(commitments[0])
    selected.extend(item for item in retained if item not in selected)
    return selected[:limit]


def select_turning_points(memory,observation_tag,associative,*,limit=3):
    """Retain a cue-relevant older personal turning point within the same budget.

    The caller has already retrieved associative candidates from the native
    bank. Reuse those results rather than perform another retrieval or
    model call. Reserve one early anchor and one recent anchor when possible.
    """
    prefix=observation_tag+SALIENT_TAG+" "
    retained=list(dict.fromkeys(memory.scan(lambda m:m.startswith(prefix))))
    if not retained:return []
    selected=[]
    available=set(retained)
    def add(item):
        if item not in selected and len(selected)<limit:selected.append(item)
    # A recent change should not vanish simply because an old scene matched.
    add(retained[-1])
    for item in associative:
        if item in available and item not in selected:
            add(item)
            break
    add(retained[0])
    for item in reversed(retained):add(item)
    return selected


def select_dialogue_memory(memory,observation_tag,associative):
    """One actually observed conversation within the existing recall budget.

    Reuse native associative results first. If ordinary retrieval lost the
    conversation to unrelated activity, retain the latest personal dialogue.
    No extra vector query, memory bank, or emotional judgment is required.
    """
    def eligible(m):
        return (m.startswith(observation_tag) and (DIRECT_SPEECH_TAG+" " in m
            or 'Your local action resolved: {"address":' in m))
    for item in associative:
        if eligible(item):return [item]
    retained=memory.scan(eligible)
    return list(retained)[-1:]


SALIENT_KINDS=("extraordinary","danger","loss","revelation","relationship")

def queue_reviewed_turning_point(sim,*,event_id,source_hash,viewer,kind,evidence,scope):
    """Mark a personally witnessed, already reviewed source as consequential.

    Trusted director attests that the exact source text was actually
    perceived and understood to that extent by this NPC. Co-location
    alone is not evidence; this is NOT a combat or revelation resolver.
    Use the native directed queue and native memory; the private journal
    receipt makes replay idempotent while the source remains retained.
    No prescribed emotion, allegiance, or omniscient audience.
    """
    import json
    from core.turns import digest
    from integrations.adventure_talemate_scene import _entry
    from integrations.adventure_physical import deceased
    from examples.adventure.adventure_prefab import AdventureSimulation
    if (scope!="synthetic" or not isinstance(sim,AdventureSimulation)
        or type(event_id) is not int or event_id<1
        or not isinstance(viewer,str) or not viewer.strip() or viewer.strip().lower()=="all"
        or kind not in SALIENT_KINDS or not isinstance(evidence,str)
        or not 1<=len(evidence.strip())<=2000 or sim.is_turn_busy()):
        raise ValueError("Explicit stopped, reviewed personal perception required")
    w=sim.ledger
    with w.lock:
        log=w.get_narrative_log()
        sources=[_entry(e) for e in log if e["id"]==event_id]
        if (len(sources)!=1 or sources[0]["kind"] not in ("scene_resolution","npc_resolution","revelation")
            or digest(sources[0])!=source_hash or len(sources[0]["text"])>2500):
            raise ValueError("Exact retained, reviewed visible event required")
        source=sources[0]
        record=w.get_npc(viewer)
        if record is None or record.name!=viewer or deceased(w,viewer):
            raise ValueError("Expected living individual NPC witness")
        packet={"viewer":viewer,"source_id":event_id,"source_hash":source_hash,
                "kind":kind,"evidence":evidence}
        for e in log:
            if e["kind"]!="salience_review" or e["actor"]!=viewer:
                continue
            old=json.loads(e["text"])
            if old["source_id"]==event_id:
                if old!=packet:
                    raise ValueError("Conflicting reviewed perception replay")
                return old
        if (source["tick"]!=w.tick or source["clock"]!=w.format_clock()
            or record.location_id!=source["location_id"]
            or record.location_id.startswith("edward_transit_")):
            raise ValueError("Witness not at actual event boundary")
        # No private reviewer rationale or global truth is included in the
        # NPC observation. No automatic transfer to other actors.
        message=(f"{SALIENT_TAG} {kind}; personally witnessed at {source['clock']}: "
                 +source["text"].replace("\n\n\n","\n"))
        sim.observation_queue.add(viewer,message,())
        w.append_narrative_entry(kind="salience_review",actor=viewer,
            text=json.dumps(packet,ensure_ascii=False,sort_keys=True),
            location_id=record.location_id)
        return packet


EMOTIONAL_KEYS=("RelevantMemories","WorkingMemory","EmotionalExperience",
                "EmotionalExpression","SelfPerception")


def make_emotional_adventure(*, model, player_act_component, bible, scope,
                              embedder=None, player_name="Diagnostic traveler",
                              max_hot_npcs=2,max_warm_npcs=1,physical_context=False,
                              reviewed_resume_observation=None,reviewed_resume_status=None,batched_emotions=False,combined_npc_action=False):
    """Build a fresh synthetic simulation; use the same factory on restore.

    This pinned Adventure version has extra_components on NpcEntity but
    hardcodes its builder in AdventureSimulation. Override the existing
    seeding hook to configure the original roster before any NPC is built.
    Subsequent frontier spawns and cold rehydration use that same builder.
    """
    if scope!="synthetic" or not str(getattr(bible,"title","")).startswith("NONCANONICAL:"):
        raise ValueError("Only a marked noncanonical diagnostic WorldBible is allowed")
    if type(physical_context) is not bool:
        raise ValueError("Explicit physical context configuration required")
    if not bible.seed_npcs:
        raise ValueError("Diagnostic requires authored NPC seeds")
    from examples.adventure import adventure_prefab
    from concordia.associative_memory.basic_associative_memory import AssociativeMemoryBank
    from concordia.components import agent as components
    from concordia.components.agent import question_of_recent_memories
    from examples.concordia_island.sim import emotion_processing_components as emotions
    from examples.concordia_island.sim.periodic_working_memory import PeriodicWorkingMemory
    embedder=embedder or adventure_prefab.default_embedder
    observation_key=components.observation.DEFAULT_OBSERVATION_COMPONENT_KEY


    class BatchedExperience(emotions.EmotionalExperience):
        """One inference for emotion and expression, same native state schema."""
        def _generate_experience(self):
            import json
            entity=self.get_entity()
            relevant=entity.get_component(self._relevant_memories_component_key).get_pre_act_value()
            observations=entity.get_component(self._observation_component_key).get_pre_act_value()
            keys=("facial_expression","prosody","posture","gestures","other_cues")
            # WorkingMemory depends on this pre-act value, so read its prior
            # immutable string directly; never acquire its lock here.
            previous=entity.get_component("WorkingMemory")._working_memory_narrative
            recent=entity.get_component(self._memory_component_key).retrieve_recent(limit=20)
            prompt=("Определи эмоциональную реакцию только этого персонажа на его собственные "
                "наблюдения и память. Не придумывай события или чужие мысли. Учитывай его характер, "
                "вид и физическое состояние. Выражение — возможная манера, а не уже совершённое действие. "
                "Верни только JSON: {\"experience\":\"I am feeling ...\", \"expression\":\"краткая "
                "внешняя манера\", \"modalities\":{\"facial_expression\":\"...\",\"prosody\":\"...\","
                "\"posture\":\"...\",\"gestures\":\"...\",\"other_cues\":\"...\"}, "
                "\"working_memory\":\"краткая текущая личная ситуация, цели, гипотезы и неопределённости\", "
                "\"self_perception\":\"как персонаж воспринимает себя сейчас\"}. "
                "Если признак не установлен, укажи Not specified. "
                "Персонаж: "+self._agent_name+"\nЛичная память:\n"+relevant+
                "\nНаблюдения:\n"+observations+"\nПредыдущие эмоции:\n"+
                "\n".join(self._emotion_history or [])+"\nПредыдущая рабочая память:\n"+previous+
                "\nНедавние личные воспоминания:\n"+"\n".join(recent))
            raw=self._model.sample_text(prompt,max_tokens=1400,terminators=()).strip()
            if raw.startswith("\x60\x60\x60json"):raw=raw[7:].strip()
            if raw.endswith("\x60\x60\x60"):raw=raw[:-3].strip()
            try:result=json.loads(raw)
            except ValueError:result={}
            if not isinstance(result,dict):result={}
            experience=result.get("experience")
            if not isinstance(experience,str) or not experience.strip():
                experience=self._current_experience or "I am feeling uncertain about my current emotional state."
            expression=result.get("expression")
            if not isinstance(expression,str) or not expression.strip():
                expression="No additional outward expression established."
            modes=result.get("modalities")
            if not isinstance(modes,dict):modes={}
            self._batched_expression=(expression,{k:modes[k] if isinstance(modes.get(k),str) else "Not specified" for k in keys})
            self._batched_working=result.get("working_memory")
            self._batched_self=result.get("self_perception")
            return experience

    class BatchedWorkingMemory(PeriodicWorkingMemory):
        def _make_pre_act_value(self):
            experience=self.get_entity().get_component("EmotionalExperience")
            experience.get_pre_act_value()
            self._tick_counter+=1
            value=experience._batched_working
            if isinstance(value,str) and value.strip():
                self._working_memory_narrative=value.strip()
            return self._working_memory_narrative

    class BatchedSelfPerception(question_of_recent_memories.SelfPerception):
        def _make_pre_act_value(self):
            experience=self.get_entity().get_component("EmotionalExperience")
            experience.get_pre_act_value()
            value=experience._batched_self
            if isinstance(value,str) and value.strip():return value.strip()
            # No invented self-image on malformed optional metadata.
            return self.get_entity().get_component("WorkingMemory").get_pre_act_value()

    class BatchedExpression(emotions.EmotionalExpression):
        def _make_pre_act_value(self):
            # The cached pre-act method guarantees the experience belongs
            # to this action cycle even when components execute concurrently.
            experience=self.get_entity().get_component(self._emotional_experience_component_key)
            experience.get_pre_act_value()
            self._current_narrative_expression,modes=experience._batched_expression
            self._expression_modalities=dict(modes)
            self._logging_channel({"Key":self.get_pre_act_label(),
                "Expression Narrative":self._current_narrative_expression,
                "Expression Modalities":self._expression_modalities})
            # A possible expression is not an observed action: do not
            # write it as a new past event. Actual actions enter native memory.
            return f"Expressing: {self._current_narrative_expression}"


    class PriorExperience(emotions.EmotionalExperience):
        def _make_pre_act_value(self):
            return "\n".join(self._emotion_history or [])

    class PriorExpression(emotions.EmotionalExpression):
        def _make_pre_act_value(self):
            return self._current_narrative_expression or ""

    class PriorWorkingMemory(PeriodicWorkingMemory):
        def _make_pre_act_value(self):
            return self._working_memory_narrative

    class PriorSelfPerception(question_of_recent_memories.SelfPerception):
        def _make_pre_act_value(self):
            memory=self.get_entity().get_component(self._memory_component_key)
            rows=memory.scan(lambda m:m.startswith("[self reflection] "))
            return rows[-1] if rows else ""

    def attach_combined_action(npc,sim):
        """Keep native act lifecycle, component state and memory bank.

        All pre-act components return existing context; one generation
        produces the new private mental state and the actual NPC action.
        """
        import json
        from concordia.typing import entity as entity_lib
        from examples.adventure.roster_manager import clean_npc_act_output
        act=npc.get_act_component()
        original=act.get_action_attempt

        def combined(contexts,spec):
            npc._edward_inline_projection=None
            npc._edward_scene_flow=None
            if spec.output_type not in entity_lib.FREE_ACTION_TYPES:
                return original(contexts,spec)
            prompt=("EDWARD_NPC_COMBINED_ACTION\n"
                "Ты действуешь только за указанного NPC, не за рассказчика и не за Эда. "
                "Учитывай собственный характер, цели, личную память, эмоции, физические возможности, "
                "язык, внутренние противоречия и фактически полученные наблюдения. "
                "Не выдумывай чужие действия, мысли или уже совершившиеся последствия. "
                "Реши, как поступить или что сказать сейчас. Не повторяй прошлые реплики. "
                "Важный разговор развивай содержательно: ответ может состоять из нескольких реплик одного NPC, "
                "с естественными паузами, поступками, конкретными сведениями, отношением и собственной инициативой. "
                "Не своди ответ к одному жесту или обещанию ответить позже. Не растягивай его пустыми фразами. "
                "Сам выбирай тон и направление разговора: можешь шутить, спорить, обратиться к другому NPC, "
                "перебить, уйти от вопроса, сообщить важное или проявить заботу, если это следует из твоего характера. "
                "Разделяй речь и действия пустыми строками; не говори за других персонажей. "
                "Если вопрос адресован тебе, ответь, уклонись или откажись по личной причине. "
                "Верни только JSON: {\"action\":\"поступок и произнесённые слова на естественном русском\","
                "\"experience\":\"личное чувство от первого лица\","
                "\"expression\":\"возможная внешняя манера\","
                "\"modalities\":{\"facial_expression\":\"...\",\"prosody\":\"...\",\"posture\":\"...\","
                "\"gestures\":\"...\",\"other_cues\":\"...\"},"
                "\"working_memory\":\"личная ситуация, цели, гипотезы и неизвестное\","
                "\"self_perception\":\"личное самовосприятие\"}. "
                "Поле action — единственная публичная попытка; остальное остаётся внутренним контекстом. "
                "Не включай внутренний монолог в action. Не меняй скрытое знание на наблюдённый факт. "
                "Неизвестные модальности можно опустить.\n"
                "NPC: "+npc.name+"\n"+act._context_for_action(contexts)+
                "\nТекущая задача: "+spec.call_to_action.replace("{name}",npc.name))
            inbox=getattr(sim,"_edward_reviewed_observations",None)
            view_cast={}
            if inbox is not None:
                rows=inbox.policy["review"]["packet"]["actors"]
                own=next((a for a in rows if a["native_name"]==npc.name),None)
                if own is not None:
                    # No other characters' private memories or hidden names.
                    # Opaque keys bind observations to recipients after resolution.
                    view_cast={"player":sim.ledger.player_name}|{str(i):a["native_name"] for i,a in enumerate(rows) if a["access"] in ("same_room","adjacent_visible")}
                    public_cast={"player":{"label":"Эд","access":"same_room"}}|{str(i):{"label":a["public_label"],"access":a["access"],"speech_mode":a["speech_mode"]} for i,a in enumerate(rows) if str(i) in view_cast}
                    prompt+=("\nДополнительно необязательное поле edward_view: {\"public\":\"видимая Эду часть того же действия\",\"channel\":\"direct/nonverbal/untranslated\",\"recipients\":{\"ключ участника\":\"только его личное восприятие действия\", ...}}. "
                        "Если ты представляешься и Эд понимает твою речь, не скрывай собственное произнесённое имя в public. "
                        "Не придумывай перевод или чужую реплику. Для непонятной Эду речи — только видимые движения и слышимые звуки без смысла. "
                        "Учитывай доступ и язык; для неизвестного восприятия используй null. Включи ключи всех получателей. "
                        "Если не уверен, не добавляй edward_view. "
                        "Необязательное поле edward_flow: {\"next_actor\":\"ключ другого участника\" или null}. "
                        "Добавляй ключ только если ты действительно обратился к нему, или его немедленная реакция "
                        "естественно завершит этот обмен. Не назначай ему реакцию. Если Эду пора ответить, "
                        "возникла непосредственная опасность или сцену пора закончить, используй null. "
                        "Твой канал для Эда: "+own["comprehension"]+
                        "\nПубличные обозначения участников: "+json.dumps(public_cast,ensure_ascii=False))
            raw=model.sample_text(prompt,max_tokens=3200,terminators=()).strip()
            if raw.startswith("\x60\x60\x60json"):raw=raw[7:].strip()
            if raw.endswith("\x60\x60\x60"):raw=raw[:-3].strip()
            try:result=json.loads(raw)
            except ValueError:result=None
            action=result.get("action") if isinstance(result,dict) else None
            if not isinstance(action,str) or not action.strip():
                # Exceptional compatibility path; never turn malformed
                # private JSON into publicly spoken dialogue.
                return original(contexts,spec)
            experience=npc.get_component("EmotionalExperience")
            expression=npc.get_component("EmotionalExpression")
            working=npc.get_component("WorkingMemory")
            bank=npc.get_component(components.memory.DEFAULT_MEMORY_COMPONENT_KEY)
            mood=result.get("experience")
            if isinstance(mood,str) and mood.strip():
                mood=mood.strip()
                experience._current_experience=mood
                experience._emotion_history=[*(experience._emotion_history or []),mood][-experience._emotion_history_length:]
                bank.add(text=mood)
            outer=result.get("expression")
            if isinstance(outer,str) and outer.strip():
                expression._current_narrative_expression=outer.strip()
                modalities=result.get("modalities")
                if not isinstance(modalities,dict):modalities={}
                expression._expression_modalities={k:modalities[k] if isinstance(modalities.get(k),str) else "Not specified"
                    for k in expression._expression_modality_keys}
            summary=result.get("working_memory")
            if isinstance(summary,str) and summary.strip():
                working._working_memory_narrative=summary.strip()
            working._tick_counter+=1
            self_image=result.get("self_perception")
            if isinstance(self_image,str) and self_image.strip():
                entry="[self reflection] "+self_image.strip()
                if not bank.scan(lambda m:m==entry):bank.add(text=entry)
            # Avoid the upstream English hatch-seal fallback on short
            # intentional replies such as "Нет." or "Уходи."
            action=action.strip()
            body=action[len(npc.name):].strip(" .,:;-—") if action.startswith(npc.name) else action
            if len(body.split())>=2:action=clean_npc_act_output(npc.name,action)
            if view_cast and isinstance(result.get("edward_view"),dict):
                npc._edward_inline_projection={"action":action,"view":result["edward_view"],"cast":view_cast}
            flow=result.get("edward_flow")
            if isinstance(flow,dict) and isinstance(flow.get("next_actor"),str):
                name=view_cast.get(flow["next_actor"])
                if name and name not in (npc.name,sim.ledger.player_name):
                    npc._edward_scene_flow={"next_actor":name,"action":action}
            act._logging_channel({"Summary":"Combined NPC action","Value":action})
            return action

        act.get_action_attempt=combined

    class PerceivedCueMemories(components.all_similar_memories.AllSimilarMemories):
        """Use native private associative retrieval on actual recent cues.

        Keep the original AllSimilarMemories type/state contract: Island's
        EmotionalExperience requires it. No extra memory store or model
        generated query summary that may erase a specific sensory detail.
        """
        def _make_pre_act_value(self):
            memory=self.get_entity().get_component(
                self._memory_component_key,type_=components.memory.AssociativeMemory)
            tag=components.observation.OBSERVATION_TAG+" "
            # Recent actual observations, not the global world journal, GM
            # notes or a model's guesses about another character's motives.
            recent=memory.retrieve_recent(limit=24)
            cues=list(dict.fromkeys(m[len(tag):].strip()
                for m in reversed(recent) if m.startswith(tag) and m[len(tag):].strip()))[:3]
            limit=self._num_memories_to_retrieve
            if not cues:
                result=list(memory.retrieve_recent(limit=limit))
            else:
                # The newest cue has priority. Query independently so a
                # meaningful old memory is not drowned in unrelated text.
                groups=[list(memory.retrieve_associative(query=cue[:6000],limit=min(limit,6)))
                        for cue in cues]
                result=[]
                seen=set()
                for i in range(max(map(len,groups),default=0)):
                    for group in groups:
                        if i<len(group) and group[i] not in seen and len(result)<limit:
                            seen.add(group[i])
                            result.append(group[i])
            # Important witnessed events must survive routine-memory churn,
            # even if the latest cue has weak lexical/vector similarity.
            # Reserve at most three personal observations; do not read the
            # global journal or other actors' memories during inference.
            marked=select_turning_points(memory,tag,result,limit=3)
            stable=memory.scan(lambda m:m.startswith("Own temperament and voice: "))
            development=relevant_developments(memory,cues,limit=4)
            dialogue=select_dialogue_memory(memory,tag,result)
            ordinary=[m for m in result if m not in marked and m not in stable
                      and m not in dialogue and not m.startswith(DEVELOPMENT_TAG)]
            identity=stable[-1:]  # existing native persona, not a second profile
            kept=list(dict.fromkeys(identity+marked+development+dialogue))
            kept=kept[:limit]+ordinary[:max(0,limit-len(kept))]
            text="\n".join(kept)+"\n"
            self._logging_channel({"Key":self.get_pre_act_label(),"Value":text,
                                   "Query count":len(cues),"Personal turning points":len(marked)})
            return text

    class EmotionalAdventure(adventure_prefab.AdventureSimulation):
        def _seed_npcs_from_bible(self, authored):
            def build(record):
                # Existing individual associative memory, not a second ESA bank.
                bank=AssociativeMemoryBank(sentence_embedder=embedder)
                bank.add(f"{record.name}'s goal: {record.goal}")
                bank.add(f"Own temperament and voice: {record.traits}. Own role: {record.role_summary}.")

                if record.wound:
                    bank.add(f"Personal wound: {record.wound}")
                if record.secret:
                    bank.add(f"Own private knowledge: {record.secret}")
                for target,note in record.relationships.items():
                    bank.add(f"My relationship with {target}: {note}")
                extra={
                    "RelevantMemories":PerceivedCueMemories(
                        model=model,components=[observation_key],num_memories_to_retrieve=12),
                    "WorkingMemory":(PriorWorkingMemory if combined_npc_action else BatchedWorkingMemory if batched_emotions else PeriodicWorkingMemory)(
                        model=model,components=[observation_key,"RelevantMemories"],
                        num_memories_to_retrieve=20,update_interval_ticks=4),
                    "EmotionalExperience":(PriorExperience if combined_npc_action else BatchedExperience if batched_emotions else emotions.EmotionalExperience)(
                        model=model,agent_name=record.name,emotion_history_length=8),
                    "EmotionalExpression":(PriorExpression if combined_npc_action else BatchedExpression if batched_emotions else emotions.EmotionalExpression)(
                        model=model,agent_name=record.name),
                    # DailySelfPerception parses a fixed modern calendar.
                    # Use the original generic SelfPerception instead; the
                    # periodic working-memory narrative is the durable part.
                    "SelfPerception":(PriorSelfPerception if combined_npc_action else BatchedSelfPerception if batched_emotions else question_of_recent_memories.SelfPerception)(
                        model=model,components=["WorkingMemory"],num_memories_to_retrieve=10),
                }
                if physical_context:
                    from integrations.adventure_physical import PHYSICAL_REPORT_KEY,make_own_physical_component
                    extra[PHYSICAL_REPORT_KEY]=make_own_physical_component(self.ledger,record.name)
                npc=adventure_prefab.NpcEntity(params={
                    "name":record.name,"record":record,"bus":self.ledger.bus,
                    "ledger":self.ledger,"latency_tracker":self.latency_tracker,
                    "enable_async_plan":False,"enable_parallel_subminds":False,
                    "extra_components":extra,
                }).build(model=model,memory_bank=bank)
                # The only initial observation is already grounded in the
                # native record. Rehydration restores actual saved memories.
                if combined_npc_action:attach_combined_action(npc,self)
                npc.observe(f"I am {record.name}, at {record.location_id}.")
                return npc
            self.roster._entity_builder=build
            return super()._seed_npcs_from_bible(authored)

    resume={} if reviewed_resume_observation is None and reviewed_resume_status is None else {
        "reviewed_resume_observation":reviewed_resume_observation,
        "reviewed_resume_status":reviewed_resume_status}
    return EmotionalAdventure(model=model,embedder=embedder,
        player_name=player_name,player_act_component=player_act_component,
        bible=bible,enable_async_npc_plan=False,
        max_hot_npcs=max_hot_npcs,max_warm_npcs=max_warm_npcs,
        enable_parallel_submind_prompts=False,**resume)
