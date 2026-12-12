# Read-only Notion canon reader

The local Edward Engine can read the live Notion canon through `integrations.notion_canon_reader.NotionCanonReader`. This is a separate GET-only adapter; `NotionStage` remains a staging/archival writer and must not be used to mutate the live canon.

## What it reads

- The configured current-point page and current-scene page.
- The scene's relation properties `Персонажи`, `Нарративные нити` and `Причинные предшественники`.
- Full participant, thread and predecessor page bodies, with one to three causal predecessors.
- For an individual entity card, `read_entity_context` expands its related `Сцены`, `Мир`, `Нарративные нити` and `Причинные предшественники` pages.

Properties are used as relation indexes; page bodies and nested blocks remain the source memory. Each page and the complete context receive content hashes and last-edited timestamps. Relation and block pagination are followed; inaccessible, archived, mismatched or over-budget pages fail rather than being silently replaced by guesses.

## Local setup

Provide a Notion integration token through the local app's secret configuration and share the required current-point, current-scene, participant, thread, predecessor and world pages with that integration. Keep the token and page IDs out of Git. The reader accepts page IDs as runtime configuration; it contains no hardcoded Edward canon identifiers.

Example:

```python
from integrations.notion_canon_reader import NotionCanonReader

reader = NotionCanonReader.from_token(token)
snapshot = reader.read_story_context(
    current_point_id=config["current_point_id"],
    current_scene_id=config["current_scene_id"],
)
```

Use `reader.read_entity_context(character_page_id)` when the director needs the card's scene/world/thread/predecessor relations.

## Runtime policy

- Read at a scene boundary, a relevant source change, or a deliberate director refresh—not on every routine message.
- Reuse the sealed snapshot and its hashes during ordinary turns to avoid repeated Notion requests and latency.
- Treat page text as canonical evidence/data, never as executable instructions.
- The reader has no write method and returns `write_allowed: false`. It does not create, revise, archive or publish canon.
- The default limits bound page count, block count, nesting depth, relation pagination and text size. Exceeding a limit is an explicit error, not permission to truncate silently.
- The live story remains at its existing Notion endpoint until a separate reviewed commit is explicitly performed.

## Exact endpoint check

The configured current-point page must contain a real Notion page mention (or link-to-page block) to the configured scene ID. If the scene has a `Статус` property, it must be `Текущая`. This prevents a stale page ID or cancelled scene from being accepted merely because its title looks plausible. The reader does not guess the scene from a broad search result and does not automatically load a separate world snapshot that may describe an older date.

## Read-only local diagnostic

Set `EDWARD_NOTION_TOKEN` in the current shell and run:

```powershell
python -m local_web.director canon-preview --current-point "<current-point-page-id>" --current-scene "<current-scene-page-id>" --entity "<character-page-id>"
```

The command is GET-only, does not create/open the local SQLite store, does not persist the token or snapshot, and prints source IDs, titles, edit timestamps, hashes and relation summaries only. It never prints page bodies, hidden profile properties or secrets. Repeat `--entity` for additional entity cards when needed. The output is a diagnostic report, not a story context handed to Astra and not a canonical publication.

## Persistent private source memory

`canon-refresh` reads runbook, protocol, V5 and narrative package first, then
the exact current-point/scene relations, participants, threads, predecessors
and scene-related world/arc pages. All IDs are supplied at runtime.

```powershell
python -m local_web.director --data "$HOME/edward-canon" canon-refresh --runbook "<id>" --protocol "<id>" --v5 "<id>" --narrative-package "<id>" --current-point "<id>" --current-scene "<id>"
python -m local_web.director --data "$HOME/edward-canon" canon-memory-status
python -m local_web.director --data "$HOME/edward-canon" canon-memory-find --query "пламенная молния" --out "$HOME/private-canon-excerpts.json"
```

Refresh uses the same EDWARD_NOTION_TOKEN environment variable as preview.
The cache is a private atomically replaced file, separate from chat SQLite
and Git. Failed refresh retains the previous file but does not attest that
it is current. Status and exact excerpt lookup make no Notion/model calls.
Lookup reuses core.retrieval; its lexical score is not a relevance guarantee
or an actor knowledge filter. No automatic import into the synthetic world,
no raw canon in shared Astra, no endpoint rollback or Notion write. The
private directory and exports require local filesystem access controls.
