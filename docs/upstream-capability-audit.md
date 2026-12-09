# Reuse map: pinned Concordia and Talemate

Source versions: [Concordia](https://github.com/google-deepmind/concordia/tree/d9024c0591384bc3d9434c3c709aeef562ea9973), [Talemate](https://github.com/vegu-ai/talemate/tree/1c38956cc390d7481181c20419d89254a4018c4d). This is a targeted source audit, not a claim that every feature has been tested.

| Upstream capability | Edward reuse policy |
|---|---|
| Concordia basic and conversational prefabs, associative memory | Existing native adapters; validated synthetic packets, tested with fixture LLM. |
| basic_with_plan and Plan component | Native planner adapter; carry private plan across revisions, never equate plan with action. |
| Sequential / simultaneous engines, questionnaires | Reuse execution modes after adapting authoritative event resolution and NPC roster; independent offstage actors can batch. |
| Situated / situated_in_time_and_place GM | Reuse interaction/location abstractions only; retain Edward clock, geography, movement, supplies and rules as single authority. |
| Formative memories initializer and two-stage persona generators | Generate distinct new NPC candidates; canon grounding and sealed identity review required. Never overwrite established characters. |
| Marketplace / inventory / payoff matrix | Reuse suitable mechanisms; marketplace prefab requires experiment-specific component and is not a complete economy. Edward remains authoritative for money and resources. |
| Dialogic and dramaturgic GM, SceneTracker, PlayerRoster, MakeObservation | Reuse scene and participant control where compatible; player controls only Edward; explicit audience, no parallel canon. |
| Talemate director, creator, conversation, narrator, editor, summarizer, world-state agents | Integrate native agents according to role, no independent world writes. Narrator adapter already exercised. |
| Character perspectives, knowledge rules, layered history, retrieval | Reuse as secondary narrative memory and filtered perspective, not authoritative proof of knowledge. Standard mode can leak thoughts; perspective mode depends on reliable LLM and extra requests. |
| Node editor, reusable modules, Jinja prompt manager | Reuse narrative workflows and project-specific voice/director instructions. |
| Scene revisions and replay | Useful for presentation/review; database and Notion must agree on rollback. |
| TTS, per-character voices, image generation | Optional presentation layers; not required for initial live engine. |
| Per-agent model clients and decision model | Route heavy planning and simpler tasks to suitable models, benchmark on actual hardware. |

## Integration priorities

1. Native planning with private plan persistence and revision validation.
2. Native simulation orchestration and agenda selection: bounded batches for offstage decisions and sequential resolution when actions interact.
3. Formative memory / diverse persona initialization, validated against world law and Notion.
4. Talemate native scene lifecycle, director, character perspective, layered summaries, review, archive handoff.
5. Existing physical/resource law integration and rollback tests; actual local model evaluation before switching main.

Do not reimplement every human motivation as a separate equation. Do not blindly run two authoritative Game Masters or infer that upstream provides a full fantasy economy, warfare, magic or political model. Full upstream test suites and real local LLM behavior are not yet verified.

Sources: [Concordia cheat sheet](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/CHEATSHEET.md), [Concordia components](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/components/README.md), [Talemate README](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/README.md), [Talemate knowledge](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/user-guide/world-editor/knowledge.md).
