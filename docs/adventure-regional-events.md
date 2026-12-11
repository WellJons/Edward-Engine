# Native offscreen regional crisis lifecycle (synthetic only)

The engine already uses Concordia Deep Time's original polity state, clock,
stock system, and `polity_crises` for famine/unrest. This patch does **not**
introduce another simulation, fabricated kingdoms, or a scheduler.

## Current pipeline

1. At a stopped Adventure checkpoint, `adventure_regional_events.scan_session`
   reads each synchronized native polity crisis report privately.
2. An event identity is derived from the native polity, crisis kind, and native
   location. Severity/detail changes keep that identity; a changing native
   countdown alone does not create duplicate history.
3. The next `adventure_agenda.discover` offers up to four transitions, including
   onset, changed details, resolution, or recurrence after resolution. No player
   action is consumed, and no new macro tick is invented.
4. `adventure_agenda.stage` verifies the exact saved report on a disposable
   restored checkpoint. It adds a hashed technical journal entry and a matching
   native world fact only on the candidate fork. The returned state still needs
   the existing director's independent review; rejected candidates cannot be
   accepted by `run_reviewed_sequence`.
5. Checkpoint restore reconstructs the last reviewed status and rejects a
   mismatch between the native world fact and private retained journal.
   Staging an unchanged crisis does not repeatedly add new entries.

## Knowledge boundary

- `regional_crisis_review` is a private technical kind, not a public
  `scene_resolution`, `npc_resolution`, or `arrival`.
- Its `offscreen_macro:` label is not a canonical Adventure map location.
- Neither Ed, nearby NPCs, nor the Talemate narrator learns about a remote
  crisis by reading the private journal.
- Delivery requires the existing explicitly mapped and authorized
  `MacroBinding.dispatch_polity_crisis` + `NoticeBinding` /
  `adventure_talemate_knowledge` path. A rumour remains an attributed claim
  rather than automatically becoming established truth.

## Qualification

- `tests/test_adventure_regional_events.py` checks independent region
  identities, onset, changed detail, resolution, recurrence, duplicate
  prevention, and tamper rejection with a deterministic fake native interface.
- `tests/test_adventure_regional_native.py` is wired into the pinned
  Concordia/Deep Time workflow to check actual native famine detection,
  director offering, candidate staging, checkpoint restore, and unchanged
  player state.

**Not yet qualified for production:** canonical polity mapping, real-world
minute/generation calibration, fully autonomous political decision-making,
reliable real-model regional NPC initiative, and final live story publishing.
All writes remain `scope="synthetic"` on disposable checkpoints. Live Notion
canon and the player's scene are unchanged.
