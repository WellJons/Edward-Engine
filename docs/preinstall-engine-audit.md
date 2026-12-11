# Предустановочный аудит оригинальных движков — 11.12.2026

**Статус: аудит исходников и маршрута выполнения; установка, игра и каноническая активация не выполнены.**
Ветка feature/local-web. История остаётся на новой сцене №294.

## Метод и границы

Сверены закреплённые Git submodule commits, рекурсивные деревья upstream
(без truncation), выбранные исходники и публичные символы, существующие
Edward adapters, web launch/worker/factory, миграционные модули, тестовые
контракты, AI-runbook и Протокол ведения истории в Notion.
В областях, выбранных для аудита, обнаружено 244 Python-модуля Concordia
и 244 Talemate (исключены тесты и __init__). Это перечень для поиска,
не утверждение о прочтении каждого из 488 файлов или покрытии всех API.
Новые зарегистрированные функции имеют точный upstream path/symbol.
Ни один candidate не считается активированным или прошедшим реальные
модельные испытания. Версии движков не обновлялись.

- Concordia: [d9024c0591384bc3d9434c3c709aeef562ea9973](https://github.com/google-deepmind/concordia/tree/d9024c0591384bc3d9434c3c709aeef562ea9973).
- Talemate: [1c38956cc390d7481181c20419d89254a4018c4d](https://github.com/vegu-ai/talemate/tree/1c38956cc390d7481181c20419d89254a4018c4d).
- Методика: [AI-runbook](https://app.notion.com/p/3c03ee8849b18191a57deb462bb9b916), [протокол](https://app.notion.com/p/3ba3ee8849b181f687cbd1aaae9b77dc).
- Существующие discovery/qualification: integrations/engine_capabilities.py, scripts/engine_capabilities.py. Каталог расширен с 20 до 34. Не создавать второй реестр. Старые capability selections с прежним catalog_hash должны быть повторно проверены, а не переиспользованы как новые решения.
- Лицензии: Concordia Apache-2.0; Talemate AGPL-3.0 согласно прежнему upstream review; проверить условия при распространении интегрированного приложения и сетевой эксплуатации.

## Что реально вызывает локальный сайт

launch -> native_worker -> native_turn.propose -> native_session_rehearsal
.initial/factory -> original Adventure play/restore -> world review ->
Astra source-only narrator -> planner/quality review -> original Talemate
Scene archive -> SQLite publication. Реальные model endpoints опциональны,
trusted approvals обязательны. Все эти ветки synthetic. Поставленная
галочка в тесте компонента не означает его вызов в launch.

| Область | Фактическое состояние | Что нужно сделать |
|---|---|---|
| NPC: Hot/Warm/Cold, memory, routines, GM | Native Adventure и Island emotional components реально смонтированы в диагностической factory; Oren hibernates. | Проверить переходы и географическую справедливость для десятков/сотен NPC, восстановление памяти после долгого отсутствия и отсутствие чужих знаний. |
| Автономное продолжение | adventure_agenda.run_reviewed_sequence, advance_world_step, stage_autonomous, approve_autonomous существуют. Ordinary web native_turn требует human action; publication schema завязана на player_action. | **P0:** настоящий continue-world route без фальшивого действия Эда, bounded sequence, review/commit, остановка на реальном выборе. |
| География, время, запасы, физика | RouteBinding, JourneyBinding, ResourceBinding, PhysicalBinding в initial; restore checkpoint. native_turn CLI принимает destination. | **P0:** web маршрутизация добровольного перемещения через reviewed destination, не через фиктивное движение в prose. Проверить реальные единицы, магию, восстановление, ранения. |
| Политика, война, снабжение | adventure_military, adventure_formation_travel, adventure_political, adventure_civilian_consequences, adventure_offscreen и agenda существуют. MacroBinding запускает фиксированный fire_and_iron fixture. | **P0:** интеграция по конкретным фактам канона и долгам, не случайная война. Не копировать экономику чужого сценария как наш мир. |
| Передача сведений | NoticeBinding использует original pubsub operators.transport; CourierBinding и import_disclosure существуют отдельно. | **P0:** сквозная доставка через реальный канал, индивидуальное знание, задержка, искажение, потеря, проверка после рестарта; без прямого чтения приватной карты. |
| Эмоциональное развитие | Island EmotionalExperience/Expression/WorkingMemory смонтированы, queue_reviewed_turning_point и stage_psychology существуют. | **P0:** связать подтверждённое восприятие с durable memory и последующим решением; не считать найденную функцию автоматическим применением к каждому событию. |
| Характер и разговоры | native conversational prefab adapter concordia_dialogue; Talemate CharacterCreator есть upstream. | **P1:** одно место для генерации NPC при реальном появлении, проверка источников, индивидуальные голоса и цели. Не дублировать акторов в двух GM. |
| Прогрессия и смерть | adventure_talemate_progression, adventure_successor, adventure_successor_session, adventure_talemate_successor. | **P0:** проверяемое обучение и переход к другому живому протагонисту, не автоматическая выдача способностей/жизни. В обычной web публикации не доказаны. |
| Арки и постановка | adventure_talemate_arcs использует Plan/Beat, compute_chunks/compute_arc_info. Web source-direction и strict quality используют другие bounded планы. | **P1:** единый private arc plan с earned anchors, пересмотр после решений игрока, не автоматический plan_expand_beats. |
| Рассказчик | Astra source-only bridge; standalone scripts/native_narrator.py использует native Narrator/Conversation/Editor/Summarize и ограниченный audience recall, отключает встроенный RAG. | **P1:** сохранить Astra как предпочтительный рассказчик, использовать native memory/editor только на detached approved inputs; native renderer как контрольный путь. |
| История и память | schema 3 segments, normalized SQLite, receipt index, source projection v3. Standalone native recall существует. | **P0:** снять логический cumulative prefix bottleneck через native history/knowledge adapters после сравнительного теста. Не уничтожать исходники и не отключать лимиты. |
| Перенос канона | scripts/capture_migration_source.py, prepare_migration_bundle.py, prepare_migration_plan.py, rehearse_migration_assembly.py; adventure_migration_session.open_rehearsal/restore_local. Новый canon_transfer — частичный raw export. | **P0:** использовать прежнюю проверяемую карту миграции, а не строить заново. Сверить exact 294 endpoint, 46 live actors, источники, личные данные, unresolved fields. Новый экспорт не заменяет existing capture contract. |
| Интерфейс и итоговая эксплуатация | отдельный LAN web, queue, archive, atlas, backup, model lab. | После интеграции: чистый checkout, pinned dependencies, fixture test, actual model lab, isolated rehearsal, затем канон. |

## Upstream возможности, найденные при чтении исходников

### P0/P1: память, знание и режиссура Talemate

1. [LayeredHistoryMixin](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/src/talemate/agents/summarize/layered_history.py):
   build/archive hooks, layers, chunking, token budgets, summary length check.
   Experimental. Подходит для рабочего контекста длинной истории; полная
   reviewed source chain остаётся отдельно. Проверить переход через segment.
2. [AudienceSummaryMixin](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/src/talemate/agents/summarize/audience_summaries.py):
   ensure_summary_views, queue_summary_views, repair_summary_views,
   invalidation при изменении perspectives. Приоритетнее общего пересказа:
   у двух персонажей должны быть разные доступные версии прошлого.
3. [AudienceMemoryMixin](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/src/talemate/agents/memory/audiences.py)
   и [MemoryRAGMixin](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/src/talemate/agents/memory/rag.py):
   Chroma audience index, cache/invalidation, semantic_context, direct
   semantic similarity или AI queries/questions. Наш standalone
   adventure_narrative_recall уже использует native Chroma, но не постоянный
   native audience index в web. Сначала сравнить exact recall, утечки,
   latency, русский поиск и восстановление; native mode/filters важны.
4. [select_character_history](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/src/talemate/knowledge/history_selection.py):
   native HistorySelectionPolicy, budget, source references, disclosure
   positions и summary coverage. **До дальнейшего наращивания собственной
   компрессии** проверить его как готовый selector на reviewed history.
   Нет права считать summary фактом или обойти actor eligibility.
5. [SceneDirectionMixin](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/src/talemate/agents/director/scene_direction/mixin.py):
   direction_history, budgets, turn balance, user agency metrics, context
   compaction. В отличие от deprecated AutoDirectMixin, текущий модуль
   выполняет actions через FOCAL. Не запускать второй управляющий loop;
   сначала detached direction proposals без исполнения. Важнее
   агентность Эда, чем встроенные эвристики количества реплик.
6. [DecisionChecksMixin](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/src/talemate/agents/editor/decision_checks.py):
   checks from WritingStyle, per-revision evidence and stale message
   guards. Без активного WritingStyle/checks возможен fallback на обычную
   revision. Нужен явный стиль Chronicles, source-bound edits only,
   сохранение verbatim NPC и независимый critic. Не заменяет весь world gate.
7. [CharacterCreatorMixin](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/src/talemate/agents/creator/character.py):
   generate_character_unified, generate_character_aspects, dialogue
   examples/instructions, goals, attributes. Fast mode объединяет аспекты
   в один prompt, может пропускать поля. Нужны обязательные поля
   reconstruction-ready карточки и проверки против канона.
8. [WorldStateReinforcementsMixin](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/src/talemate/agents/world_state/reinforcements.py):
   periodic tracked state, prepare/generate/apply, perspective entry.
   Только reviewed derived narrative state, не второй authoritative ledger.

### Concordia: автономный мир и нагрузка

1. [RosterManager](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/adventure/roster_manager.py):
   spawn_npc, hibernate_to_cold, rehydrate_from_cold, promote/demote,
   rebalance_tiers. Rehydrate restores state/memories, adds local
   catch-up events. Проверить доступность каждого catch-up лично
   персонажу. Native rebalance содержит hub preference и
   scenario-specific late-act/room heuristic: не переносить буквально.
2. [StoryDirector](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/adventure/story_director.py)
   и [StoryState/WorldBible](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/adventure/story_state.py):
   conditional Storylets, faction standing, clues/truths, warm moves,
   cold routines, frontier expansion, tension/acts/doom. Native
   director deterministic control, не новый LLM call на каждый clock
   hook. Применять условные возможности и последствия, не фиксировать
   финал/глобальный doom timer для всей саги. Truth vocabulary checks
   основаны на токенах, не семантическая проверка; тестировать кириллицу.
3. [Adventure-specific components](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/adventure/adventure_specific_components.py):
   FastSceneResolver, AdventureNextActing, Warm scheduler,
   FrontierArchitectPublisher и LatencyTracker. Для local performance
   использовать существующий tracker resolve/warm/frontier/control
   calls в lab; не добавлять второй профилировщик.
4. [Deep Time perception](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/deep_time/perception.py),
   [Deliveries](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/deep_time/components/deliveries.py),
   [Located news](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/deep_time/world/news.py):
   distance-dependent news, per-recipient topics, age/loss/noise.
   Использовать уже существующий NoticeBinding как основной транспорт,
   проверить native local_news для масштабного распространения сведений
   без двойной доставки. Не все знают всё в момент события.
5. [StandingOrders](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/deep_time/components/standing_orders.py):
   checkpointed adopted market-order reflexes. Полезно для рутин
   торговли и снабжения после mapping units, не для самовольной
   смены власти или назначения универсальных законов.
6. [EmotionalStance](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/contrib/components/agent/emotional_stance.py)
   и [formative memories](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/prefabs/game_master/formative_memories_initializer.py):
   emotion commitment from reasoning/observations и initialization.
   Сравнить с already mounted Island emotions; не накладывать обе
   emotional pipelines вслепую. Formative memory initializer только
   для новых персонажей и подтверждённых фактов; не переписывает канон.

## Порядок работ до установки

Не строить новые независимые симуляторы. Один оригинальный Adventure
как authority, Talemate как director-private planning, knowledge,
presentation and reviewed semantic assistance. Astra — narrator/selected
proposal role, не неограниченный исполнитель. Любой module discovery
не даёт Astra разрешения на изменение кода/установку.

1. P0: подключить **существующий** автономный agenda route к отдельному
   typed continue request; publication/restore без фиктивного player_action.
   Проверить genuine player boundary, private events, смерть/successor.
2. P0: проверяемая доставка, реакция/эмоциональная память, время/маршруты,
   ресурсы и уже реализованные макро-политические подсистемы. Не выдавать
   скрытые планы и не включать все расширения на каждом ходе.
3. P0: исследовать native audience summary/history selection/recall на
   тех же источниках, включить только успешно квалифицированные пути.
   Сравнить с SQLite index + existing recall, exact source identities,
   русский язык, stale/invalidation, knowledge leaks и latency.
4. P1: подключить native conditional arc plan, creator, editor checks
   на detached contexts; отдельные тесты на разнообразие NPC/тональность.
   Не активировать FOCAL actions напрямую или duplicate GM.
5. P0: переиспользовать прежний migration pipeline, карту соответствий,
   точную актуальную сцену 294 и relation-first источники. Не импортировать
   прежние отменённые сцены. Raw export не равно playable native world.
6. До реального запуска: исходный catalog verify, fixed upstream tests,
   full integrated native/SQLite tests и local preflight. После установки
   в отдельном diagnostic checkout: lab с реальными моделями, latency,
   isolation, human review. Live import только после этих проверок.
   Не объявлять весь движок или бесконечную сессию готовыми по fixture CI.

Вне первоочередной очереди: ComfyUI/TTS (presentation, отдельно по желанию),
полные климатические/эволюционные симуляции Deep Time без сюжетной нужды,
автоматические финалы и внутренние голоса, навязывающие игроку выбор.
Цель — не количество активных функций, а нужная история с причинностью,
индивидуальностью персонажей и приемлемой задержкой.

## Проверка каталога (перед установкой)

Существующий инструмент, из checkout с pinned submodules:

```powershell
python -m scripts.engine_capabilities verify
```

Примеры отдельных fixed original tests (в подготовленном окружении
соответствующего движка, не произвольные команды модели):

```powershell
python -m scripts.engine_capabilities qualify bounded-history
python -m scripts.engine_capabilities qualify audience-summaries
python -m scripts.engine_capabilities qualify scene-direction
python -m scripts.engine_capabilities qualify local-news
```

Source inspection и наличие test file подтверждены на pinned commits;
новые original suites не были запущены на компьютере пользователя.
Native capability integration и модельная квалификация — отдельные gates.
