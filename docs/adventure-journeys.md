# Native scheduled cold journeys

Upstream-first: reviewed Adventure's original daily RoutineSlot,
StoryDirector.step_cold_routines, WorldLedger.move_entity/advance_clock,
RosterManager.rebalance_tiers and Concordia SimTimeScheduler. The original
routine is still the decision source; the native scheduler runs arrival
callbacks. No duplicate graph, world clock, NPC model or scheduler.

The fourth opt-in patch, after the three existing knowledge/movement
patches, replaces only the immediate cold routine move with a call to an
optional JourneyBinding. Without it, cold travel remains deferred. The
binding uses existing RouteBinding's directed edges and travel times.
At a native clock boundary the routine may depart into an isolated native
ledger location with reserved hashed ID. While there, the actor remains
Cold, has no old/new room grants and cannot submit normal local actions.
The original native scheduler runs arrivals; the original ledger changes
position and records arrival. This does not invent an exit, allow a
teleport, or advance time again. Native routine selection is invoked at
world clock updates instead of requiring a warm turn. Closing a road
blocks its travelers, reopening uses only the saved remaining duration.

Snapshot retains the actual transit occupants and pending/blocked journey
records, plus native scheduler clock. The native scheduler does not save
Python callables; restore reconstructs them from validated records, not
from model text. The combined checkpoint refuses mismatched transit
occupants or profile. No story, real LLM, or production install enabled.

Limitations: cold NPCs only; single already authored directed edge; no
continuous distance/speed, physiological needs, interception, transit encounters,
route discovery, or continuous player travel. Arrival is observed at the actual clock
boundary (coarse time jumps do not backdate local effects); elapsed
route time is retained through a closure; this is not a continuous spatial
position or terrain model. The native
routine's active/colocated restrictions remain; no forced move for a
co-located NPC. Close disposes callbacks for a discarded session; do not
continue a detached world containing transit occupants. Synthetic tests
exercise departure, closure/reopen, location access, no-route failure,
and native joint snapshot restoration.

## Trusted mobility and departure provisions

Optional TravelPolicy binds the existing native ResourceBinding to the
same route table. Each covered directed leg has an authored movement mode
and provision amounts; each actor has an authored set of modes and one
native stock holder. A policy-enabled but unregistered actor or route is
denied rather than assigned invented capabilities. Original StockFlowLedger
Recipe consumes all departure inputs atomically; insufficient stock leaves
all holdings unchanged. Native journey callback never consumes provisions
again on resume or restore. The same native stock ledger is captured with
policy configuration. The fixture verifies unavailable mount, missing water,
no partial food deduction, successful departure, blocked snapshot, preserved
remaining time, and independent restoration without double deduction.
This is prepaid leg supplies, not physiological hunger, stamina, or actual
ownership of a mount; mode names and quantities must come from reviewed
canon later. No default capability or food price is inferred. Only Cold
NPC journeys use this optional policy, not all Adventure movement.
