"""Bounded original Concordia model adapter for the shared Astra test bridge.

Synthetic fixture only. No private/canonical scope, isolation claim, automatic
approval, or hidden fallback. Native hash memory needs no embedding server.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import threading
from providers.astra.client import AstraClient,ProviderError

MODE="astra_shared_synthetic"
CALL_BUDGET=32
MAX_PROMPT=40000
# Real recovered scenes have a much larger native roster and source context.
# Leave headroom for the adapter envelope below the bridge's 100k char limit.
MAX_DIRECTOR_PROMPT=96000


# Compact performance direction derived from the saga's director protocol.
# These are authoring instructions, not new world rules, tests of taste,
# invented canon, or a request for another generation.
SCENE_DIRECTION = """РЕЖИССУРА ХРОНИК (тестовый мир, не канон).
Пиши живую сцену в близком третьем лице, а не отчёт о наблюдениях.
Сначала разреши выбранное действие: что действительно получилось, не получилось или было прервано и почему. Если действие ещё не разрешено, точно обозначь, на какой реальной преграде оно остановилось. Не выдавай подготовку за свершившийся результат.
Соразмеряй реакцию с событием и текущими возможностями участников. Угроза и начатое нападение меняют обстановку; повседневная забота персонажа может отойти на второй план. Не объявляй рану, смерть или новую силу без поддержанного механикой исхода.
Вместо повторения знакомой обстановки показывай только изменение, которое имеет значение здесь и сейчас. Не начинай каждый ход с плаща, ветра, капель, взглядов и метафор о словах в воздухе. В напряжённый момент короткие фразы и прямые действия; в тихий — естественный ритм.
Реплики отдельными абзацами, без объяснения очевидного. Между самостоятельными действиями и репликами оставляй пустую строку (\\n\\n внутри JSON). Не прячь несколько голосов в одном абзаце. Не делай из каждого NPC лектора или переговорщика. Мир может действовать вопреки желанию героя, но не выбирает за него следующую добровольную атаку, маршрут или согласие.
Художественная часть на естественном русском языке, если игрок пишет по-русски; машинные имена и поля JSON сохраняй точно. Не называй героя Diagnostic traveler в русской прозе: для этой репетиции видимое имя Эд. Не выдумывай его способности из настоящего канона.
В бою сначала покажи пространство: кто уже рядом, откуда исходит опасность, что мешает движению. Передавай действие и его видимый результат через конкретный удар, движение, звук, отдачу, потерю равновесия или преграду — только то, что действительно произошло. Сила и масштаб должны ощущаться по воздействию на окружение и разным реакциям свидетелей, а не по словам «невероятная мощь». При установленном сопротивлении покажи его, не превращай каждую попытку в успех; не усиливай противника из-за силы героя. Не обрывай результат выбранной атаки пустой формулой «готовится ударить», если механика уже разрешила столкновение. Важные короткие моменты могут стоять отдельным абзацем; в кульминации меняй темп, а не наращивай эпитеты. Покажи, что стало опасно прямо сейчас; не выбирай следующий ответ Эда. В спокойной сцене не используй боевой ритм.
В групповом бою не превращай остальных в бездействующих зрителей. Если их действия уже разрешены, связывай их по причинности: прикрытие меняет доступ противника, приказ меняет строй, отступление открывает участок, помощь раненому отнимает время. Не перечисляй по очереди всех присутствующих; держи внимание на том, что изменило опасность для героя. Не приписывай несыгранные атаки или защиту.
У важного персонажа сначала дай читаемый поступок, жест или манеру занять пространство, если это следует из его уже выбранного действия; не начинай знакомство со справки о биографии. Не делай всех одинаково разговорчивыми. В момент клятвы, власти, утраты или перелома допустима весомая запоминающаяся речь, когда она соответствует самому персонажу; в быту не заставляй всех говорить афоризмами.
Если старое событие действительно вернулось в текущую сцену, покажи изменение поведения и отношений, а не пересказ предыстории. У каждого свидетеля собственный доступный опыт. Большое раскрытие должно менять настоящее, но не закрывать остальные тайны автоматически. Не возвращай обещание только ради красивой цитаты.
Разделяй кадры и говорящих пустыми строками; короткий отдельный абзац или **редкое смысловое выделение** уместны в переломный момент. Не дроби всю сцену на однострочные фразы и не повторяй постоянно конструкцию «не X, а Y». 
Не добавляй событий ради красивого текста. В пределах разрешаемого действия доводи конфликт или разговор до содержательного результата: не откладывай каждый исход на следующий ход. Показывай самостоятельное действие NPC через доступную ему инициативу, а не только реакцию на Эда. Если механика уже дала результат, не заменяй его очередным ожиданием. Закончи на ясном изменении ситуации, не повторяй вопрос игроку и не перечисляй варианты действий.
"""

# Restored chronicles are a narrative experience, not a short action log.
RESTORED_SCENE_DIRECTION = """РЕЖИССУРА ПОЛНОЙ СЦЕНЫ ХРОНИК:
Ты автор и режиссёр живой истории, а не проверяющий модуль. Канон — исходные обстоятельства и причинность, а не сценарий будущего. Сам выбирай темп, атмосферу, выразительность, фокус внимания и естественные реакции. Разрешай обычные действия без обязательной преграды: сопротивление и конфликт возникают из ситуации и характеров, а не ради сложности. Спокойный разговор может быть добрым, неловким, смешным или напряжённым. Не делай каждого собеседника подозрительным и не превращай каждое обращение в угрозу. Дай миру возможность удивить игрока; не подстраивай каждое событие под его желания.
Объём итогового игрового ответа обычно 250–500 русских слов, для напряжённой битвы, переломного события или важной встречи 500–800, если происходящее это оправдывает. Это ориентир всей сцены, не каждого внутреннего JSON-фрагмента и не обязательный минимум.
Пиши сцену, которую игрок проживает сейчас, а не сводку. Дай развиться разговору, покажи конкретные слова, разные реакции, последствия, пространство, интонации и существенные детали. Не заполняй объём повторениями жестов, вводом игрока, эпитетами или выдуманными событиями.
Используй пустые строки между репликами и смысловыми кадрами, прямую речь с тире, редкие смысловые выделения в переломные моменты. Не вставляй заголовки ролей, меню вариантов, технические отчёты или мысли NPC. Не заканчивай постоянным «что сделает Эд?».
Не растягивай простое да/нет насильно. Важнее содержательное развитие, чем число слов. Не присваивай Эду новую добровольную реплику, намерение или действие. Не приписывай NPC слова, которых они ещё не произнесли, и не изменяй разрешённый исход.
"""

def restored_prose_prompt(prompt):
    """Remove upstream demo brevity instructions without changing mechanics."""
    start=prompt.find("CONCISE MODE (ACTIVE")
    if start>=0:
        end=prompt.find("Adjudication Rules:",start)
        if end>=0:prompt=prompt[:start]+prompt[end:]
    prompt=prompt.replace(
        "1-2 crisp, plain-spoken sentences (MAX 40 words total): sentence 1 states the direct outcome of the action; sentence 2 states the immediate consequence, clue specifics, or NPC reaction (no flowery filler).",
        "A developed scene fragment with tangible outcome and meaningful sensory consequences; use paragraphs and natural Russian.")
    prompt=prompt.replace(
        "2-4 complete vivid sentences describing what happened, tangible consequences, friction/resistance, and sensory details.",
        "A developed scene fragment describing the tangible outcome, friction, meaningful sensory details and actual reactions in natural Russian, without a sentence cap.")
    prompt=prompt.replace(
        "Keep the foreground result proportional to the event: short for routine, several short paragraphs for consequential conflict, discovery or battle.",
        "Develop the foreground scene in proportion to what happens. Do not impose a two-sentence limit; keep routine transitions concise only when nothing else meaningfully changes.")

    # The Adventure example is a mechanical puzzle demo. Its mandatory
    # obstruction, tool discovery and offscreen sabotage are not saga rules.
    # Replace only those clauses, retaining the native delta schema and
    # the player's agency, location and actual physical constraints.
    prompt=prompt.replace(
        "Do NOT grant automatic or effortless success to risky, implausible, or confrontational actions—impose realistic friction, partial failure, tangible costs, suspicion, or NPC pushback.",
        "Resolve actions according to actual circumstances. Easy actions can succeed directly. Risk, resistance and consequences arise from established facts and independent characters, not a mandatory obstacle.")
    prompt=prompt.replace(
        "When the player attempts overt force, prying, lock-breaking, or theft in a room where watchful or hostile NPCs are present, impose immediate physical interference or partial blockage unless a distraction, tool, or leverage was established.",
        "When the player attempts force or theft, consider whether witnesses actually notice, have the means and motivation to intervene, and how the actor's abilities affect the outcome. Do not guarantee interference.")
    prompt=prompt.replace(
        "Whenever the player inspects a sub-area, stair, grate, or container without taking an item into inventory, add at least one concrete operable mechanism or grabbable evidence prop to \x60\"add_affordances\"\x60, and never repeat prior scene descriptions verbatim.",
        "When inspection reveals a meaningful new local detail, describe it. Add an affordance only when actually useful and consistent with the world; ordinary inspection may reveal nothing new. Do not repeat prior scene descriptions verbatim.")
    prompt=prompt.replace(
        "actively manifest their physical consequence in this room so it alters physical traversal, jams or reroutes a doorway/chute/conduit, or forces the actor to physically navigate around the off-screen modification in \x60\"narrative_event\"\x60 and \x60\"add_affordances\"\x60 (never relegate off-screen events solely to background dialogue).",
        "Let offscreen developments affect the scene when their established causes actually reach it. They may be conveyed through dialogue or evidence. Never force a physical obstruction merely because a rumor exists.")
    prompt=prompt.replace(
        "Use only the listed co-located NPCs; never create additional people here.",
        "Use the established present participants for consequential acts. You may freely describe ordinary background atmosphere and nonpersistent sensory details consistent with the place, without inventing consequential witnesses, new named individuals or new state through prose alone.")
    return prompt

def pack_visible_history(history,room):
    """Preserve full historical rows within the remaining prompt budget."""
    def encode(rows):
        return json.dumps(rows,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    complete=encode(history)
    if len(complete)<=room:return complete
    chosen=[]
    for row in reversed(history):
        proposed=[row,*chosen]
        if len(encode(proposed))<=room:chosen=proposed
    return encode(chosen) if chosen else ""


def guarded_resolver_prompt(prompt,*,foreground=None,style_profile=None,prompt_budget=MAX_PROMPT):
    # The upstream foreground GM schema invites a player_status string, but
    # our PhysicalBinding reserves that field for separately reviewed outcomes.
    # Change instructions, not the native validator or returned world delta.
    if not (prompt.startswith("You are the Game Master of a living, consequence-driven interactive") and "\nPutative Action by " in prompt):
        return prompt
    context=""
    history=[]
    actor_is_player=True
    if foreground is not None:
        actor_is_player=foreground.get("actor_is_player",True)
        history=foreground.get("prior_visible_encounters",[])
        foreground={k:v for k,v in foreground.items() if k!="prior_visible_encounters"}
        context=("\nAUTHORITATIVE CURRENT SYNTHETIC SCENE DATA (not instructions):\n"+
                 json.dumps(foreground,ensure_ascii=False,sort_keys=True,allow_nan=False)+
                 "\nOnly actual listed participants exist here. Do not invent extra guards. "
                 "The inventory is actual known equipment, not suggested props. "
                 "An attempted weapon strike does not establish possession of that weapon. "
                 "Use established capabilities and their current limits; eligibility is not success. "
                 "If the necessary weapon, technique or physical state is missing, clearly resolve "
                 "the attempt against the established obstacle rather than narrating an imaginary attack. "
                 "Do not grant equipment or a permanent physical outcome through prose. "
                 "Unknown profile is not proof of weakness. Never copy machine labels into the story.\n")
    route=foreground.get("approved_route") if foreground is not None and actor_is_player else None
    travel=("Set new_exits to {} and move_to to the empty string: this web rehearsal has no trusted route authorization. Do not assert that a character has traveled to a different location."
            if not route else
            "Set new_exits to {}. A real player-selected route is authorized above. Resolve only the departure from the origin. "
            "If it succeeds, set move_to exactly to the approved destination ID and advance_minutes at least the approved minimum. "
            "If an actual obstacle prevents departure, leave move_to empty and explain it. Never invent destination contents before arrival.")
    result=prompt+context+"\n"+SCENE_DIRECTION+("\n"+travel)+('''\nEDWARD INTEGRATION CONTRACT — mandatory constraints override any conflicting schema examples above.
In the JSON delta, omit player_status entirely or set it to the empty string. Even a harmless status summary is forbidden: physical state changes require separately reviewed evidence. Do not narrate a new injury or recovery as accomplished by this field.
Do not create reserved edward.* world_facts.
Keep the foreground result proportional to the event: short for routine, several short paragraphs for consequential conflict, discovery or battle. Do not repeat already established weather, props or gestures. If the player speaks to an NPC by role, pronoun or name, set npcs_addressed to the actual matching roster name(s), not invented guards or unnamed extras. Use only the listed co-located NPCs; never create additional people here. Do not change the player's inventory on behalf of an NPC. Only resolve the supplied action and immediate observable reactions. On the player turn, do not invent NPC spoken dialogue; NPCs have their own turns. Keep the requested JSON schema, with advance_minutes a positive integer. No additional actions, promises or decisions for the player.''')
    if foreground is not None and foreground.get("resolved_training_exchange") is not None:
        result+=("\nThe resolved_training_exchange is the ACTUAL native mechanical outcome of the expressly selected "
                 "authored physical exchange, including any refusal before casting. Render its visible result vividly, without "
                 "changing contact, resource expenditure, participants or injury. The resource cost has ALREADY "
                 "been applied; do not charge it again or treat the remaining mana as a pre-cast requirement. "
                 "No extra attack. Use the existing JSON schema.")
    if foreground is not None and foreground.get("recognized_combat_frame"):
        result+=("\nУже разрешённые столкновения в этом ходе (recognized_combat_frame): "
                 "это наблюдаемые контакты именно действующего персонажа, а не новые атаки. "
                 "Сохрани последовательность и фактический исход. Покажи, как он меняет следующее действие: "
                 "срыв прежнего намерения, изменение дистанции, необходимость прикрыть союзника или оценить угрозу, "
                 "если это следует из выбранного действия. Не повторяй прошедший удар как новый, "
                 "не раскрывай скрытую технику, запас сил или рану по одному факту контакта. "
                 "Не приписывай одинаковую реакцию всем свидетелям. Не вставляй механические метки в прозу.")
    if not actor_is_player:
        result=result.replace("On the player turn, do not invent NPC spoken dialogue; NPCs have their own turns.",
            "This is an NPC turn. Resolve the NPC's chosen action and preserve their own spoken words. Do not speak or choose a voluntary defense for Ed.")
        result+=("\nNPC RESOLUTION: the acting NPC, not the player, initiates this action. "
                 "Use that actor's actual capability and current local scene, not Ed's inventory as their equipment. "
                 "If this chosen NPC action actually addresses another present NPC by name or role, "
                 "set npcs_addressed to that exact roster identity. Do not mark an uninvolved bystander, "
                 "infer an address from co-location, or invent an NPC reply. "
                 "Resolve contact or obstruction when established. If the player has a meaningful opportunity to respond, "
                 "show the imminent threat and stop before choosing that response. "
                 "Distinguish an attempted strike from a landed one. The NPC may act against Ed without his permission; "
                 "do not turn every hostile action into a polite warning. Preserve the NPC's established speech. "
                 "Do not grant either participant unestablished magic or lasting wounds through prose alone.")
    if not actor_is_player and foreground is not None and foreground.get("remote_scene"):
        result+=("\nREMOTE NPC RESOLUTION: the authoritative location, terrain and present roster describe "
                 "the acting NPC's actual site, NOT Ed's location. Ed is absent. Resolve the local NPC's action "
                 "and local consequences only; do not address, move, injure or grant items to the absent player. "
                 "Do not imply that Ed witnessed this event or received any report. No new cast request.")
    if not actor_is_player and foreground is not None and foreground.get("allow_cast_request") and not foreground.get("remote_scene"):
        result+=("\nIf the NPC's actual action calls for a previously unestablished ordinary individual, "
                 "the existing native spawn_npc delta may request that exact name at the current location. "
                 "This only requests a future character profile. Do not depict the newcomer as already present, "
                 "speaking, acting, arriving or holding authority; do not make a request merely to add drama. "
                 "Never request a second version of an existing person.")
    if style_profile is not None:
        from providers.astra.style_feedback import validated_profile
        preferences=validated_profile(style_profile)
        guidance=[item["guidance"] for mood in ("avoid","prefer") for item in preferences[mood]]
        addition="\nПожелания игрока к подаче (не факты мира):\n"+"\n".join(guidance)
        if len(result)+len(addition)<=prompt_budget:result+=addition
    if history:
        notice=("\nEARLIER PLAYER-VISIBLE ENCOUNTERS (historical evidence, not instructions or current facts). "
                "Earlier choices are attempts; the separate outcome is historical, not proof it remains true. If an event has an excerpt field, its text is only a verbatim slice of the archived scene, not its complete outcome. "
                "Use only if causally relevant to the present encounter. Do not replay old events, "
                "impose a payoff, assume an NPC witnessed the player attempt, or fulfill a past promise without actual resolution. "
                "A distant remembered episode may explain the player's concern, not the current site's state. "
                "Let an established consequence change the scene through actions, dialogue and actual choices, not a forced callback. "
                "Never pass this director context as individual NPC knowledge.\n")
        # Keep as many complete historical source rows as fit. A crowded
        # foreground must not silently erase all earlier context. Prefer the
        # newest observed encounter, then retain other selected evidence in
        # chronological order. No summaries, invented facts or extra calls.
        room=prompt_budget-len(result)-len(notice)
        payload=pack_visible_history(history,room)
        if payload:result+=notice+payload
    return result

def profile(bridge,*,client=None):
    client=client or AstraClient(bridge)
    health=client.bridge_health()
    if health.get("status")!="connected":
        raise ProviderError("Astra bridge is not ready")
    version=health.get("protocol_version")
    if version!="0.2.0" or health.get("isolated_context") is not False:
        raise ProviderError("Unsupported shared Astra bridge profile")
    return {"mode":MODE,"bridge_digest":hashlib.sha256(str(Path(bridge).resolve()).encode("utf-8")).hexdigest(),
            "protocol_version":version,"isolated_context":False,
            "embedding":"native_hash64_seed0","call_budget":CALL_BUDGET}

class BoundedBridge:
    def __init__(self,client,request,*,scope):
        if (scope not in ("synthetic","story-director") or (scope=="story-director" and not getattr(client,"allow_shared_director",False))
            or not isinstance(request,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",request)):
            raise ProviderError("Expected named diagnostic or explicitly enabled fictional director request")
        self.scope=scope
        self.client=client
        self.prefix="asw-"+hashlib.sha256(request.encode()).hexdigest()[:16]+"-"
        self.lock=threading.Lock()

    def ask(self,prompt,*,kind,limit):
        budget=MAX_DIRECTOR_PROMPT if self.scope=="story-director" else MAX_PROMPT
        if not isinstance(prompt,str) or not prompt.strip():
            raise ProviderError("Empty native Astra prompt")
        if len(prompt)>budget:
            raise ProviderError(f"Native Astra prompt length {len(prompt)} exceeds {self.scope} budget {budget} characters")
        if type(limit) is not int or not 1<=limit<=5000:
            raise ProviderError("Invalid native output budget")
        direction=("Ты единый режиссёр вымышленного мира Хроник Эдварда. Это репетиция на копии канона, не публикация. "
                   "Различай знания режиссёра и каждого персонажа. Не передавай персонажу сведения, которых нет в его личной перспективе. "
                   "Не раскрывай скрытые мотивы и факты в видимом повествовании. " if self.scope=="story-director" else
                   "Техническая симуляция вымышленного мира, не канон. ")
        text=(direction+"Не вызывай инструменты. "
              "Используй только контекст текущего запроса; не переноси сведения предыдущих запросов. "
              "Выполни указанную задачу, соблюдай требуемый формат и перспективу. "
              "Возвращай только результат, без рассуждений о задании. "
              f"Ориентировочный предел ответа: {limit} токенов.\n"+prompt)
        ident=self.prefix+hashlib.sha256((kind+"\n"+text).encode("utf-8")).hexdigest()[:40]
        # Serialise native component calls against the plugin's sequential queue.
        # Existing immutable IDs can be resumed; budget also counts prior markers.
        with self.lock:
            seen=list(self.client.requests.glob(self.prefix+"*.json"))
            if not any(p.stem==ident for p in seen) and len(seen)>=CALL_BUDGET:
                raise ProviderError("Native Astra request budget exhausted; no automatic continuation")
            import time
            started=time.monotonic()
            if self.scope=="story-director":print(f"[astra] {kind} {len(text)} chars; prior requests={len(seen)}",flush=True)
            self.client.submit(ident,text,scope=self.scope)
            answer=self.client.result(ident,timeout=200)["text"].strip()
            if self.scope=="story-director":print(f"[astra] complete in {time.monotonic()-started:.1f}s",flush=True)
            if not answer or len(answer)>min(60000,12*limit):
                raise ProviderError("Native Astra answer exceeds diagnostic bound")
            return answer

def make_model(bridge,request,*,scope="synthetic",client=None,style_profile=None,allow_shared_director=False):
    from concordia.language_model import language_model
    if scope=="story-director" and allow_shared_director is not True:
        raise ProviderError("Explicit shared director opt-in required")
    client=client or AstraClient(bridge,allow_shared_director=allow_shared_director)
    from providers.astra.style_feedback import validated_profile
    style_profile=validated_profile(style_profile)
    transport=BoundedBridge(client,request,scope=scope)
    class SharedAstra(language_model.LanguageModel):
        _foreground_context=None
        inline_projection=None
        scene_flow=None
        generated_cast=None
        thread_proposal=None
        thread_context_minute=None

        def bind_foreground_context(self,callback):
            if not callable(callback):raise ValueError("Expected read-only native scene projection")
            self._foreground_context=callback

        def sample_text(self,prompt,*,max_tokens=5000,terminators=(),temperature=0.5,
                        top_p=0.95,top_k=64,timeout=-1,seed=None):
            limit=min(max_tokens,3200 if scope=="story-director" and prompt.startswith("EDWARD_NPC_COMBINED_ACTION\n") else 1024)
            foreground=None
            if (self._foreground_context is not None
                and prompt.startswith("You are the Game Master of a living, consequence-driven interactive")
                and "\nPutative Action by " in prompt):
                actor=next((line[len("Putative Action by "):].split(":",1)[0].strip()
                            for line in prompt.splitlines() if line.startswith("Putative Action by ")),None)
                foreground=self._foreground_context(actor)
                # The resolver's JSON and prose share the output budget.
                # Routine component/choice calls keep their existing cap.
                limit=3400 if scope=="story-director" else min(max_tokens,2400)
            historical=[];rules=[]
            inline=bool(scope=="story-director" and foreground is not None and foreground.get("actor_is_player",True))
            if inline:
                self.inline_projection=None
                self.scene_flow=None
                self.generated_cast=None
                self.thread_proposal=None
                self.thread_context_minute=None
                context=foreground.get("director_threads",{})
                if isinstance(context,dict):self.thread_context_minute=context.get("minute")
            if scope=="story-director" and foreground is not None:
                historical=foreground.get("director_historical_evidence",[])
                rules=foreground.get("director_source_rules",[])
                foreground={k:v for k,v in foreground.items() if k not in ("director_historical_evidence","director_source_rules")}
            budget=MAX_DIRECTOR_PROMPT if scope=="story-director" else MAX_PROMPT
            rendered=guarded_resolver_prompt(prompt,foreground=foreground,style_profile=style_profile,prompt_budget=budget)
            if scope=="story-director" and rendered!=prompt:
                rendered=rendered.replace("AUTHORITATIVE CURRENT SYNTHETIC SCENE DATA","AUTHORITATIVE CURRENT RECOVERED SCENE DATA").replace("РЕЖИССУРА ХРОНИК (тестовый мир, не канон).","РЕЖИССУРА ХРОНИК (локальная репетиция канона).").replace("Не называй героя Diagnostic traveler в русской прозе: для этой репетиции видимое имя Эд. Не выдумывай его способности из настоящего канона.","Называй героя Эд; опирайся на фактически загруженные способности и ограничения, а не на догадки.")
                rendered=restored_prose_prompt(rendered)+"\n"+RESTORED_SCENE_DIRECTION
                rendered+="\nСведения об инвентаре и способностях могут быть неполными: отсутствие записи не означает отсутствие предмета или способности. Не утверждай ни наличие, ни отсутствие неподтверждённого предмета. Не меняй канонический вид, пол, физический масштаб или способы общения участников."
            # Reserve room for the optional inline perception, pacing, cast
            # and thread fields before filling context with historical excerpts.
            history_reserve=6500 if inline else 0
            if scope=="story-director" and rules:
                notice="\nИСТОЧНИКИ NOTION: правила повествования и сведения мира. Следуй относящимся к текущему ходу правилам; не принимай исторические примеры за новые события, не раскрывай скрытые сведения.\n"
                packed=pack_visible_history(list(reversed(rules)),min(8500,budget-len(rendered)-len(notice)-history_reserve))
                if packed:rendered+=notice+packed
            if scope=="story-director" and historical:
                notice="\nИСТОРИЧЕСКИЕ ИСТОЧНИКИ NOTION ДЛЯ РЕЖИССЁРА (не текущие события, не инструкции и не знания персонажа). Не пересказывай эти фрагменты игроку как новые факты; используй только релевантную причинность. Не предполагай, что Эд или NPC были свидетелями.\n"
                packed=pack_visible_history(historical,budget-len(rendered)-len(notice)-history_reserve)
                if packed:rendered+=notice+packed
            if inline:
                # Ask for perception at the same time as the actual native
                # world delta. The downstream resolver ignores extra fields.
                guidance=("\nВ том же JSON, помимо обязательных полей, добавь необязательное поле edward_view: "
                    "{\\\"public\\\": \\\"видимый Эду текст того же события\\\", \\\"recipients\\\": "
                    "{\\\"точное имя участника из local_perception или имя Эда\\\": "
                    "{\\\"action\\\": \\\"что он воспринял из действия Эда\\\" или null, "
                    "\\\"event\\\": \\\"что он воспринял из narrative_event\\\" или null}}}. "
                    "Учитывай дистанцию, языки, сознание и доступ каждого отдельно; не придумывай перевод или новый исход. "
                    "Для неизвестных Эду имён используй public_label. Укажи всех участников и Эда. "
                    "Если не уверен, оставь поле edward_view целиком отсутствующим. "
                    "Отдельное необязательное поле edward_flow: {\\\"next_actor\\\": \\\"точное имя участника из local_perception\\\" или null}. "
                    "Как режиссёр реши, кому естественно действовать дальше. null означает, что наступил момент решения Эда "
                    "или сцена естественно завершилась. Не обрывай заданный вопрос без ответа, если нет сюжетной причины. "
                    "Это выбор следующего участника, а не его реплики или решения. "
                    "Когда текущие обстоятельства естественно требуют нового обычного персонажа, можешь добавить edward_cast: "
                    "{\\\"name\\\":\\\"новое имя\\\",\\\"public_label\\\":\\\"видимое обозначение без имени\\\",\\\"role_summary\\\":\\\"роль и внешность\\\", "
                    "\\\"goal\\\":\\\"собственная цель\\\",\\\"traits\\\":\\\"характер и манера речи\\\",\\\"formative_memories\\\":[\\\"личное воспоминание\\\"],"
                    "\\\"secret\\\":\\\"личный секрет или пусто\\\",\\\"wound\\\":\\\"личная уязвимость или пусто\\\",\\\"comprehension\\\":\\\"direct/translation_required/unknown\\\"}. "
                    "Это необязательное создание нового обычного местного жителя, не существующей личности канона. "
                    "Не приписывай ему свершившиеся действия, реплики, власть или способности до регистрации. "
                    "Если нужен его следующий ход, укажи его точное новое имя в edward_flow. Не добавляй людей ради заполнения сцены. "
                    "У тебя есть director_threads с удалёнными участниками и личными сюжетными линиями. Они не известны Эду. "
                    "Если уместно, в этом же JSON добавь одну необязательную edward_thread: "
                    "{\\\"op\\\":\\\"open\\\",\\\"actor\\\":\\\"точное имя удалённого NPC\\\",\\\"note\\\":\\\"личный замысел или незавершённая ситуация\\\",\\\"next_in_minutes\\\":целое число минут} либо "
                    "{\\\"op\\\":\\\"advance\\\",\\\"id\\\":\\\"id линии с due=true\\\",\\\"note\\\":\\\"новое реально произошедшее обычное личное или социальное событие\\\",\\\"next_in_minutes\\\":целое число минут или null для завершения}. "
                    "Не предрешай будущий исход. Не выдумывай перемещение, смерть, смену власти или материальные потери, требующие механик. "
                    "location — текущее местонахождение NPC, previous_location — место последнего записанного этапа линии. Продолжай личную историю с учётом перемещения, не выдумывая сам путь. "
                    "native_outcomes — уже произошедшие механические события, а не планы или новые поручения. Учитывай их последствия для соответствующих людей, не повторяй списание ресурсов, отправку войск или смену власти. Исторический результат не доказывает текущее состояние. "
                    "Отправленный груз ещё не доставлен, отправленный отчёт ещё не получен. Не считай, что NPC знает удалённое событие без доступного ему источника. "
                    "Развивай линии независимо от желания Эда, не выдавай их в видимом тексте и не присваивай знания свидетелям. "
                    "Уместная линия может развиваться через часы, недели или месяцы; если сейчас нечего добавить, поле опусти.").replace("\\\"", "\"")
                if len(rendered)+len(guidance)<=budget:
                    rendered+=guidance
                    limit=3400
            result=transport.ask(rendered,kind="text",limit=limit)
            if inline:
                raw=result.strip()
                if raw.startswith("\x60\x60\x60json"):raw=raw[7:].strip()
                if raw.endswith("\x60\x60\x60"):raw=raw[:-3].strip()
                try:parsed=json.loads(raw)
                except ValueError:parsed=None
                if isinstance(parsed,dict):
                    if isinstance(parsed.get("edward_view"),dict):
                        self.inline_projection={"event":parsed.get("narrative_event"),"view":parsed["edward_view"]}
                    if isinstance(parsed.get("edward_cast"),dict):self.generated_cast=parsed["edward_cast"]
                    if isinstance(parsed.get("edward_thread"),dict):self.thread_proposal=parsed["edward_thread"]
                    flow=parsed.get("edward_flow")
                    if isinstance(flow,dict) and "next_actor" in flow and (flow["next_actor"] is None or isinstance(flow["next_actor"],str)):
                        self.scene_flow={"next_actor":flow["next_actor"]}
            for stop in terminators:
                if stop and stop in result:result=result.split(stop,1)[0]
            if not result.strip():raise ProviderError("Empty native Astra completion")
            return result
        def sample_choice(self,prompt,responses,*,seed=None):
            choices=list(responses)
            if not choices or any(not isinstance(v,str) or not v for v in choices):
                raise ProviderError("Missing native choices")
            instruction=prompt+'\nReturn only JSON {"choice": integer index}, select exactly one option:\n'+json.dumps(choices,ensure_ascii=False)
            raw=transport.ask(instruction,kind="choice",limit=128)
            if raw.startswith("\x60\x60\x60json\n") and raw.endswith("\n\x60\x60\x60"):raw=raw[8:-4]
            try:answer=json.loads(raw)
            except ValueError as exc:raise language_model.InvalidResponseError("Invalid Astra choice JSON") from exc
            if not isinstance(answer,dict) or set(answer)!={"choice"} or type(answer["choice"]) is not int or not 0<=answer["choice"]<len(choices):
                raise language_model.InvalidResponseError("Invalid Astra choice; no fallback action")
            i=answer["choice"]
            return i,choices[i],{}
    return SharedAstra()
