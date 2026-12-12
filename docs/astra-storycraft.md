# Как учить Astra вести историю, не отдавая ей мир

Рабочий принцип: **сюжет создаётся решениями NPC, последствиями и каноническими фактами Concordia, а Astra превращает подтверждённое восприятие Эда в живые сцены**. Улучшение промпта само по себе **не обучает веса модели** и не создаёт независимый симулятор персонажей.

## Что уже подключено к постоянной сессии

- `providers/astra/native_storycraft.py` теперь использует оригинальные локальные `core.direction.director_brief` и `validate_direction`: каждый драматический акцент привязан к конкретному подтверждённому событию по ID и хешу. Никаких новых поступков, героев, слухов, смерти, побед и наград.
- `providers/astra/native_scene.py` добавляет к сцене `dramatic_direction`, последние три подтверждённых эпизода и до четырёх ранних реплик/поступков знакомых Эду NPC. Прежняя встреча — **источник**, не повод объявить обещание исполненным или узнать скрытые намерения.
- Правила подачи: **событие из глаз Эда**, осмысленные персонажи через уже сделанные поступки, минимум книжного пересказа, не навязывать похвалу герою, не делать неожиданный поворот без события, не превращать каждый ответ в клиффхэнгер. Спокойные сцены допустимы.
- Окончательный текст проходит существующий `review_draft`, а не становится настоящей историей сразу после генерации.

## Как Astra улучшает стиль на основании твоих оценок

`providers/astra/style_feedback.py` хранит в **приватной локальной папке сессии** только проверенные фиксированные категории. Сам рассказ, переписка, канон и закрытые NPC-досье в статистику обучения не копируются. После получения связанного с подтверждённым ходом **черновика** можно указать, что в нём не понравилось, даже если этот текст был отклонён. Положительные оценки разрешены только после отдельного независимого утверждения сцены:

**1–2: нужна коррекция:** `too_bookish`, `empty_phrases`, `forced_drama`, `flat_npcs`, `excessive_praise`, `slow_pacing`, `agency_violation`, `weak_consequences`.

**4–5: усилить удачное:** `good_dialogue`, `earned_tension`, `natural_rhythm`, `immersive_presence`, `meaningful_aftermath`.

Например, если Astra снова написала литературный отчёт и приписала невиданную драму:

```powershell
& .\.venv-concordia\Scripts\python.exe -m scripts.native_continuous --root .\external-runtime\native-continuous astra-feedback --request demo-001 --rating 2 --tag too_bookish --tag forced_drama
```

А если персонажи убедительно разговаривают и сцена «чувствуется»:

```powershell
& .\.venv-concordia\Scripts\python.exe -m scripts.native_continuous --root .\external-runtime\native-continuous astra-feedback --request demo-002 --rating 5 --tag good_dialogue --tag immersive_presence
```

Это **изменяет будущие инструкции Astra**, но не запущенный запрос и не веса нейросети. Негативная оценка отклонённого черновика не публикует его и не делает сцену каноном. Предпочтения суммируются по источникам, ограничены сверху и берутся только из локально проверенных записей. Каждая новая генерация замораживает предпочтения **перед** передачей в мост, так что повтор запроса не заставит Astra выдать другой текст из-за изменившейся оценки. Одну оценку одного запроса нельзя незаметно переписать.

## Что отличает хороший сюжет от красивого текста

1. **Причина и следствие.** Завязка должна вырасти из интересов и действий персонажей, а не из просьбы «сделать драму».
2. **Правдоподобное сопротивление.** Люди могут бояться Эда, презирать его, лгать, помочь или уйти — но только при установленных мотивах и обстоятельствах. Победа не заставляет толпу автоматически аплодировать.
3. **Сюжетные долги.** Песня певицы, обещания, обиды, заговоры, раны, ресурсы, политические последствия должны возвращаться **по настоящим событиям**, а не по произвольному решению рассказчика. Для канона они должны быть привязаны к источникам Notion и отдельным ledger/состояниям.
4. **Ритм.** Нельзя бесконечно нагнетать. После важного события бывает тишина, восстановление, обычная жизнь, а затем новая проблема, которую порождает сам мир.
5. **Агентность игрока.** Если Эд пытается сделать невозможное, движок его останавливает; Astra не превращает это в победу и не дописывает действие за него.
6. **Ограниченное знание.** План командира или предателя существует в закрытом состоянии, а Эд узнаёт о нём через признаки, диалоги, действия и подтверждённые сообщения.

## Чего эта работа пока НЕ доказала

- Реальная установленная Astra и её качество на длинной канонической игре не тестировались. GitHub CI использует фиктивный ответ по настоящему протоколу Astra.
- `core.threads` / `core.continuity` уже содержат настоящие форматы канонических обязательств, но **автоматическая миграция сюжетных долгов из Notion** в постоянную сцену ещё не подключена. Их нельзя заполнить домыслами.
- Автономные события мира из `adventure_agenda` существуют отдельно; их долговременное согласованное исполнение между каждым игровым ходом — следующий технический блок.
- Нужна проверка на реальной Qwen/Astra: разные настроения NPC, отсутствие утечки секретов, русский разговор, медленные сцены, последствия без сюжетной подмены. Самостоятельная Astra-проверка собственной прозы — не независимое доказательство качества.

## V5 battle performance contract

A scene directed with mode `battle` uses the existing native scene-quality pipeline, not a second combat engine. The director supplies an ordered `combat_performance` object:

- `exchanges`: one entry per observable exchange, each with an exact `excerpt` from the final draft, its `cause`, the opponent/ally `response`, and the resulting `spatial_change`.
- `combat_boundary`: an exact excerpt ending the final draft block, identifying where the current exchange stops and the next meaningful decision or pause begins.
- `battle_choreography`: an additional semantic quality judgment, separate from generic danger and causality.

The validator checks exact quotations, order, nonempty causal/response/spatial explanations, and the final boundary. The reviewer must still judge whether tactics, distance, stakes, damage, scale and individual reactions are believable. A passing schema is not proof of good combat writing.

Non-battle scenes do not receive this contract or extra review fields. No hit, wound, ability, resource cost or combat outcome is created by the quality gate. Physical outcomes remain subject to the existing reviewed PhysicalBinding/source rules; the player's major attack, target change, retreat and other deliberate choices remain player-owned.

## Astra battle delivery

The existing Astra delivery direction now selects `battle` only from an approved physical `scene_resolution` containing a concrete combat-action cue. Dialogue about a previous battle does not switch the current scene into combat mode. In battle mode, the existing `direction(view)` payload adds the battle choreography rules consumed by the Astra narrator: causal exchange, spatial continuity, felt but evidence-bound impact, independent group tactics, changing stakes, player agency and no invented outcomes. This is writing direction only; the native combat resolver and the post-draft V5 `combat_performance` review remain authoritative.
