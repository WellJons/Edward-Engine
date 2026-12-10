# Route guard and macro simulation candidates

Use original Adventure WorldLedger as the map and clock. The pinned implementation
allows movement to arbitrary existing locations or creates new edges on demand.
RouteBinding is a small per-instance extension at its apply_delta/move_entity
seams: only preapproved directed edges, explicit positive minimum durations,
and open routes. It rejects a proposed illegal transition before the native
delta mutates the ledger. Approved deltas still execute through the original
clock and movement API, including the resource clock binding. There is no
second pathfinder or SQL simulation.

The test covers player and NPC movement on an actual AdventureSimulation ledger,
as well as four-hour travel advancing an upstream StockFlowLedger shipment and
checkpoint restoration with route metadata. It tests the boundary, not a fully
integrated native play loop with the guard. Direct cold-routine movement is
blocked and currently raises; a live session with those routines enabled must
not use this guard until the scheduler is adapted. Upstream resolver work before
apply_delta (such as frontier expansion or draft text) is not rolled back.
There is no intermediate travel state, battle interruption, rest, route discovery,
mode, weather or resource cost policy yet. A resolved trip currently advances
the clock and arrives in one operation. Route times in fixtures are diagnostics,
not Chronicles geography. No real canon is loaded. English ASCII IDs are needed
for the stock Adventure normalizer; localized display names need a separate
identity mapping before migration.

## Another complete upstream candidate: Deep Time

The same Concordia checkout contains examples/deep_time, a planetary sandbox
with native Civilization, Settlements and Trade, stock-flow logistics, numeric
time, event-driven polity agents and delayed pub/sub observations. This could
supply large-scale activity beyond Adventure's local scene model without
rebuilding an economy/state simulation in Edward. It is not yet attached to
Adventure; it has different time and geography granularity, and its authored
technology/climate rules are not our canon. Validate and adapt only compatible
mechanisms. The dedicated workflow now runs the original civ, settlement and
trade tests, independently of our route adapter.

Sources: [Adventure WorldLedger](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/adventure/world_ledger.py),
[Deep Time](https://github.com/google-deepmind/concordia/tree/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/deep_time).
