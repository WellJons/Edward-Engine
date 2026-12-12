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
