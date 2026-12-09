# Native-first migration decision

User direction: make Concordia and Talemate the base of the Chronicles, rather
than layering their behavior on a custom SQL simulation.

The new foundation is the upstream Concordia Simulation, situated-in-time-and-place
GameMaster, native WorldState, Locations, GenerativeClock, Inventory, planning
agents and native sequential/simultaneous engines. It is assembled in
integrations/native_world.py without importing or calling Edward's legacy SQL
engine. Talemate will supply the native story/session, director, narration,
perspectives, summaries and presentation. Notion stays the source of canon.

Existing Edward database, source code and story checkpoint are preserved as
a migration source and fallback, not deleted or changed. No canonical state
is imported into the new base yet. In time, the old simulator can be retired
if parity is demonstrated. PostgreSQL may still serve as storage if useful,
without running the legacy SQL behavior simulation.

## Resource and world control

Concordia really provides all four core components. Its default clock,
location and world updates use model inference. Native Inventory has bounds,
integer constraints and an apply API; its automatic pre-resolution inference
can invent quantities and cannot by itself guarantee conservation across a
transaction. Therefore the native foundation uses that original inventory
with a read-only pre_act and explicit validated transfers via Inventory.apply.
Consent, physical contact, provenance, resource consumption, combat and
magic rules are not implemented by that transfer function. Do not equate
an LLM's utterance with a committed transfer.

## First acceptance gate

Run native tests for construction of a situated world, native inventory,
conservation and insufficient funds, independent native checkpoint restores,
and native simultaneous configuration. Also run upstream developer tests for
world_state and inventory. These tests are model fixtures, not proof of
real-model story quality or a complete native simulation loop.

## Migration order

1. Native simulation baseline and component tests.
2. Actual native play loop, player-only input boundary, deterministic or
   validated clock/travel and resource effects, private observations.
3. Native Talemate scene and narrative runtime with authoritative event handoff.
4. Read-only export and mapping of current Edward/Notion canon, including
   hidden NPC states, wounds, obligations, geography and active threads.
5. Replay a bounded set of representative scenes in the native base and
   compare with canon and rules. Cut over only after verification.

No new formulas for individual human motivations. Prefer native components
and small general constraints where the upstream behavior is insufficient.

Pinned upstream source: [Concordia world state](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/components/game_master/world_state.py),
[Inventory](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/components/game_master/inventory.py),
[Simulation](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/prefabs/simulation/generic.py).
