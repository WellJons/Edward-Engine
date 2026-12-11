# Native character generation — Talemate + Concordia (main, synthetic)

Both engines already implement character-related capabilities. This
integration **calls the originals**, not a substitute LLM-only actor engine.

## Path A — individual from an approved world event

1. Adventure `WorldLedger` retains an actual scene, arrival, NPC or offscreen
   resolution. A trusted reviewer selects one source ID and exact digest.
2. `adventure_talemate_debut.prepare` creates a limited private brief:
   the exact source text, grounded location and a name-collision list.
   No other NPC's secret, private log, or whole world checkpoint reaches
   the model.
3. In a **fresh private Talemate Scene**, the original
   `CharacterCreatorMixin.generate_character_aspects` receives the original
   `CharacterGenerationRequest`. The built-in unified generation and
   fill-misses behavior propose name, description, attributes, dialogue
   instructions, examples and the individually requested goal/memories.
4. The output must be an actual `CharacterGenerationResult`, not arbitrary
   unaudited text. The adapter checks bounded attributes, goals, memories,
   name collision, proposal hash, scope and exact source.
5. The host privately transports the sealed proposal across the two
   pinned Python environments. `project_profile` derives the native NPC
   fields **verbatim** from the returned attributes. It does not silently
   invent a goal, place, history, faction or relationships.
6. Only the independent reviewer may invoke `stage`, which uses
   `adventure_npc_debut.stage` and **original Concordia**
   `RosterManager.spawn_npc(NpcRecord)`. The original NPC Sub-Mind council,
   memory, activation, cold hibernation and checkpoint restore take over.
7. Staging is private and candidate-only; no public story, player action,
   canonical database event or NPC identity may be published just from
   model generation.

Qualifying across both environments:
- `python -m scripts.native_debut_handoff --out native-debut-input.json`
  (in the pinned Adventure environment) produces an actual source.
- `tests/native_talemate_debut.py` runs in Talemate's original test
  environment with a controlled native API fixture and writes proposal JSON.
- `python -m scripts.native_debut_handoff --input native-debut-input.json --proposal native-debut-proposal.json --out native-debut-reviewed.json`
  verifies the original roster, saved individuality, stable player state and
  absence of duplicate registrations. These steps are wired into the
  existing **Native Talemate smoke** workflow.

## Path A2 — spontaneous native casting request from a resolved NPC

The original `WorldLedger.apply_delta` can produce a `spawn_npc`
request. The pinned `WorldLedger.pop_spawn_requests()` is the supported
native way to drain this queue, but the queue itself is **not part of
`WorldLedger.to_dict()`**. Without immediate handling, it is lost on
checkpoint/restore.

The existing `advance_world_step` now calls
`adventure_native_cast_requests.capture_resolved` after the original
NPC resolver has finished and before taking a candidate snapshot. It
requires exactly one retained native resolution caused by that actor,
the established same location and an unused requested name; it persists
the request and its exact source hash as a private `npc_cast_review`
receipt and native world fact. No person is created by the receipt.

`adventure_agenda.discover` reoffers genuinely pending requests, ahead
of endlessly eligible local initiative. The normal director sequence
**pauses** with `npc_generation_pending` rather than pretending an
unreviewed model biography is already a world fact. The Talemate
generation brief receives the native requested name, and a proposed
name change is rejected. Only independent review plus the original
Concordia `RosterManager` can complete the new individual's debut.

The queue is currently captured for original NPC world-only resolution
steps, not every possible player/resolver path. Its source entry must
still be retained; after the native 2000-entry journal rolls over, an
unreviewed request without the original causal source is blocked rather
than reconstructed as fiction.

## Path B — the original FrontierArchitect

The upstream `FrontierArchitectWorker.expand_stub_sync` already expands
a stub location and generates a resident NPC. `adventure_frontier_casting`
does not replace this. It only:
- offers an **existing, adjacent, unexpanded** location;
- stages native expansion and original RosterManager creation on an
  isolated checkpoint;
- rejects identity changes to established NPCs, player changes, unknown
  target rooms, more than one new resident and incomplete NPC motives;
- stores a non-narratable technical receipt pending review.

`adventure_agenda.discover` offers frontier expansion after local NPC
initiative, personal obligations, received news and regional crisis
bookkeeping. Reopening an already expanded location cannot rerun the same
option. The existing native FrontierArchitect Publisher may also expand
rooms through its own RESOLVE path; this adapter does not replace it.

Original engine capability lookup now includes **character-creator** and
**frontier-resident**, both bound to existing adapters and both disabled
for canonical activation. Astra may *discover* the capability but cannot
arbitrarily install, switch on or publish it.

## Important boundaries

This is implemented in repository `main` but not certified as a live
canonical player system. Talemate-created motives, formative memories and
secrets are **model proposals**, not proven world history. In particular,
a simple scene entry that happens to be near a person is not independent
proof of their biography. Native Frontier world expansion is currently
limited to **already mapped nearby stubs**; it does not simulate entire
countries, unseen births, or long-distance migration.

Still required: exact migration from Notion's reviewed geography and
historical actors; real local-model semantic checks; autonomous remote
regional casting from world consequences; enduring NPC lives through
weeks and years of independent events; production approval/publish policy.
Unit tests can pass even when those integration boundaries are unproven.
