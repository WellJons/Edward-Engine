# Native Adventure as the migration base

The pinned Concordia source already contains a complete open-world interactive
fiction implementation under examples/adventure, in addition to the generic
components we previously assembled. Use the actual AdventureSimulation,
WorldLedger, StoryDirector, RosterManager, asynchronous engine, TopicBus and
HumanActComponent as the preferred base. The previous native_world adapter
is a component experiment, not the preferred runtime.

The original Adventure implementation includes authored WorldBible data,
NPC goals, formative memories, wounds, relationships, routines, factions,
secret truths and clues, storylets, time, spatial graph, player inventory,
off-screen events and hot/warm/cold NPC scheduling. Cold NPCs use cheaper
routine/coarse state, not continuous full LLM reasoning. Its player action
transport and browser server already exist. Its JSON resolution is generated
by an LLM; it is not a proof of physical correctness or perfect secrecy.

Concordia also supplies exact StockFlowLedger for production, inventory,
capacity, delivery latency and transfer conservation, NumericTime, programmatic
MarketPlace, and TopicBus with optional latency/drop/noise. Prefer these original
components when extending Adventure for large geography and resource accounting.
Do not start a parallel SQL simulation. These are currently separate upstream
components, not all integrated into Adventure.

## Actual entry point

From our integration branch with initialized upstream sources, run using the
Concordia environment:

    python scripts/adventure.py playtest --steps 8

This runs the upstream CLI, the upstream mock model, and a checked-in fictional
frontier test WorldBible; output is local, ignored by Git. It is not canon.
The upstream mock uses canned harbor-specific text even in a custom setting;
success tests execution, not writing quality. Optional local human play:

    python scripts/adventure.py server --model LOCAL_OLLAMA_MODEL

This starts the upstream browser server on 127.0.0.1:8766. No canonical data,
credentials or private NPC dossiers are passed. The stock UI/debug tools may
expose director state; do not make this a player-facing canonical service until
the visibility boundary is proven. Original human input tests verify exact
human responses and no model substitution at that boundary, not the complete
Edward agency contract. Canonical migration remains blocked.

The dedicated CI runs upstream story-state and director tests (including actual
headless playtests of two shipped worlds), human-input tests, conserved resource
flow tests and numeric time tests, then launches our fictional world through
the stock CLI. This is native execution with a mock model, no paid API or old
database. No real LLM, Talemate scene integration or canon migration yet.

## Next migrations

Map the private Notion canon and current checkpoint to WorldBible/WorldLedger,
not to public Git. Adapt player identity and guard against invented player
decisions in GM narration. Integrate exact stock-flow and time/route constraints
only as needed; use native pub/sub for offstage communication. Avoid Adventure's
default countdown/endgame and player inner voices forcing a single campaign arc:
Chronicles is an ongoing saga and Edward's choices remain the user's.
Adventure currently treats the world at local-room scale; multi-day journeys,
remote political change, battles and magic require appropriate configuration
and verification. Talemate will handle scene presentation, director/editor
support and filtered memories without a second authoritative story state.

Sources: [Adventure](https://github.com/google-deepmind/concordia/tree/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/adventure),
[pub/sub toolkit](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/contrib/pubsub/README.md).
