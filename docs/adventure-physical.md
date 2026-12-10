# Reviewed physical capability and injury boundary

Upstream-first: reviewed the existing native Adventure resolver, stock
ledger/Recipe, route binding, scheduled journeys, upstream library map
and earlier Talemate GameState/character nodes. Native Adventure's
sub-mind combat is social rather than a physical injury system. The
legacy SQL validate_action/canon_combat_gate and start_journey were
read-only inspected in the existing database: controller, status,
source provenance, disarm/conditional limitations, ability only (not
outcome), route knowledge, mobility and resources. No legacy data or
canonical values exported and no database updates.

The optional trusted PhysicalBinding retains capability status and
source/limits as authored data, not inferred stats. Only established
abilities are eligible; conditional requires external resolution.
The original native stock ledger owns the amounts. Exact one-shot
human permission precedes a reviewed attempt, distinct from success.
NPC attempts require world controller and a trusted caller. Targeted
attempts require actual shared place. Native Recipe consumes the
authored costs atomically, exact replay is idempotent. No automatic
outcome, damage, HP, probability or power ranking.

A separately reviewed injury links to the actual attempt and target
at the same stopped boundary; it may block named abilities and
movement. Existing RouteBinding and JourneyBinding check the wound,
so both structured foreground moves and cold routine departures
are restricted. Free-form native player_status changes are rejected
at foreground review when this profile is attached. Time alone
does not heal: recovery requires earliest time and explicit reviewed
evidence. The combined native checkpoint preserves the records and
same stock binding; it refuses an unconsumed player ability permit.
The restored session is independent.

Limits: synthetic only, trusted caller (not untrusted agent API),
source references are labels not validated Notion hashes yet, no
automatic injury adjudication, hit/defense/armor/range, physiology,
mana regeneration, healing procedure, death or active combat loop.
Ability attempt does not advance the world clock or write visible
narration; free-text model may still claim effects, requires external
review. Injury permissions are qualitative reviewed conditions, not
a physical damage model. No claims of actual Qwen or canon testing.

Additional native resolver test supplies an invented healing status and
unreviewed reward through the original FastSceneResolver. The existing
route review rejects the entire delta before native time/inventory
mutation, and rejects saving the unresolved turn. A direct guarded
apply_delta also refuses player_status in this profile. Trusted wound
recovery is only through the separate reviewed recovery call. This does
not detect arbitrary healing claims in free prose without a delta.


## Native NPC self-condition and constrained intent

Pinned upstream reuse: `concordia/components/agent/report_function.py`
(ReportFunction), `examples/adventure/adventure_prefab.py` (NpcEntity
extra_components), `concordia/components/agent/concat_act_component.py`
(CHOICE), `concordia/typing/entity.py` (choice_action_spec), and existing
EmotionalAdventure roster lifecycle. No upstream copy, new stock store or
damage formula. Reviewed the pinned examples catalog and Adventure
FastSceneResolver: its native NPC foreground path uses free action prose
as narrative and does not model physical damage. Talemate has gameplay
dice and state nodes, not a verified canon-aware physical adjudicator.
The native narrative_event_resolution component generates prose and
individual observations; it is not an authoritative physical resolver.

Opt in with `make_emotional_adventure(..., physical_context=True)` in
synthetic sessions. The original NPC prompt receives OwnPhysicalCondition,
a dynamic report of own established/conditional capabilities, authored
limitations, available stock for own costs and active injury restrictions.
Unestablished/forbidden abilities, other actors' balances, evidence and
hidden injury descriptions are not included. Authored limits and blocked
ability labels still require a self-knowledge audit before real canon.
A contended world lock produces an unavailable report instead of deadlock
in native parallel pre_act. Physical attempts still revalidate against
authoritative stock/conditions. This is not a guaranteed LLM inference.
The callback resolves the current route/physical binding at call time;
native cold rehydration and matching combined restore rebuild it without
serializing or duplicating the ledger. Human player has no NPC report or
model controller. The previous factory remains default-compatible.

`propose_npc_physical_attempt` is an explicit stopped-encounter bridge:
the trusted caller supplies the observed local target and allowed
techniques, only currently eligible choices are exposed, the original
NPC chooses an exact native option or declines. The returned ephemeral
proposal binds actor, target, eligible set, place, minute, own condition
digest and exact native binding instance. `execute_npc_physical_proposal`
uses the original reviewed attempt and Recipe, with fresh-state validation
and existing exact attempt replay. A stale or foreign-session proposal
cannot spend stock. Decline is a no-effect proposal, not a persisted world
event. No automatic effect or hit; no new player action, no change to
world time or public narration. Actor deliberation may change native
internal memory; callers must restore approved checkpoint after rejected
or interrupted rehearsal rather than treating it as an atomic full turn.

Still synthetic, explicit stopped encounter only, not automatically
invoked by native FastSceneResolver or live story. Targets are supplied by
trusted caller rather than discovered by agents. No weapon/armor/reach,
opposed defense, death, damage or magic interaction law implemented.
Original arbitrary NPC prose remains a known gap. A deterministic mock
choice tests mechanism only; real Qwen and actual story state untouched.
The report and two added native tests passed on 0c9a85f9; the expanded
native choice/actual prompt assertions are separate subsequent CI coverage.


## Opposed reactions, contact law and equipment availability

Upstream review: original Concordia EventResolution accepts configurable
model reasoning and optionally model-selected observers; it is not a
structured physical adjudicator. Adventure FastSceneResolver still has
a free-prose NPC path. NpcRecord has no physical equipment/injury model,
and native player_inventory is qualitative. Reuse original NPC CHOICE,
ReportFunction, StockFlowLedger/Recipe and reviewed transfer instead
of introducing a second agent, inventory, clock or universal HP formula.

A primary reviewed attempt can now receive one response linked to its
actual target, place and minute. NPC reaction uses the original choice
component with only a trusted visible cue and its own eligible abilities.
No opposing ability code, private evidence or stock is sent to the
defender. A reaction consumes its own cost through the existing attempt.
Decline/no available technique records a response without spending stock.
A distinct one-shot human response permission protects the player's
explicit action or decline. Exact receipt replay does not repeat costs.
An incoming attempt cannot be answered after injury, departure or time
advance, and a response is not a second primary attack or counterstrike.

InteractionRule is narrow authored data: exact participants and
techniques, explicitly verified condition references and source label,
one outcome (blocked/avoided/contact/partial_contact). No matching
rule means needs review, not automatic hit; ambiguity is rejected.
Explicit reviewed outcome remains a fallback. Only confirmed contact
permits separate reviewed injury after a response. Blocking/avoidance
cannot be overwritten by a conflicting result or injury. Combined
checkpoint restores reactions, outcomes and referenced original attempts;
inconsistent references and contradictory injuries are rejected. An
unresolved response cannot be saved after leaving its stopped boundary.
This is not yet a full combat loop: no universal probability, automatic
geometry, source hash verification, autonomous contact evidence, lethal
resolution, elapsed sub-minute time, unseen-attack/reflex rules or
witness projection. Rules and factual cues are trusted caller inputs.

Physical ability profiles optionally accept requires_stock (positive
minimum possession from the same authoritative holder). This is
nonconsumptive: stamina/mana still use Recipe costs; required equipment
is not consumed unless explicitly listed as a cost. A reviewed native
transfer of an item out of a holder invalidates dependent techniques.
Retrieval can restore eligibility, subject to injury/resources.
No independent disarmed flag. Availability is not a verified worn slot,
durability, reach or armor protection; the trusted caller still establishes
actual disarm and retrieval, with no automatic transfer from narrative.

CI 8fae95e1: native opposed choice, cue privacy, declined exhausted
defense, ambiguous/missing law, blocked injury, actual contact and
separately reviewed injury, exact human response and combined restore
passed in the dedicated Adventure suite (8 physical tests). On c4b16d62,
all three push workflows passed, including 9 physical tests in native
Adventure: reviewed disarm transfer, blocked capability without further
stamina consumption, retrieval and conservation. No real LLM, canon or
production changes.


## Native reflexes and directed witness observations

Upstream-first audit of the pinned Concordia `concordia/contrib/pubsub/README.md`,
`reflexes.py`, `reflexes_test.py`, `concordia/components/README.md` and
`concordia/components/game_master/make_observation.py`. The native ReflexSpec
and Reflexes engine already executes validated standing orders on a TopicBus
without a model call. Native ObservationQueue and MakeObservation already
provide named delivery and checkpointing; ObservationToMemory handles actual
individual memory. Talemate's original gameplay rollDice graph is available,
but supplies randomness rather than canonical physical interaction laws.
No substitute reflex scheduler, observation queue, memory bank, or dice
implementation is added.

An optional authored NPC profile `reflexes` maps a stable synthetic ID to
cue_kind, established ability and source reference. One rule per cue kind;
no player-controlled reflex profile. The trusted caller supplies the actual
perception at an existing primary attempt's stopped boundary.
`react_to_perceived_cue` checks current injury/equipment/resource eligibility,
then uses the original native ReflexSpec json_field/threshold operators on a
private transient non-retaining TopicBus driven by the existing world minute.
Native emission is verified before the existing respond/attempt/Recipe
consumes the cost. No perception produces no native emission; no available
technique or matching rule creates no response, not an invented refusal.
A trained-reflex receipt cannot be newly labelled as such without native
dispatch. Exact replay, including after restore, does not repeat the cost.
The optional reflex_id points to the saved authored profile and is checked
on restore. No automatic outcome, player action, autonomous threat detection,
continuous reaction-time simulation or persistent standing-order cooldown
is claimed. This one-shot integration does not expose a model-generated
reflex specification to the bus.

`publish_recognized_outcome` uses only an already confirmed exchange outcome
and a trusted explicitly recognized witness at the same actual place/minute.
The fixed projection contains participants and visible contact result,
not ability codes, internal resources, evidence or hidden wounds. The
original shared ObservationQueue receives exactly one directed entry.
The native MakeObservation path delivers it and the original actor's
observation component stores it. A saved WitnessReceipt provides provenance
and idempotency, not a second memory store. No "all" audience, automatic
co-location grant, remote witnesses, sensory inference, Talemate disclosure
or immediate acquisition claim; caller must separately establish perception
and recognition. Queue delivery and checkpointing remain native. A caller
that only heard a sound cannot use this recognized-result projection.

CI at 4ca07fb6: 16 original upstream reflex tests and 10 physical integration
tests passed. The subsequent dispatch hardening and directed witness path
have separate CI on 5a81abbd and f57d8551 respectively.
All tests and fixtures are synthetic, not actual canon or real-model play.


## Reviewed terminal NPC lifecycle

Upstream audit: the pinned Adventure NpcTier contains HOT/WARM/COLD only;
RosterManager.hibernate_to_cold already archives original entity memory,
serializes state and removes active access. Rebalancing and cold routines
can reactivate COLD, so hibernation alone is not death. Native
interrupt_scheduling.EntityScheduler exposes mask, timer and pending
observation controls, not terminal identity removal. Reuse these APIs
instead of another roster, scheduler or character registry.

The opt-in `patches/concordia-terminal-npc.patch` extends the original
NpcTier with DEAD, keeps the original persisted NpcRecord and exposes
archived identities via all_npcs(include_deceased=True). Active
all_npcs/npcs_at_location, hot/warm promotion, rehydration, spawn, direct
movement and structured action resolution exclude terminal NPCs. Existing
native cold memory archives are retained. The frontier name list reserves
deceased identities, so the same identity cannot be generated again.

PhysicalBinding.record_death is a trusted stopped synthetic boundary:
confirmed harmful contact, a linked separately reviewed active injury,
same actual place/minute and explicit terminal evidence are required.
No automatic death inferred from prose or a numerical damage score.
Native hibernation archives memory, then the native tier changes to DEAD.
Native access, warm timer/mask, pending events and observation queue are
cleared. New physical actions, injury/recovery, encounter targeting and
new witness acquisition reject deceased NPCs. Reviewed terminal receipts
are idempotent and cross-checked against the native tier at checkpoint and
restore; historical attempts and memories remain intact. Native directed
transport discards new arrivals to deceased mapped recipients. New
courier dispatch/contact excludes deceased actors; death with active
courier custody is rejected pending explicit mission disposition.

Limits: NPCs only; no player death, resurrection, corpse inventory,
funeral/inheritance, death during transit, or automatic interruption of
live LLM workers. Caller must quiesce workers; no arbitrary model write.
No automatic public announcement: witnesses still require confirmed
perception. Old archived knowledge is director-only, not a live NPC
prompt. A DEAD record is not a visible corpse in the active roster.
Canonical mortality and migration remain disabled. The dedicated native
CI applies the patch after the existing scheduled journey profile and
exercises native roster, memory, movement, restore and action guards.

## 2026-12-10 — Saga mortality and advancement

Supersedes NPC-only mortality. Reviewed practice, breakthrough and transformation establish techniques without universal level caps. Profile-specific costs and anatomy still apply, including permanent anatomical losses and newly acquired techniques. Reviewed illness/environmental conditions and fatal outcomes apply to both controllers. Player death blocks further control and new directed notices while preserving world time and other actors. No automatic death, resurrection, or mastery. Successor selection preflight is not controller migration. Commits 62ed5f94, 1c6b14da, fc87c265, b2c8067a; all four CI workflows on b2c8067a passed, including 15 physical tests (run 48599378106). Synthetic only; live canon and model qualification remain pending.
