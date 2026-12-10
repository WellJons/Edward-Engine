# Native resource binding

Adventure already owns the world clock; the original Concordia StockFlowLedger
owns numeric stocks, transformations, and shipments. ResourceBinding subscribes
to the existing world.clock TopicBus (no parallel scheduler or legacy SQL).
One configurable resource tick corresponds to elapsed world minutes, not
wall-clock seconds or a count of NPC actions. Transport latency and capacity
are enforced by upstream code. Production consumes actual input resources.

Trusted reviewed effects call the native transfer, ship and apply_recipe API.
The reference string is a diagnostic trace, not yet authenticated provenance;
no automatic execution of a model delta is enabled. The native qualitative
player inventory still exists and is not authoritative for numerical balances.
No auto-production, market/route authorization, money integer-unit policy or
physical courier scheduling has been integrated yet.

A paired atomic save stores the native WorldLedger and native StockFlowLedger
state, including pending shipments. Restoration is for a fresh quiescent
world and validates clock consistency and conservation. It is not a full
AdventureSimulation checkpoint with all agent memories, asynchronous workers
or pending human inputs. Existing native clock and route inference may still
advance unrealistic distances; resource timing is only as good as that clock.

The CI adds a native resource test with an actual AdventureSimulation using
HumanActComponent and two supplied test actions plus the upstream mock model.
Other tests exercise delayed shipping and independent checkpoint restore,
insufficient funds, finite quantities, and separation from free-form prose.
The entire new path remains synthetic and does not read or modify canon.

A separate route/agency safeguard is still required: Adventure.move_entity
may create new edges or teleport between known nodes, and cold routines
also move NPCs directly. Do not claim that adding exact stocks solves travel.
