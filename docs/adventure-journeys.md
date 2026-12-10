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
blocks its travelers, reopening conservatively restarts the full leg.

Snapshot retains the actual transit occupants and pending/blocked journey
records, plus native scheduler clock. The native scheduler does not save
Python callables; restore reconstructs them from validated records, not
from model text. The combined checkpoint refuses mismatched transit
occupants or profile. No story, real LLM, or production install enabled.

Limitations: cold NPCs only; single already authored directed edge; no
distance/speed, needs, interception, transit encounters, route discovery,
or continuous player travel. Arrival is observed at the actual clock
boundary (coarse time jumps do not backdate local effects); restarting
the full leg on reopening is a conservative temporary policy, not a
claim that partial progress has been physically calculated. The native
routine's active/colocated restrictions remain; no forced move for a
co-located NPC. Close disposes callbacks for a discarded session; do not
continue a detached world containing transit occupants. Synthetic tests
exercise departure, closure/reopen, location access, no-route failure,
and native joint snapshot restoration.
