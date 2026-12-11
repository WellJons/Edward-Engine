# Political choices, material consequences and individually received news

All changes in this document refer to **main**, with `scope="synthetic"`
as the qualification boundary. We reuse the pinned original Concordia
Adventure `StoryDirector`, `StockFlowLedger`, `RouteBinding` plus native
JourneyBinding, and original Deep Time polity/treaty publication.

## 1. Independent remote economic decisions

An already active WARM NPC may receive a genuine economic opportunity
only when an existing authored native Storylet is eligible for that
person at their actual location. This uses exactly the same original
`StoryDirector.eligible` and guarded `edward-offscreen` conditions
as political agency. The possibilities include:

- A local stock transfer from one **existing** holder to another at
  the same site, provided the quantity is truly present.
- A shipment on a **pre-existing directed link**, with enough stock,
  free link capacity, an open real route and a delivery time that does
  not beat the physical travel duration.

`adventure_economic_initiative` presents the native WARM actor with
existing eligible choices. The actor can accept, decline or do
something else. The original resolver performs any accepted transfer
or dispatch; the adapter independently checks the **original**
`StockFlowLedger.flows()` against that actor's exact
`offscreen_resolution` event before treating the effect as completed.

A shipment **dispatched** is not a shipment **delivered**. Original
`StockFlowLedger` continues to own in-transit cargo and conserved
stock, and later `shipment_delivered` conditions still require the
precise original ship/delivery audit trail. No profit, local price,
economic growth or automatic shortage is inferred from dialogue.

## 2. Political road orders and real logistics

The existing `edward_road_order` political effect already calls native
`RouteBinding.set_open`. That existing route binding immediately
notifies original individual `JourneyBinding` and reviewed
`adventure_formation_travel.route_changed`. Closed roads suspend
scheduled personal and formation journeys, preserving remaining travel
time; reopening resumes them. No troop casualties or stolen cargo
happen merely because someone closed a gate.

`adventure_political_fallout.impacts` checks a **successful, fired
native WARM political storylet** and its exact original
`offscreen_resolution` event. If the road still has the order's
result, it privately records:
- The directed route and its current open/closed state.
- Already scheduled personal travel on that route, and whether the
  original scheduler actually marked it blocked or traveling.
- Already reviewed formation travel on the same route, reflecting the
  original `edward.military.travel` checkpoint state.
- Existing native `StockFlowLedger` cargo links corresponding to that
  route. These identify possible **future dispatch capacity**, not
  lost goods, completed deliveries or invented army supply.

A separate director option `native_road_impact_review` persists a
hashed technical receipt exactly once on a disposable checkpoint.
It never executes another road order or changes original resource
balances, formation strengths or political authority.

**Important:** formation battle losses, wounds, recovery, rations and
morale already have their own trusted review gates:
`adventure_military.stage_aftermath` and `stage_readiness`. They
require exact resolved causes, actual personnel stocks and conservation,
not an arbitrary estimate from diplomatic hostility.

## 3. Nation-level news is delivered, not omniscient

The original Deep Time `MacroBinding.public_treaty_report` can send
the **public** native `civ.treaties` publication through an
explicitly configured original `NoticeBinding` sender/channel.
This is a *historical claim* of a specific simulation cycle.
Unpublished pending treaty offers and private motives remain excluded.

`adventure_regional_response` now recognizes the exact native
`historical_public_treaty_record` shape and evidence topic, alongside
its original famine/unrest claims. Only a **mapped recipient** to whom
the original transport actually delivered the record can react.
The NPC receives a source-attributed personal observation, then the
original native character chooses its own next action. Review can
reject the proposed fork without consuming the report, and nothing
automatically reaches Ed or uninformed characters.

It does **not** make a public treaty automatically command a local NPC,
withdraw an army or alter the Adventure faction state. Those are
separate future actor decisions constrained by power, relationships,
routes, physical evidence and original stock.

## Qualification

- Pure contract tests:
  `test_adventure_economic_initiative.py` and
  `test_adventure_regional_response.py`.
- Full pinned native Adventure:
  `test_adventure_economy_politics_native.py` for actual stock transfer,
  independent WARM actor choice, road order and cargo-route status.
- Pinned native directed national treaties:
  `test_adventure_regional_response_native.py` for private individually
  delivered public treaty and independent character reaction.
- All these tests run from `main` through existing workflows.

This **does not** make world politics or economy canon-ready.
Remaining: Notion-grounded faction/capital mapping, true native
state-to-state war and supply chains, no fabricated offscreen troop
formation, actual models beyond fixtures, automatic real-world
execution, and formal production publication policy.
