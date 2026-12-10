# Native guarded foreground movement

Upstream-first: reviewed the existing RouteBinding, native
FastSceneResolver._resolve_foreground_turn, WorldLedger.apply_delta and
move_entity, StoryDirector.step_cold_routines, HumanActComponent and the
native mock model. The route guard already checks directed graph edges,
closures and elapsed minutes. No duplicate map, pathfinder or scheduler.

The second opt-in patch is applied AFTER the directed-observations patch.
A trusted caller may approve one exact human action and existing open
route. The native foreground resolver consumes the authorization once,
does not infer movement via substring matching or force a move when the
model declines, and resolves from the origin without revealing
destination context. The native arrival observer remains authoritative.
Under the same native world lock, review the structured proposal and
apply only if the existing physical checks and exact authorization agree.
Rejected proposals retain the actual player action log and diagnostic
rejection status, but apply no delta, clock advancement or event prose.
The native input turn counts as consumed; the caller must review before
committing or issuing another turn. Unrelated background changes are
not rolled back by this guard. This is not a full transaction.

Native player_action location remains its origin instead of being
retroactively overwritten with the destination. Cold routine instant
teleports are deferred when RouteBinding is installed: routines are
not physical journey completion. A remote NPC's structured proposal
cannot directly change global player inventory or status at review.

No free-text semantic consent classifier: trusted director/UI must
actually establish player intent before authorizing. Direct trusted
ledger calls are not untrusted model endpoints. Model prose may still
invent a voluntary action with no corresponding delta, or hallucinate
physical effects in other fields; independent review remains mandatory.
No continuous in-transit actor simulation, ability-specific travel,
grounded combat, hunger/fatigue or autonomous timed cold travel yet.
Native background frontier expansion, doom clocks and other direct
director mutations still require audit. No canonical installation.

## Guarded checkpoint boundary

Pending permissions and rejected proposals cannot enter a saved route packet.
A rejection is sticky for this diagnostic session: restore the last approved
checkpoint rather than silently accepting a later result. This is intentionally
conservative until a reviewed retry transaction exists. A native guarded
travel turn, closed return route, shipments and private report are captured
using the original combined checkpoint. The restored world advances on its
own and must reject crossing the closed return route and reject saving that
unresolved outcome. The prior session is unaffected.

## Native movement and witness access

Third opt-in patch reuses RosterManager's native access setters immediately
on WorldLedger.move_entity, before any subsequent local publication. The
AdventureSimulation native restore rebuilds access grants from current
ledger positions and tiers instead of trusting stale subscriptions. It
retains actual previously queued observations. A movement-policy marker
prevents mixing guarded checkpoints with unpatched runtimes via combined
restore. Tests move a player and NPC, check origin/destination publications
before rebalancing, and restore with deliberately stale room grants.
This does not prove that every generated local event was actually visible
within a room; it addresses the place-level subscription race only.
