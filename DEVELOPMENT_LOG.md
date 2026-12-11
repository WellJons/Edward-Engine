# Хроники Эдварда — единый журнал разработки

**Обновлено: 11.12.2026.** Это первая точка входа для разработчика и ассистента в каждом новом чате. Журнал описывает код во ВСЕХ действующих ветках, а не только main. Не содержит секретов, приватных карточек и игровых событий.

## Правила продолжения

1. Сначала прочитать этот файл, затем STATUS.md, актуальный README нужной ветки и реальные последние коммиты. Сравнить ветки до разработки. Записи в старом README могут быть устаревшими.
2. Перед созданием функции проверить реализацию во всех активных ветках и оригинальных Concordia/Talemate. Если код существует, переиспользовать, интегрировать или исправлять; не создавать ещё один runtime, reviewer, archive, UI или реестр возможностей.
3. Вся разработка ведётся в main. Все прежние ветки объединены 11.12.2026; перед началом нового пакета сверять, не возникло ли новых уникальных коммитов. Старые ветки сохранены как история. Не создавать сайт, runtime или критик повторно.
4. После каждого значимого пакета изменений обновлять этот журнал: дата, ветка, SHA, файлы, результат тестов/ссылки, реальные ограничения и следующий конкретный шаг. Пользователь просит в каждом отчёте разработки указывать остаток процентов до первого локального теста и до канонической игры; это приблизительная инженерная оценка, не измеренная метрика. Не выдавать созданный код, fixture CI, реальную модель и каноническую игру за один уровень готовности.
5. Не публиковать частный канон в GitHub; не изменять историю/Notion/БД при технической репетиции. Для сцен сначала читать AI-runbook и Протокол ведения истории в Notion.

## Текущая точка: все ветки объединены

Merge commit [77d84f6](https://github.com/WellJons/Edward-Engine/commit/77d84f694a492692b197632a6f495f9063c13e42) имеет двух родителей: прежний main f623c50 и feature/local-web 1abbd3b. Перенесены 87 изменённых файлов (83 без пересечения, 4 согласованы). Git tree содержит 426 файлов/ссылок; проверено точное соответствие SHA всех непересекающихся путей кроме двух намеренно адаптированных CI workflow. Сохранены обе реализации native_turn и adventure_turn_review, включая remote prelude, preparation, world-only turns; каталог возможностей объединён до 41 уникальной позиции, тесты каталога согласованы. Непроверенные совместные remote prelude + preparation запрещены явно. Все три старые ветки имеют ahead=0 относительно main. Ничего не удалено и не переписано force push.

Существующий сайт: [local_web/README.md](local_web/README.md), запуск через local_web.launch. Оба режима сохранения пока остаются отдельными диагностическими путями. Merge исходников не равен завершению runtime-интеграции. Не запускать два хранилища одного мира одновременно; автоматический канон не включён.

CI объединённого коммита: [Engine tests](https://github.com/WellJons/Edward-Engine/actions/runs/48816243911), [Native Adventure](https://github.com/WellJons/Edward-Engine/actions/runs/48816243849), [Native Talemate smoke](https://github.com/WellJons/Edward-Engine/actions/runs/48816243978), [Native web publication](https://github.com/WellJons/Edward-Engine/actions/runs/48816243853). Engine tests завершились успешно (общий Windows/Linux CI). Дополнительно запущены [Local web browser](https://github.com/WellJons/Edward-Engine/actions/runs/48816243914), [Native continuous player loop](https://github.com/WellJons/Edward-Engine/actions/runs/48816243949), [Optional native capability qualification](https://github.com/WellJons/Edward-Engine/actions/runs/48816243873). На момент записи остальные шесть workflow ещё выполняются. Результаты проверять по ссылкам; реальная локальная установка и LLM пока не квалифицированы.

## Исторический снимок веток до объединения

| Ветка | Head / статус | Назначение |
|---|---|---|
| main | c24c793bdfdcd8850d0a13768f06cecf22bb612a | Native continuous, durable paired checkpoint, Astra, remote prelude, локальная рецензия и установка |
| feature/local-web | 1abbd3b7f57ba96b3a553b04f7c525875f0564c9 | Разработанный веб 0.21, более широкий web runtime, archive, planner, critic, canon transfer, native mixed scenes |
| feature/native-regional-crisis-lifecycle | 0 уникальных коммитов относительно main, 222 позади | Историческая ветка, изменения уже в main |
| integration/concordia-talemate | 0 уникальных коммитов относительно main, 235 позади | Историческая ветка, изменения уже в main |

На момент первоначального аудита GitHub compare main...feature/local-web: **diverged**, 396 уникальных коммитов web, 235 уникальных коммитов main. Общий предок ad5ec36f2c05e555412d3642cc0a2463e8b7fa85. Не трактовать «нет в main» как «не реализовано». [Сравнение веток](https://github.com/WellJons/Edward-Engine/compare/main...feature/local-web).

## Реестр реализации (что уже есть)

Статусы: **код** — найден в ветке; **fixture CI** — проверено с оригинальными движками/тестовыми моделями в заявленном сценарии; **не квалифицировано** — нет подтверждения на реальной модели/ПК/каноне. Никакая строка автоматически не означает production-ready.

| Контур | Уже реализовано / где смотреть | Проверки и остаток |
|---|---|---|
| Локальный сайт и чат | web: local_web/server.py, launch.py, static/index.html, app.js, style.css, world.js, ambient.js; пароль, LAN-режим, чат, атлас, энциклопедия, хронология, карточка Эда, оформление | Engine/browser CI на web head success; не развёрнут на ПК |
| Хранение/длинная история | web: store.py, archive_storage.py, archive_audit.py, reviewed_summary_catalog.py, integrations/adventure_history_selection.py; SQLite, экспорт, резервные копии, сегменты, exact-source retrieval, Talemate history/Chroma/layered selection | 0.18/0.19/0.20 fixture CI согласно local_web/README.md; лимиты отдельных компонентов сохраняются; не обещать бесконечный контекст |
| Автономные сцены без фальшивого действия Эда | web: local_web/native_continuation.py, native_worker.py, jobs.py, mixed archive, команда continue_world («Продолжай»); main: scripts/native_world_prelude.py, native_continuous.py, private remote initiative | web bbfeac0e Engine/browser/native success по журналу web; main native remote handoff success. Оба пути ограничены, нужны объединение и многократное автоматическое продолжение |
| Постоянный native цикл | main: scripts/native_continuous.py, core/native_session_store.py, native_archive_worker.py; web: native_worker.py, native_publication.py, store.py, native_smoke.py | main два хода/restore/idempotence/fixture bridge CI; web собственная SQLite publication. Не запускать два авторитетных хранилища одного мира |
| Astra | web: local_web/astra.py, astra_narrator.py, source_direction.py; main: providers/astra/native_scene.py, native_storycraft.py, style_feedback.py, client.py | fixture транспорт, public-only input, feedback; настоящий общий bridge не доказал изоляцию; не отправлять секреты |
| Режиссура и критик | web: native_planner.py, planner_queue.py, native_quality.py, quality_queue.py, quality_worker.py, world_review.py, world_review_queue.py, director_evidence.py, review_console.py, source_direction.py; main: scripts/native_local_review.py | web уже имеет раздельный world/quality critic и bounded repair; main local review test success. Сопоставить контракты, НЕ писать третий критик. Trusted approval всё ещё необходим в web; реальная модель не квалифицирована |
| NPC, эмоциональная память, развитие | обе ветки: integrations/adventure_*.py и native Concordia RosterManager/agenda; web: native_preparation.py, adventure_talemate_creator.py, adventure_personal_followup.py, adventure_preparation.py | web 0.21 native creator/arc/followup и private preparation; часть тестов success, финальное native расширение проверить по CI. Нет автоматического canonical spawn |
| Сюжетные арки | web: local_web/native_arc_catalog.py, native_planner.py, integrations/adventure_talemate_arcs.py; Plan/Beat, условные опоры, reconciliation | 4010a5b2 Engine/browser/native success согласно web README; не фиксированный сценарий |
| География/политика/армии/экономика/сведения | integrations/adventure_*.py, original Concordia, Deep Time, patches; web preinstall audit фиксирует используемые native APIs | Компонентные fixture тесты, но не полноценный канонический мир; проверять текущую маршрутизацию, не переписывать механики |
| Миграция канона | существующие capture_migration_source.py, prepare_migration_bundle.py, prepare_migration_plan.py, rehearse_migration_assembly.py, adventure_migration_session; web scripts/canon_transfer.py | подготовка/частичный экспорт и репетиции уже есть; не делать новую систему миграции. Не подтверждён перенос живой контрольной точки |
| Установка | main scripts/external_engines.py setup-local / preflight-local; web local_web/launch.py, scripts/saga_lab.py, saga_qualification.py, saga_world_qualification.py | main Engine tests + Native Talemate smoke для 07a884b success; полная установка и real model на ПК не выполнены |
| Каталог функций движков | integrations/engine_capabilities.py, scripts/engine_capabilities.py; web docs/preinstall-engine-audit.md (расширение до 34 зарегистрированных возможностей) | Не создавать второй реестр. Найденный API не значит вызов в живом runtime |

## 11.12.2026 — восстановление истории разработки

- Web 0.1–0.21 уже реализован в feature/local-web. [Подробный журнал версий](https://github.com/WellJons/Edward-Engine/blob/feature/local-web/local_web/README.md), [предустановочный аудит](https://github.com/WellJons/Edward-Engine/blob/feature/local-web/docs/preinstall-engine-audit.md). Последний head 1abbd3b: [Engine tests success](https://github.com/WellJons/Edward-Engine/actions/runs/48755146181), [Local web browser success](https://github.com/WellJons/Edward-Engine/actions/runs/48755146596). На этом SHA native workflow не возвращён; итог расширенного native preparation не считать подтверждённым без проверки отдельных SHA.
- Main: 156477f — remote prelude qualification. [Native Adventure](https://github.com/WellJons/Edward-Engine/actions/runs/48809334079), [continuous loop](https://github.com/WellJons/Edward-Engine/actions/runs/48808218226), [Engine tests](https://github.com/WellJons/Edward-Engine/actions/runs/48809334026) success согласно STATUS.md.
- Main: f7e17f9 — local narrative reviewer, 40909ba/5ff8891 — тесты, aa5ee57 — документация. [Engine tests 5ff8891 success](https://github.com/WellJons/Edward-Engine/actions/runs/48812498991). Перекрывается с web quality worker; дальнейшее развитие только после сопоставления.
- Main: c5fcff6/56f20df/07a884b — единый installer и preflight. [Engine tests](https://github.com/WellJons/Edward-Engine/actions/runs/48812569903) и [Native Talemate smoke](https://github.com/WellJons/Edward-Engine/actions/runs/48812569754) success на 07a884b; не доказывают запуск setup-local на пользовательском ПК.
- Ошибка предыдущих ответов: аудит только main ошибочно назвал web несуществующим. Исправление: данный журнал охватывает обе линии. Слияние выполнено позднее в 77d84f6; реальная модель не запускалась, канон не изменён.

## Следующая работа — порядок, не новый список фич

P0. **Проверить объединённый код и довести один рабочий путь запуска.** Merge всех веток уже выполнен. Закрыть возможные регрессии CI и согласовать использование web runtime/очереди, существующего main native_continuous, проверок и хранилища без дублирования мира. Не переносить уже перенесённые файлы заново. Не разрабатывать второй UI или критик.

P1. Повторить web browser, Engine tests, original native Adventure/Talemate, сквозной mixed world/human save/restore и Astra+critic gates на объединённом коде. Проверить предыдущие приватные модели на изоляцию, реальные ошибки, скорость. Установить на реальном ПК и запустить существующий сайт, не делать его заново.

P2. Существующий приватный migration pipeline: сверить точку истории, карты, персонажей, отношения, знания, неизменность старого канона; провести репетицию на копии. Только потом активировать каноническую локальную историю.

## Обновление журнала

Каждый следующий значимый пакет добавлять сюда краткой записью: дата, задача, ветка/SHA, файлы, проверено (точный CI/ПК), не проверено, следующий шаг. Актуализировать реестр при интеграции веток. Не заменять историю разработки общим обещанием или процентом готовности.


## 11.12.2026 — приоритет первого локального запуска и саморазвитие Astra

Автор уточнил: Astra должна сама находить, добавлять и редактировать полезные функции оригинальных движков после запуска, а не зависеть от бесконечной ручной разработки в ChatGPT. Это новое явное требование к техническому агенту, не разрешение на неограниченную перезапись запущенного мира.

Фактически уже есть: integrations/engine_capabilities.py и scripts/engine_capabilities.py — каталог 41 возможности, pinned discovery, inspect, astra-research, astra-select, qualify, отдельные stage adapters. Astra может исследовать оригинальный код, выбирать существующие адаптеры и запускать зарегистрированные проверки; текущие receipts явно automatic_code_changes=false, live_enabled=false. Генерация/редактирование и установка новых адаптеров самим агентом, устойчивое восстановление после ошибки и маршрутизация в web-runtime ещё не реализованы/не проверены как единый цикл.

Требуемый путь саморазвития: технический агент Astra на отдельном рабочем checkout/ветке, без доступа к каноническому архиву и ключам во время разработки; сначала поиск существующей функции/адаптера, затем при необходимости изменение минимального кода, тесты (unit/native/контроль сохранений и приватности), запись в журнал, резервная копия, установка проверенного обновления между сценами, возврат к предыдущей версии при отказе. Не давать агенту переписывать правила канона, сюжет, приватные знания или активные сохранения как побочный эффект обновления; разрушительные миграции и новые внешние разрешения требуют отдельного согласования. Не строить второй каталог; расширить существующий. Не требовать ручного запуска каждой технической операции пользователем.

Порядок до первого запуска:
1. Выбрать web launch как пользовательский путь; CLI — отдельная диагностика. Закрыть реальные блокирующие несовместимости, не наращивать отдельные механики. Не запускать два авторитетных хранилища одного мира.
2. Установить pinned engines через setup-local, проверить preflight, Astra bridge, модель/embeddings и реальную изоляцию; несколько тестовых ходов на сайте, включая continue_world, самостоятельность NPC, перезапуск, сохранение, отказ ошибочного черновика. Измерить качество и задержки. Устранить обязательные ручные подтверждения обычного хода с проверенным автоматическим рецензентом до канонической игры.
3. Использовать существующую приватную миграцию и сверить стартовый канон, репетиция на копии, резервная копия перед активацией.
4. Механизм безопасного саморазвития Astra развивать на основе existing capability discovery. Полнота всех необязательных upstream функций не является условием запуска песочницы. Для передачи самостоятельного обслуживания Astra нужна реальная проверка изолированного изменения, тестирования и отката кода.

Последняя проверка объединённого CI: Engine tests, Local web browser, Native Adventure foundation, Native continuous player loop, Native web publication — success. Optional native capability qualification — failure: pinned catalog и 9 других jobs success; audience-index 39 passed/1 failed (потеря общей записи при удалении summary); editor-checks 36 passed/88 failed. Эти два необязательных upstream режима не квалифицированы, не включать автоматически. Это не доказательство ошибки уже работающего web quality worker или exact-source archive. Ссылки: https://github.com/WellJons/Edward-Engine/actions/runs/48816243873 и соответствующие jobs 150092595348, 150092595366. Native Talemate smoke: success. Реальная локальная установка и LLM, полноценная каноническая игра остаются не проверены.


## 11.12.2026 — Web 0.22: подготовка локального запуска

- 4b19264, 192c4c8: существующий scripts.external_engines.preflight_local теперь поддерживает явно выбранные Python-пути, local_web.launch по умолчанию использует установленный .venv-concordia. Проверяет pinned engines, фактические interpreters, installed_profile всех настроенных локальных Ollama моделей и живой heartbeat существующего AstraClient до создания Store. Опция --check заканчивается до открытия базы, запроса пароля и запуска процессов. Никаких запросов генерации, установки моделей или изменений канона. Это проверка наличия, а не качество, изоляция или производительность.
- 5930d82, 03080f0: opt-in --auto-plan передаёт сохранённый план в существующий QualityQueue через прежний native_planner.accept с проверкой evidence/draft/arc/brief/continuity. Очередь привязывает critic profile, не повторяет inference при перезапуске. Только synthetic, не одобряет мир, не публикует сцену и не приписывает модели полномочий доверенного ревьюера.
- c5ae120: tests/test_web_launch_readiness.py; покрытие конфигурации, preflight без Store, stale Astra, точного plan handoff и остановки на изменённой evidence. e5fa88e: существующий native_smoke теперь использует opt-in handoff в настоящей native web fixture цепочке. a795625: local_web/README.md (0.22).
- CI: [Engine tests новых регрессий](https://github.com/WellJons/Edward-Engine/actions/runs/48818443739), [Engine tests общего среза](https://github.com/WellJons/Edward-Engine/actions/runs/48818561231), [Local web browser](https://github.com/WellJons/Edward-Engine/actions/runs/48818561098), [Native web publication](https://github.com/WellJons/Edward-Engine/actions/runs/48818561188). На момент записи выполняются; не считать прошедшими до фактического результата.
- Остаток: локальная диагностическая установка и проверка живого Astra/Ollama, окончательный trusted world/narrative review (проекции не покрывают весь checkpoint, не превращать model_pass в полное утверждение), реальные autonomous turns (adventure_agenda и world-only worker пока fixture-only), частная каноническая миграция, безопасный технический агент Astra. Не создавать новых движков. Канон не изменён.
- Приблизительная оценка после внесения кода, CI ещё не завершён: первый локальный тест 87% готов / 13% остаток; каноническая игра 71% готова / 29% остаток; Astra самостоятельное техническое обслуживание 40% / 60% остаток. Это ориентир относительно предыдущей оценки 85/70/40, не объективный подсчёт задач. Первый тест не зависит от всех необязательных upstream функций.
