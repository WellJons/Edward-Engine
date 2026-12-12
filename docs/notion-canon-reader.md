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


## Automatic historical recall and committed-scene publication

The director can call `local_web.canon_memory.recall_related(data, reader, cue)`
with the current story context or player input. It chooses actual relation
targets from mentioned or current character/world/thread/arc cards, shares
a bounded fetch budget across them, excludes future/noncanonical scenes,
and persists newly fetched sources in the existing private cache. The
existing exact local retrieval returns excerpts. This does not search the
entire workspace, infer character knowledge, or send raw canon to shared
Astra. Link order and lexical relevance are heuristic.

For local diagnosis use `canon-memory-recall --query "..." --out PRIVATE_FILE`
with the same data directory and token as canon-refresh. No page IDs need
to be selected per query.

The separate `integrations.notion_canon_publish.publish_pending_scene`
adapter consumes the original SQL committed/notion_pending receipt and
reviewed metadata via postgres_archive.stage_envelope. It writes the
existing scene schema: full prose, precise endpoint, knowledge/injury/world/
thread deltas, all seven delta groups in the body and actual relations for
characters, objects, threads, causal predecessors and arcs. The same durable
archive delivery mechanics use a dedicated destination outbox; staging
authorization is unchanged. Readback verifies the projected scene. Reciprocal
`Сцены` links are checked and added without dropping existing values if
possible; a one-way relation at the API's 100-item write limit is reported
unresolved rather than truncated. Use one canonical writer; Notion has no
atomic cross-page relation write. The existing pointer/status and character/
world/thread card state updates and canonical SQL acknowledgement are not yet
connected to this adapter. It must not be used as evidence that the actual
live story is playable. No canonical pages were written during development;
tests use fake data only.


## Reconcile a committed scene and resume from Notion

The director can now omit `--current-scene` during canon-refresh or
canon-preview if the current-point page contains a unique explicit active
scene paragraph. The active paragraph takes precedence over historical
page mentions. It uses the existing legacy heading or a managed active
point marker; no hardcoded canon page IDs.

`integrations.notion_canon_reconcile.publish_and_reconcile` reuses the same
durable scene outbox. The reviewed metadata and explicit per-card old/new
text deltas are bound to the committed receipt. For actual related cards,
it adds a receipt-addressed history note retaining old and new values,
updates only recognized existing fields, checks backlinks and promotes the
new scene/current pointer before demoting the previous scene. The rest of
the current-point page remains historical context. If a backlink cannot
be written without truncation, the current pointer stays unchanged.
The operator entrypoint is `local_web.director canon-publish-pending` with
`--world`, `--source`, `--point`, and `--review` (private JSON with
metadata and updates). Uses the existing database connection and
EDWARD_NOTION_TOKEN; no new model call or automatic authority to modify
the source. Notion writes are not transactional across pages: use a single
writer and retry with exactly the same reviewed plan. No automatic
generation of that plan, runtime scheduling, SQL acknowledgement, or
canonical live activation is claimed. No real scene has been published
during development.


## Whole-history recall

The SQL catalog is not a full-text archive: at the observed current #294,
only a subset of catalog scenes had imported bodies. The private director
now offers `canon-memory-recall --archive --query "..." --out PRIVATE_FILE`.
It resolves the actual scene data source from the current page, queries
every earlier row marked Канон (paged read-only query), ranks its title
and text properties, and fetches relevant full bodies on demand. The
private index and cached source pages are stored outside Git, separately
from the current-scene cache. On a new current scene or explicit
`--refresh-index`, only matching source IDs, order, status and edit versions
are carried forward; excluded pages are dropped. Routine cached recall
does not repeat Notion requests or invoke a model. This is metadata
search plus exact retrieval of cached/fetched bodies, not exhaustive
search of text that has not been downloaded yet. The method is available
to the director but not wired into the synthetic native launcher as a
canonical play mode.

The local API token and actual Windows runtime remain separate from
ChatGPT's connected Notion and GitHub tools. The connected workspace
schema was inspected; cloud API behavior of the local Python reader
still needs a real local test. No story pages or world state were changed.


## Prepared-scene historical context

The existing `integrations.postgres_context.load_prepared_context` now
automatically adds a private historical-recall supplement when configured
with `EDWARD_NOTION_MEMORY_DIR` (the existing refreshed private cache)
and `EDWARD_NOTION_TOKEN`. Explicit reader/data arguments are also
supported. The SQL prepared scene supplies the actual player input,
observer-visible reports and current source ID/order; current cast and
thread titles give context even for short replies. Only a bounded number
of new scene bodies are requested. At a genuine scene transition the
cache is refreshed once using its existing methodology and current-point
IDs; the exact active scene must agree with the database. A temporary
network failure during supplemental retrieval falls back to the same
anchor's cached history or reports that recall is unavailable. The SQL
source manifest and observer events are unchanged.

`context-rehearsal` reports aggregate recall counts when configured and
still rolls back world changes. No extra model call, no automatic export
of private historical excerpts to the shared Astra bridge, and no new
canonical play mode. Real local credentials and a successful full
live-model run are still required. The native synthetic launcher does not
invoke this SQL prepared-context function.
