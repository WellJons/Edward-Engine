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


## 2026-12-11 — capability broker for the existing Astra bridge

Astra can now request an existing capability before proposing new code.
The catalog has 16 source-pinned entries spanning Adventure, Deep Time
and Talemate. It distinguishes an existing adapter from an unintegrated
candidate. The native source inventory is paginated, read from Git objects
at the pinned commit, and inspects Python AST public symbols rather than
importing arbitrary code. It covers the selected engine component,
prefab, world and narrative directories, not every file in both projects.
A two-request research flow lets Astra select up to four paths from one
actual inventory page and then select an actual function/class/method
from inspected source metadata. An unregistered discovery is only a
candidate. Astra receives public technical descriptions, never private
world state. The existing bridge still has shared context; do not send
canonical or personal information through it.

Examples (run from the integration release; engine submodules initialized):

    python -m scripts.engine_capabilities catalog
    python -m scripts.engine_capabilities verify
    python -m scripts.engine_capabilities discover talemate --prefix src/talemate/agents/director/
    python -m scripts.engine_capabilities inspect talemate src/talemate/agents/director/auto_direct.py
    python -m scripts.engine_capabilities astra-research talemate --prefix src/talemate/agents/world_state/ --topic "character development proposals" --bridge C:\EdwardDirector\bridge
    python -m scripts.engine_capabilities astra-select progression --bridge C:\EdwardDirector\bridge --qualify

The qualification table contains 10 fixed original pytest suites or suite
groups. The model cannot specify imports, commands, executable paths,
test arguments or qualification status. A successful upstream test does
not prove integration. Qualification uses the installed engine-specific
Python, a disposable Git archive of the exact source, temporary HOME and
config/cache directories, import-origin check, restricted inherited
environment, and JUnit counts. It requires the already installed test
dependencies and never installs them. This is diagnostic isolation, not
an OS sandbox for untrusted code. Do not execute arbitrary model-generated
code, test against a live world, or expose local credentials. A failure
or skipped suite does not enable the feature. Unknown sources require a
reviewed integration change and actual tests before registration.

One registered executable route currently exists: local NPC initiative.
A trusted caller supplies the exact fixture checkpoint and confirms the
world-only boundary. The selected native adapter acts on a restored
disposable fork; the candidate needs the existing director review and
cannot publish, mutate the original world, or fabricate human input.
No dynamic live module installation or activation yet. In production,
Astra should use the existing registry and reviewed transactions, not
obtain broad shell access. Newly discovered mechanics should be integrated
and qualified in a dedicated release, then made available through explicit
typed operations. A separate private model context is still required for
canonical director reasoning.

Commits: 9e4c3570 (catalog, static inspection and bridge); f2b07157
(fixed qualification suites); 8752ea6c (research outside catalog);
1ca0fa92 (disposable original source and diagnostic reporting);
07c19660 (existing initiative route and native regression).
Previous a567de40 passed all four workflows. The initial candidate
qualification in Native Adventure 48607694766 passed; the added Talemate
candidate qualification in 48607694873 failed, so those optional features
remain unqualified. The revised isolated qualification and executable
route are under CI, not yet confirmed at the time of this entry.
No canonical scene, live database, PC installation or website changed.
