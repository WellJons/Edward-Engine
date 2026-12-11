# Astra — техническое самообслуживание (диагностический контур)

Актуально 11.12.2026. **Не новый движок, не новый каталог.** Используется существующий
`scripts.engine_capabilities`, оригинальные pinned Concordia/Talemate, и существующий
AstraClient. Astra может искать оригинальные возможности и генерировать изменения
адаптеров, но техническое решение пока не становится автоматически живой механикой.

## Контур

1. Сначала `catalog`, `astra-select`, `discover`, `inspect`, `astra-research`.
   Уже существующий адаптер предпочтительнее нового.
2. `astra-draft`: точный результат discovery, публичная техническая задача, явно
   выбранный adapter stem. Хост сам извлекает immutable upstream source и две
   committed target files из текущего Git HEAD. От Astra только JSON replacement
   двух точных Python файлов, с before hashes и regression test. Source budget,
   syntax, named test, exact revision/source/hash checks. Нет произвольной команды.
3. `stage-draft`: новый внешний detached Git worktree. Можно создать новый
   адаптер либо изменить существующий выбранный adapter + его тест.
   Нельзя изменить текущий checkout, каталог core gates, сохранения или main.
   При stale revision / изменении любого hash — отказ. Никаких импортов/exec.
4. Опционально `qualify-draft`: свежий Git archive точного base, те же два
   изменения; unit suite в доверенном локальном Docker image по immutable ID.
   No auto-pull, network none, read-only snapshot, unprivileged user, cap drop,
   resource/time/output limits. No mounts of .git, bridge, canon, user directory,
   Docker socket or credentials. Не запускать generated Python на хосте.
5. Native integration review, test of preservation of world/save/privacy, release
   promotion and rollback — **ещё не автоматизированы**. Успешный exit code
   sandbox-процесса не является доказательством безопасности или качества:
   generated tests могут обманывать. Не использовать контейнер как гарантированную
   границу безопасности; нужна отдельная доверенная среда/VM для особо
   недоверенного кода. Никакого автоматического пуша/установки.

## Команды (Windows PowerShell, пример после локальной установки)

Все private paths должны быть вне текущего checkout, вне игры и каталога bridge.
Папка `C:\EdwardDirector\technical` должна быть заранее создана. Не отправлять
в Astra канонический текст, ключи, базу, заметки, личные данные или секреты NPC.
Общий Astra bridge всё ещё не является доказанно изолированным. Использовать
отдельный технический контекст, только публичные исходники. Расход кредитов
возможен. Путь bridge — пример прежней установки пользователя.

```powershell
py -3.12 -m scripts.engine_capabilities catalog
py -3.12 -m scripts.engine_capabilities astra-research concordia --prefix "examples/adventure/" --topic "Find existing native latency metrics" --bridge "C:\EdwardDirector\bridge" | Out-File -Encoding utf8 "C:\EdwardDirector\technical\discovery.json"
```

Discovery должен содержать `packet.status=discovered_candidate`. Pending —
повторить ту же команду, не менять topic/offset без причины. Deferred — не
придумывать symbol. Новый stem ниже иллюстративен: сначала проверь существующий
adapter и убедись, что выбранная функция действительно нужна.

```powershell
py -3.12 -m scripts.engine_capabilities astra-draft --discovery "C:\EdwardDirector\technical\discovery.json" --adapter adventure_latency_observer --topic "Reuse exact native latency metrics in a small diagnostic adapter" --bridge "C:\EdwardDirector\bridge" --out "C:\EdwardDirector\technical\draft.json" --allow-credit-use
py -3.12 -m scripts.engine_capabilities stage-draft --file "C:\EdwardDirector\technical\draft.json" --workspace "C:\EdwardDirector\technical\candidate-001"
```

Повтор pending использует тот же deterministic request ID. Готовый JSON
сохраняется эксклюзивно, не перезаписывается. Worktree должен быть новым.
Содержимое Python пока недоверенное, поэтому не запускается.

Для optional sandbox нужен заранее установленный и доверенный Linux Docker
image с Python 3.12 и Git; команда `docker image ls --no-trunc` показывает ID.
Только локальный default Docker daemon (Windows named pipe / Unix socket).
Подставить полный `sha256:...` ID, не tag; image не скачивается автоматически.

```powershell
py -3.12 -m scripts.engine_capabilities qualify-draft --file "C:\EdwardDirector\technical\draft.json" --image "sha256:FULL_INSTALLED_IMAGE_ID" --out "C:\EdwardDirector\technical\unit-report.json"
```

Полный лог остаётся в private report, размер ограничен. Даже
`sandbox_unit_exit_zero` означает только успешный exit тестового процесса,
не native qualification. Этот sandbox монтирует clean Git archive, а не
поставленные оригинальные движки: отдельная native CI проверка обязательна.
Docker НЕ является обязательной зависимостью первого запуска сайта.

## Проверено

- 24f6a79: фактический Git worktree, resume того же request ID, редактирование
  существующего и подготовка нового файла, защита от stale source/changed hash,
  отсутствие исполнения generated Python. Engine tests Windows/Linux success
  https://github.com/WellJons/Edward-Engine/actions/runs/48820144587.
- a3a6a8b: sandbox command contract and fresh Git snapshot, отсутствие untracked
  private save, exact image ID, результат не разрешает live. Engine tests
  Windows/Linux success https://github.com/WellJons/Edward-Engine/actions/runs/48820867571.
  Сам Docker runtime и реальные ответы Astra на технические задания НЕ запускались.

Следующая фаза: реальный локальный agent rehearsal, проверенная интеграция
конкретного адаптера в существующий capability router, native tests, контроль
версии и безопасное переключение между сценами, rollback. Не создавать
новый каталог и не включать необязательные upstream features, которые не прошли CI.


## 0.24 — seal the candidate as an exact Git commit

After the existing offline unit-process qualification, `seal-draft` prepares
an inert local Git commit from the exact base and two draft files using a
temporary index, not the running checkout. It checks the unit receipt hash,
draft/base, exit status, exact parent and file contents. No hooks, branch
switch, remote push or live activation. The commit is unreferenced until
explicitly retained; the returned hash is not a permanent branch.
A successful unit-process receipt (even with a valid hash) is not authenticated
proof of execution or native compatibility. Before adoption, trusted review and
original-engine tests must examine the precise candidate commit; promotion and
rollback are still separate remaining work.

```powershell
py -3.12 -m scripts.engine_capabilities seal-draft --file "C:\EdwardDirector\technical\draft.json" --unit-report "C:\EdwardDirector\technical\unit-report.json" --out "C:\EdwardDirector\technical\candidate-commit.json"
```

See DEVELOPMENT_LOG.md for exact CI. No real generated-code native tests run yet.


## 0.25 — retain candidate for later native review

Use the existing CLI to retain the exact sealed candidate commit via a local
namespaced Git ref. This prevents ordinary Git garbage collection from
discarding the candidate between qualification steps.

```powershell
py -3.12 -m scripts.engine_capabilities retain-draft --file "C:\EdwardDirector\technical\draft.json" --unit-report "C:\EdwardDirector\technical\unit-report.json" --candidate "C:\EdwardDirector\technical\candidate-commit.json" --out "C:\EdwardDirector\technical\retained.json"
```

The exact parent, tree, two contents and bound receipts are rechecked.
No branch is advanced, no code executed, no remote pushed, no live
mechanic enabled. Existing trusted native test/integration review is still
needed. The root updater now supports selecting previously downloaded
official Git releases, but this is source-pointer rollback only, not automatic
promotion of untrusted Astra code or rollback of game data.
