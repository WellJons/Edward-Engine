# Native new-NPC debut (synthetic rehearsal)

The original Adventure `NpcRecord` automatically synthesizes the character's
three inner Sub-Minds. The original `RosterManager.spawn_npc` owns the
formation of a live actor, personal memory seeding, HOT/WARM/COLD
allocation, hibernation, rehydration and native checkpoint serialization.

`integrations.adventure_npc_debut.stage` now mounts these existing
mechanisms into Edward Engine's approved-source workflow. It does *not*
create a parallel character simulation.

A trusted director provides (a) one existing exact reviewed causal source
from an actual scene, arrival, NPC resolution or offscreen resolution, and
(b) a reviewed individual character profile authored using the existing
generation system (e.g. Talemate) or source materials. The record includes
name, role and appearance, immediate personal goal, distinctive voice/
temperament, personal memories, relationships, faction, private secret,
wound, and established location. Every required field is bounded and
validated. Unknown geography, faction or invented relationship targets are
rejected rather than silently made canonical.

The adapter restores the stopped synthetic checkpoint on a disposable fork
and calls **original** `sim.roster.spawn_npc(NpcRecord(...))` rather than
writing `world.npcs` manually. Then native `sim.all_engine_entities()`
refreshes the simulation's registered actor wrappers. The candidate must
be independently reviewed before anyone publishes a resulting scene. It
keeps the original player's position, decisions and inventories untouched.

The world records only an opaque native fact and private
`npc_debut_review` journal receipt. The narrator is not told the new NPC's
secrets by default. Names and ranks should become visible organically
through real interactions and other people's actions, not a floating
character dossier.

Tests:
- `python -m unittest discover -s tests -p test_adventure_npc_debut.py -v`
  validates strict candidate shapes without loading either engine.
- `EDWARD_REQUIRE_NATIVE_DEBUT=1 python -m unittest discover -s tests -p test_adventure_npc_debut_native.py -v`
  uses a pinned native fixture to test actual roster creation, original
  Sub-Minds, checkpoint restore, and nonduplication.

**Open integration boundary:** automatically dispatching Talemate's
`CharacterGenerationResult` into a trusted reviewed Adventure profile,
conflict resolution against living Notion canon and existing regional
actors, budgeted auto-activation of new actors from the world's own
unscripted events, and real-local-model acceptance. There is deliberately
no canonical spawn or automatic promotion here.
