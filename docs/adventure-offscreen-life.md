# Autonomous lives outside Ed's perspective (main, synthetic-only)

This module set extends the **existing pinned Concordia Adventure** engine,
not a new social simulation. Existing `NpcRecord` stores identity, traits,
relationships, goals, private wounds/secrets, native Sub-Minds and personal
HOT/WARM/COLD lifecycle. Native storylets, stock ledger, routes, clock and
Talemate's original development system provide the only sources of change.

## 1. Local/remote action fairness

- `integrations.adventure_world_initiative.opportunities` reads only already
  **live** HOT/WARM original roster actors. Dead, COLD, transit, locationless,
  unavailable, or player-controlled actors are excluded.
- Explicitly addressed / personally salient HOT actors receive priority.
  Otherwise sort by native `last_active_tick` across HOT and WARM. Stable
  tie-breaks are player-local HOT first and actor name. After a foreground
  turn the original native clock/tick advances, so an older WARM actor can
  get their turn; no new speculative NPC scheduler is kept.
- `adventure_agenda` exposes the same original native `advance_world_step`
  for either local or remote initiative. The original model calls and
  `StoryDirector.choose_warm_move` select behavior. Edward supplies no
  prewritten reactions to actors.
- Patched native guarded WARM resolving uses `RouteBinding.resolve_warm`
  and `adventure_offscreen.resolve` before it could create original
  freeform rumors or adjacent visual traces. A **proposed** or deferred
  action is not automatically a world fact.
- An independently reviewed remote outcome must stay hidden from Ed.
  The original directed courier/notice delivery path is required for
  another character to learn an attributed historical report.

## 2. Individual change after actual remote actions

- The native WARM resolver may fire a trusted scoped, causal
  `edward-offscreen` Storylet. A verified `offscreen_resolution` is an
  authentic first-person experience **only for its own actor**.
- `adventure_offscreen_development` offers the source only if the
  native storylet truly fired and its changes, resource transfer, political
  or shipment effect was recorded. Mere `offscreen_intention` is excluded.
- The original `adventure_talemate_progression.prepare` may pass that
  exact source to Talemate's personal development, with the NPC's own
  history and capabilities. The model **proposes** potential beliefs,
  commitments, or relationships; it cannot grant powers or alter other
  personalities.
- Existing independent review determines whether a specific earned
  subjective change is committed to this NPC's original memory, or marks
  `no_durable_change`. The latter closes only this source, not all future
  growth. Both survive a checkpoint.
- No global mental traits table or personality formulas were added.

## 3. Future native world event boundary

- `adventure_world_clock.due_candidates` finds original
  `edward-timed` one-shot Storylets already in native StoryState, with a
  grounded location, preconditions that are **currently** satisfied, and
  a scheduled due minute in the next 60 original world minutes.
- On a **chosen** `continue_world` boundary, the host may stage an exact
  interval to one such deadline. Original `WorldLedger.advance_clock`
  and `StoryDirector.on_clock` run; the selected native event MUST fire.
  Otherwise the disposable fork is rejected.
- No invented wait/action for Ed, global end-of-story countdown, automatic
  knowledge transfer or separate clock is permitted.
- Like every other option, this is a private candidate until independent
  review. The branch does not advance merely because real wall-clock time
  passed while ChatGPT was closed.

## 4. Scheduled native NPC journeys

The original `JourneyBinding` already contains native `SimTimeScheduler`
callbacks, checkpointed transit records, road closure/resumption,
route-leg duration, and optional conserved stock costs. These behaviors
are not replaced.

`adventure_journey_arrivals` lets the host offer a real **remote**
arrival already present in that original journey scheduler. It checks
the actual actor in the isolated transit location, original directed
route, arrival time, destination and still-open road. A blocked trip
does not appear as a completed arrival. If the original clock has a
known earlier authored deadline, that must be considered first.

The selected arrival is run on a disposable restored checkpoint with
`advance_world_step(minutes=due-now)`. Actual native scheduler callbacks
must put every same-minute traveler at their established destination,
with the native arrival trace; otherwise the proposed fork is discarded.
The actor never teleports directly via an Edward API. Simultaneous
arrivals are grouped so one fork does not smuggle an unrelated arrival.
No fake player choice or automatic knowledge transfer is permitted.

`adventure_agenda.discover` offers a near-due arrival ahead of routine
local work; a more distant arrival is available to an explicitly
choosing trusted host. A journey arriving in Ed's current location
remains excluded from this **offscreen** path: such an event requires
ordinary witnessed-scene review.

Native test: `test_adventure_journey_arrivals_native.py` (original
scheduled departure, saved in-transit actor, arrival, independent
restore, closure/resume, no player rumor).

## Tests and limits

- Pure contract tests:
  `test_adventure_world_initiative.py` and
  `test_adventure_offscreen_development.py`.
- Native pinned Concordia acceptance:
  `test_adventure_world_initiative_native.py`,
  `test_adventure_offscreen_development_native.py`, and
  `test_adventure_world_clock_native.py` with
  `EDWARD_REQUIRE_NATIVE_REMOTE=1` in the configured native environment.
- Other existing regression suites still protect private reports, control
  handoff, stock conservation, storylet completion and player state.

**Still missing:** world-scale politics for entire remote countries without
active WARM individuals, grounded autonomous travel without a route, long-term
birth/aging and families, canonical Notion mapping, production delivery of
information to individuals, real local-model semantic review, persistent
multi-day wall-clock automation, and the final interactive chat. These
are not achieved merely by passing fixture tests.
