# Chronicles — upstream-first capability map

Audit of the pinned repositories, 2026-12-10. This supersedes the older
capability map where Edward SQL was expected to remain the simulation authority.
Both full upstream checkouts are already linked as Git submodules. This is a
documentation and targeted source/test audit, not a claim that every source
file or model has been evaluated.

## Read the official manuals first

Concordia pinned guides:
- [Example catalog](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/README.md): all listed tutorials, simulations and games.
- [Simulation cheat sheet](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/CHEATSHEET.md), [prefab catalog](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/prefabs/README.md), [components](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/components/README.md), [engines](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/environment/README.md).
- [Editor/session commands](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/docs/editor-commands.md): project editor, prefab inspection, validation, save/load, pause/step, external CLI and runtime state. Developer-only; not a player privacy boundary.
- [Pub/sub toolkit](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/contrib/pubsub/README.md): time-delayed observations, imperfect channels, reflexes, simulated-time scheduling and balanced production.
- [Adventure](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/adventure/README.md), [Deep Time](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/deep_time/README.md), [Concordia Island](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/concordia_island/README.md), [persona pipeline](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/concordia_island/personas/README.md).

Talemate pinned guides:
- [Feature overview](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/README.md), [live documentation](https://vegu-ai.github.io/talemate/).
- [Director](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/user-guide/agents/director/index.md), [autonomous direction](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/user-guide/agents/director/scene-direction.md), [planning](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/user-guide/agents/director/planning.md), [summarizer](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/user-guide/agents/summarizer/index.md).
- [Knowledge](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/user-guide/world-editor/knowledge.md), [knowledge nodes](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/user-guide/node-editor/reference/nodes/knowledge.md), [shared world and episodes](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/user-guide/world-editor/scene/shared-context.md), [scene revisions](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/user-guide/restoring-scenes.md).
- [Node catalog](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/user-guide/node-editor/reference/nodes/index.md), [state scopes](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/user-guide/node-editor/core-concepts/states.md), [decision model](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/user-guide/app-settings/decision-model.md).
- [Model expectations](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/getting-started/model-expectations.md), [Model Testing Harness](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/user-guide/clients/model-testing-harness.md).

## Concordia: choose reusable subsystems instead of copying every example

| Native implementation | Reuse for the Chronicles | Limits / status |
|---|---|---|
| Adventure: WorldBible, WorldLedger, StoryDirector, RosterManager, FastSceneResolver, HumanActComponent | Primary local simulation and authored world schema; dynamically active NPCs, personal histories, factions, scene beats, human player | Native playtest verified with mock. No actual canon imported. Route and stock adapter tests passed independently; guarded full play loop not verified. Adventure has countdown/endgame, global rumor channel and optional player sub-minds; adapt for ongoing saga, private information and player agency. |
| Adventure author_world and evaluate_run | Draft world candidates, synthetic playtest archetypes, evaluate consistency and varied exploration | Keep canon source-backed; generated material not automatically canon. Mock metrics do not prove creative quality. |
| Deep Time: Civilization, Settlements, Trade | Macro population, food, production chains, towns, roads, market orders, shipping, delayed prices; autonomous polities | 41 native tests passed on 4f8f2436; time scale and grid not yet adapted. No transfer of its technology tree, ecology or political canon. |
| Deep Time WakeUps / EntityScheduler / NumericTime | Wake distant important actors for relevant events and reconsideration deadlines | Avoid updating every king/NPC every minute. Native event semantics; coordinate time authority. |
| Island ESA (Enacted Self Agent) | Working memory, emotion appraisal, expression rules, periodic self-perception and nightly formative reflection | Native emotional mechanism, not guaranteed emotional depth. Modern context and fixed two-hour tick must not overwrite saga rules. |
| Island rational / minimal / entity | Different decision styles and cost tiers | Do not reduce distinct characters to one universal personality or assume low-cost agents are always safe. |
| Island persona pipeline | Seed demographics, unique names, sampled traits, worldview and chronological formative memories for genuinely new NPCs | 1,000 bundled modern personas are test data, not fantasy canon. Use grounded medieval distributions and roles; never regenerate established characters. |
| Island co-location, conversation director, fixed clock and GM switching | Actual local encounters, private conversations, daily life, households, work and social events | Adapt scene/time granularity; no modern social media or default banking policy in saga. |
| Island Simulation Studio / atlas | Director-only debugging, memory inspection, map and replay | Omniscient interface not player-safe. |
| StockFlowLedger / Marketplace | Numeric stock conservation, recipes, capacities, shipments, market clearing | ResourceBinding tests passed; not automatic authorization from narrative text. |
| TopicBus / SimTimeScheduler / Transport | Provenance, delayed reports, message loss and noisy observations, saveable operator state | Topic visibility and witnesses require explicit access; no guaranteed physical messenger simply because a message is delayed. |
| resource_dilemma | Competing claims on fisheries, irrigation and common land | A research scenario, not general political law; election option must not become default monarchy. |
| state_formation | Elders negotiating defensive treaties and distributing time between farming/training/leisure | Scenario-specific payoff and defense logic; not a ready war engine, monarchy or dynasty system. |
| social_deception | Distinct private/public knowledge, hypotheses, secret roles, false testimony and bluffing | Game-specific state machine, roles and win conditions are not saga rules. Prefer reusable epistemic components, not fixed good/evil factions. |
| general_store | Investigation, staff dynamics and social manipulation | Example only; candidate for testing noncombat arcs. |
| haggling / haggling_multi_item | Multi-party price proposals and acceptance | Reuse transaction contracts; do not model every human motive as payoff. |
| labor_collective_action | Employer/workers conflict and labor allocation | Adapt to actual guilds, feudal/customary institutions and coercion. |
| signaling / pub_coordination / reality_show | Social status, coordination and negotiated tradeoffs | Narrow research games; low integration priority, not required runtime. |
| social_media | Asynchronous public forum | Use historical communication analogues only; not a modern online network in fantasy. |
| conversation_with_ai_companion | Goal-driven conversation | Not a world foundation. |
| tutorial/alice/dialog/selling_cookies/marketplace/questionnaire/actor_development notebooks | Development examples and reproducible scenarios | Reference only. No duplicate runtime. |
| MCP tool use example | Model tool invocation | Use explicitly authorized tools, do not expose credentials or unrestricted world writes to agents. |

## Talemate: story runtime rather than bespoke prompt machinery

| Native feature | Reuse | Important boundary |
|---|---|---|
| Shared World & Episodes | Persistent lore, selected character attributes, static history and new scenes inheriting clock | One shared context per scene. A shared entry can override a private entry of the same ID. Shared context is not automatically rewound with scene revisions. |
| Character Perspectives and Knowledge | Per-character passage views, disclosures, audience summaries, access-restricted memory | Mode chosen before history; old scenes cannot simply be converted. Missing/invalid views stop dependent generation rather than using full reader text. Needs reliable structured model output; common-sense analysis is not proof of facts. |
| Knowledge nodes | CharacterKnowsEntry, CharacterKnowledge, Grant/Revoke or AddDisclosure, visibility and static history audience | Prefer explicit known-audience and disclosures from world evidence; not the same as making every character omniscient. |
| Summarizer layered history and context investigation | Context compactness and causal retrieval | Deep investigation is experimental and can add many calls or irrelevant context. Keep exact original scenes and evidence in Notion, never discard them because a summary is short. |
| Scene revisions and replay | Fork at a saved passage without deleting existing saves | Scene-local snapshots only; shared world files retain current state. Coordinate native world checkpoint before publishing/rollback. |
| Director planning, autonomous scene direction, scene phase/intention | Active narrative pressure, setup/payoff, scene direction | Autonomous direction documentation strongly recommends 100B+ reasoning models; do not assume smaller Qwen can run it reliably. Plan output is not an authoritative world event or a player decision. |
| Creator, conversation, narrator and editor | New character candidates, dialogue, narration, cleanup | Narrator smoke test passed using mock response; keep model roles distinct, don't let an editor invent outcomes or change the player's action. |
| Node editor | Built-in graphs, state scopes, scene lifecycle, history, validation, generation and reusable modules | Use native graph APIs rather than a second Python scene engine where appropriate. Preserve one player-input authority. |
| Decision model | Faster routing/checks to avoid unnecessary expensive calls | Separate provider (OpenRouter or SystemOne compatible), not arbitrary Ollama endpoint by default. Optional. Do not send private canon externally without approval. |
| Per-agent clients and scene overrides | Small model for simple tasks, capable model for reasoning | Test each actual model and provider. |
| Model Testing Harness | Six native minimum-viability checks: instruction, structured data, dialogue, narration, function calls, problem solving | Actual model tests still pending. Harness disables knowledge effort; passing it does not prove perspective analysis or story quality. |
| TTS / visuals / scene assets | Later presentation features | Not required for first canonical play; no paid services assumed. |

## Proposed integration contract (one world, not multiple competing stories)

- Adventure owns fine-grained actor and scene state. Use its native resolver
  plus verified generic laws. Reuse Island agent components inside the same
  actor identity and knowledge boundary, not a second town with a duplicate Ed.
- Deep Time is a candidate macro layer: configured populations, stocks,
  production and polity wakeups. A single shared time mapping and event IDs
  must exist before it can affect Adventure. Do not maintain duplicate numerical
  balances between layers. The macro agent must not impersonate a local NPC.
- Talemate consumes approved visible events, maintains scene perspectives and
  narrative continuity, and produces prose. Its autonomous director may suggest
  pressures but may not introduce committed contradictions or play Edward.
- Notion preserves canonical sources, history, relationships, exact scenes and
  corrections. Keep private migration files outside public Git.
- All persistent runtime snapshots need one coordinated revision. Shared context,
  resource shipments, topic deliveries and private memories must restore together
  before canonical rollback can be enabled.

## Acceptance and test inventory

Confirmed at 4f8f2436: all three CI workflows passed; 141 native Adventure/
Concordia tests, four resource-binding tests, four route-boundary tests and
41 native Deep Time tests. Earlier isolated Talemate narrator tests passed.
Real model generation, macro/local integration, complete checkpoint restoration,
remote agency and canonical play are not confirmed.

The new audit workflow exercises original Island ESA and async day/night
tests with dummy embeddings and mock model, original pub/sub simulated-time
and transport tests, and an original Deep Time fire_and_iron scenario. A
separate existing Talemate workflow is expanded to upstream knowledge/perspective,
memory and revision tests. Those new results must be checked before being
described as passing. No credentials, real models or canon in CI.

## Priority after audit

1. Confirm upstream test suite outcomes; choose Island ESA components for
   character differentiation, Deep Time economy/wakeups for macro events,
   and Talemate native shared world/knowledge/revision APIs.
2. Run native local world and macro world with a common clock on synthetic data;
   integrate event transport and scheduled travel without direct cold teleports.
3. Build a single native session checkpoint, world-to-perspective handoff and
   explicit player-only boundary; verify failures and rollback.
4. Qualify actual local LLM using shipped harness and multi-actor/private
   perception, long-context and narrative rubrics. Benchmark actual hardware,
   not model parameter count alone.
5. Read private Notion canon and legacy state; map existing characters, laws,
   events, obligations and locations without inventing unknown values. Replay
   representative scenes, compare source facts and perform cutover only after
   parity. Legacy SQL stays a read-only migration/fallback source for now.

Do not turn this audit into a requirement to integrate every demo. Prefer a
small number of native components with tested responsibilities.

## First expanded audit results (f5c9ecf9)

- 40 original simulated-time and transport tests passed. The native Deep Time
  fire_and_iron scenario completed six mock-model ticks with three polity
  agents, production and a saved diagnostic report. No macro/local integration.
- Talemate: two native narrator adapter tests and 28 original perspective,
  memory, revision and harness-configuration tests passed.
- The three original Island E2E tests were skipped (not passed): the pinned
  checkout does not contain its separately shipped Brecksville cohort. That
  dataset is not needed for a fantasy population. Add a direct native ESA test
  with two independent synthetic agents and verify emotions and memory state;
  this does not establish full Island day/night simulation or model quality.


## Physical integration reuse audit (2026-12-10, follow-up)

Do not treat the absence of a full fantasy combat system as absence of
reusable mechanics. The pinned source review identified these exact native
entry points; prefer them over new implementations:

| Pinned native code | Actual reuse in the diagnostic profile |
|---|---|
| `concordia/components/agent/report_function.py` | Own current physical condition in the original NPC prompt |
| `examples/adventure/adventure_prefab.py`, `concat_act_component.py` | Original NPC prefab, private decisions and exact CHOICE response |
| `concordia/contrib/components/game_master/stock_flow_ledger.py` | Existing native stocks, Recipe costs, equipment transfer and availability |
| `concordia/contrib/pubsub/reflexes.py` | Actual ReflexSpec/Reflexes dispatch for authored perceived cues without model calls |
| `concordia/components/game_master/make_observation.py` | Existing directed ObservationQueue/MakeObservation, followed by native NPC observation/memory |
| `concordia/components/game_master/event_resolution.py` | Available model-based event resolver; not yet integrated for physical draft adjudication, cannot independently enforce source-backed effects |
| Talemate `src/talemate/agents/director/modules/roll-dice.json` | Available native gameplay dice graph, not used as default combat law |

The custom PhysicalBinding is the adapter for established source-backed
abilities, restrictions, one-shot human authority and receipts linking
attempt/reaction/outcome/injury/witness. It is not a replacement NPC engine.
Exact actor-pair interaction rules are diagnostic examples, not a plan to
author every possible character pair. Before scaling, investigate generic
source-grounded conditions and native event-resolution hooks; retain
deterministic validation and use model proposals only as proposals. Do not
predefine every technique matchup or use a universal numerical power score
as a substitute for canon. Actual source hash validation, autonomous
sensory geometry, temporal ordering, death lifecycle and live real-model
qualification are still open. See [physical integration](adventure-physical.md).
