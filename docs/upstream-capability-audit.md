# Reuse map: pinned Concordia and Talemate

Source versions: [Concordia](https://github.com/google-deepmind/concordia/tree/d9024c0591384bc3d9434c3c709aeef562ea9973), [Talemate](https://github.com/vegu-ai/talemate/tree/1c38956cc390d7481181c20419d89254a4018c4d). This is a targeted source audit, not a claim that every feature has been tested.

| Upstream capability | Edward reuse policy |
|---|---|
| Concordia basic and conversational prefabs, associative memory | Existing native adapters; validated synthetic packets, tested with fixture LLM. |
| basic_with_plan and Plan component | Native planner adapter; carry private plan across revisions, never equate plan with action. |
| Sequential / simultaneous engines, questionnaires | Reuse execution modes after adapting authoritative event resolution and NPC roster; independent offstage actors can batch. |
| Situated / situated_in_time_and_place GM | Reuse interaction/location abstractions only; retain Edward clock, geography, movement, supplies and rules as single authority. |
| Formative memories initializer and two-stage persona generators | Generate distinct new NPC candidates; canon grounding and sealed identity review required. Never overwrite established characters. |
| Marketplace / inventory / payoff matrix | Reuse suitable mechanisms; marketplace prefab requires experiment-specific component and is not a complete economy. Edward remains authoritative for money and resources. |
| Dialogic and dramaturgic GM, SceneTracker, PlayerRoster, MakeObservation | Reuse scene and participant control where compatible; player controls only Edward; explicit audience, no parallel canon. |
| Talemate director, creator, conversation, narrator, editor, summarizer, world-state agents | Integrate native agents according to role, no independent world writes. Narrator adapter already exercised. |
| Character perspectives, knowledge rules, layered history, retrieval | Reuse as secondary narrative memory and filtered perspective, not authoritative proof of knowledge. Standard mode can leak thoughts; perspective mode depends on reliable LLM and extra requests. |
| Node editor, reusable modules, Jinja prompt manager | Reuse narrative workflows and project-specific voice/director instructions. |
| Scene revisions and replay | Useful for presentation/review; database and Notion must agree on rollback. |
| TTS, per-character voices, image generation | Optional presentation layers; not required for initial live engine. |
| Per-agent model clients and decision model | Route heavy planning and simpler tasks to suitable models, benchmark on actual hardware. |

## Integration priorities

1. Native planning with private plan persistence and revision validation.
2. Native simulation orchestration and agenda selection: bounded batches for offstage decisions and sequential resolution when actions interact.
3. Formative memory / diverse persona initialization, validated against world law and Notion.
4. Talemate native scene lifecycle, director, character perspective, layered summaries, review, archive handoff.
5. Existing physical/resource law integration and rollback tests; actual local model evaluation before switching main.

Do not reimplement every human motivation as a separate equation. Do not blindly run two authoritative Game Masters or infer that upstream provides a full fantasy economy, warfare, magic or political model. Full upstream test suites and real local LLM behavior are not yet verified.

Sources: [Concordia cheat sheet](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/CHEATSHEET.md), [Concordia components](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/components/README.md), [Talemate README](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/README.md), [Talemate knowledge](https://github.com/vegu-ai/talemate/blob/1c38956cc390d7481181c20419d89254a4018c4d/docs/user-guide/world-editor/knowledge.md).


## 2026-12-11 — capability broker for the existing Astra bridge

Astra can now request an existing capability before proposing new code.
The catalog has 16 source-pinned entries spanning Adventure, Deep Time
and Talemate. It distinguishes an existing adapter from an unintegrated
candidate. The native source inventory is paginated, read from Git objects
at the pinned commit, and inspects Python AST public symbols rather than
importing arbitrary code. It covers the selected engine component,
prefab, world and narrative directories, not every file in both projects.
A two-request research flow lets Astra select up to four paths from one
actual inventory page and then select an actual function/class/method
from inspected source metadata. An unregistered discovery is only a
candidate. Astra receives public technical descriptions, never private
world state. The existing bridge still has shared context; do not send
canonical or personal information through it.

Examples (run from the integration release; engine submodules initialized):

    python -m scripts.engine_capabilities catalog
    python -m scripts.engine_capabilities verify
    python -m scripts.engine_capabilities discover talemate --prefix src/talemate/agents/director/
    python -m scripts.engine_capabilities inspect talemate src/talemate/agents/director/auto_direct.py
    python -m scripts.engine_capabilities astra-research talemate --prefix src/talemate/agents/world_state/ --topic "character development proposals" --bridge C:\EdwardDirector\bridge
    python -m scripts.engine_capabilities astra-select progression --bridge C:\EdwardDirector\bridge --qualify

The qualification table contains 10 fixed original pytest suites or suite
groups. The model cannot specify imports, commands, executable paths,
test arguments or qualification status. A successful upstream test does
not prove integration. Qualification uses the installed engine-specific
Python, a disposable Git archive of the exact source, temporary HOME and
config/cache directories, import-origin check, restricted inherited
environment, and JUnit counts. It requires the already installed test
dependencies and never installs them. This is diagnostic isolation, not
an OS sandbox for untrusted code. Do not execute arbitrary model-generated
code, test against a live world, or expose local credentials. A failure
or skipped suite does not enable the feature. Unknown sources require a
reviewed integration change and actual tests before registration.

One registered executable route currently exists: local NPC initiative.
A trusted caller supplies the exact fixture checkpoint and confirms the
world-only boundary. The selected native adapter acts on a restored
disposable fork; the candidate needs the existing director review and
cannot publish, mutate the original world, or fabricate human input.
No dynamic live module installation or activation yet. In production,
Astra should use the existing registry and reviewed transactions, not
obtain broad shell access. Newly discovered mechanics should be integrated
and qualified in a dedicated release, then made available through explicit
typed operations. A separate private model context is still required for
canonical director reasoning.

Commits: 9e4c3570 (catalog, static inspection and bridge); f2b07157
(fixed qualification suites); 8752ea6c (research outside catalog);
1ca0fa92 (disposable original source and diagnostic reporting);
07c19660 (existing initiative route and native regression).
Previous a567de40 passed all four workflows. The initial candidate
qualification in Native Adventure 48607694766 passed; the added Talemate
candidate qualification in 48607694873 failed, so those optional features
remain unqualified. The revised isolated qualification and executable
route are under CI, not yet confirmed at the time of this entry.
No canonical scene, live database, PC installation or website changed.


## 2026-12-11 — actual native politics and crisis-report integration

The optional editor qualification is separate from the core Talemate smoke.
The original pinned editor decision-check suite (36/124, 88 failures) is
not integrated; the existing strict quality critic remains in place.
Core Talemate 48608971937 passed. Native fork isolation originally compared
two complete checkpoint receipts; the pinned generic Simulation increments
its checkpoint_counter on every capture in both Adventure and Deep Time.
7c7ad46c explicitly checks both counter increments and compares all other
saved state without weakening the world-state comparison.

Deep Time's original polity_crises detects famine, low grain reserves
and unrest. The adapter exposes a private, source-bound review of the
named polity only; it excludes artificial scenario victory deadlines,
proposed policies and other polities' private state. A trusted host
must establish an authorized sender and a directed channel. A separate
public treaty report forwards only native civ.treaties publication:
treaties, embargoes, breach counts and public terms, not pending offers.
Both reports are historical attributed claims, not truth at arrival.
No independent diplomacy or crisis simulation is created.

Fire and Iron does not enable treaties by default. f531f617 uses the
upstream build_simulation overrides for an explicit synthetic
civilization.treaties profile. Existing saves without that flag retain
their old behavior. 1073d47c checks the native WorldStep state against
the profile before restore and verifies the exact restored treaty state.
No automatic activation on a live campaign. The native political report
fixture establishes a signed treaty, pending offer and famine deliberately
through upstream state APIs; it is not evidence that a real LLM signed it.

92b45838 generates actual delayed public and private packets in Concordia,
then uses the existing Talemate import_disclosure and original native
perspectives to verify separate recipients after save/load. 88468bf6
adds stage-macro-report, a typed route from Astra selection of treaties
or polity-crises to the existing native adapter on a disposable checkpoint
fork, with host-reviewed channel, authority and bounded elapsed time.
Astra receives no checkpoint or private political information. The
private candidate still requires approve_autonomous; the player has
made no fictional action. The existing original-world profile remains
unchanged. Real-world chronology/map and canonical political authority
are not mapped yet; this is not full military operations or a live
automated Astra runtime.

All changes are synthetic. New joint CI is pending; verify current runs
before claiming integrated tests passed. No PC or website deployment.


## 2026-12-11 — native character progression and conditional arcs

The previous political integration (1073d47c) passed Engine, External,
Native Adventure and Native Talemate (48610505974). Macro profile and
directed-report routes are still synthetic.

The native Talemate CharacterProgressionMixin can determine profile
development and store suggestions. adventure_talemate_progression.py
uses a detached one-subject private scene and exact retained reviewed
personal consequences from Adventure. No omniscient journal, other
character profile or raw player intention is supplied to the model.
Own established/conditional capabilities and active bodily conditions
are available. Native determine_character_development is the proposal
seam; character_progression_process_calls runs with as_suggestions=True.
It does not grant abilities or mutate the actual world. Native Call
proposals are bounded and checked, including the empty result.

A separately reviewed new ability proposal may be staged on a restored
fixture checkpoint through existing PhysicalBinding.review_advancement.
The director supplies explicit costs, limits, source selection and basis;
the actual retained source digest and proposal hash are bound to the
acquisition. Existing practice, breakthrough and transformation
semantics are reused; no level cap, automatic immortality, healing,
resource grant or overwrite of an established/forbidden ability.
Non-ability profile suggestions remain private and unexecuted.
NPC practice and protagonist transformation with an existing illness are
separate diagnostic cases; physical eligibility and persistence are
verified in an independent Adventure process. Fixture-model determinations
are mocked, native suggestion storage and acquisition are actual APIs.

Native Talemate AutoDirectMixin is deprecated (enabled always false).
The original PlanMixin expansion writes scene prose and completes
beats; it must not become a second story authority. The new
adventure_talemate_arcs.py uses actual Plan/Beat, compute_chunks,
compute_arc_info and the private native plan store. Opportunities require
actual reviewed source anchors, conditions and alternatives. A beat can
be completed or skipped only with a reviewed exact newly approved
consequence. Pending beats remain pending; new opportunities can be added
after the next actual turn. The tension curve never establishes a
future event or automatically closes an arc. No native prose expansion
or forced player decisions. Planning specs and semantic outcome reviews
are supplied by a trusted caller, not yet autonomously generated.
The private plan scene is not the player archive.

Commits 209508cc, 3599d8fe, 21e59164 (progression), af2212b9
(native arcs/catalog), f2370351 (CI deduplication and catalog tests),
ba1a7ba5 (native active-character generator check), d17671a9
(standalone arc regression on actual source turns).
Engine tests 48612520609 success. Intermediate progression smoke
48611684319 failed because the native characters property returns a
truthy generator even when empty; corrected by ba1a7ba5. New native
smoke 48612520533 and Adventure 48612520504 pending at this entry.
The optional editor still fails its own qualification, not part of
core smoke. No new code activated in a live world. Real model inference,
automatic selection of relevant personal source/arc opportunities,
reviewed psychological profile updates, successor migration, military
operations, canonical migration and local deployment remain open.


## 2026-12-11 — native formation aftermath (synthetic only)

The complete progression and conditional arc qualification on d17671a9
passed all four required workflows. Native Talemate 48612520533 includes
three progression tests, both independent acquisition/restore cases,
including persistent illness, and the conditional arc regression.

Pinned source trees were checked for a dedicated military simulation.
Deep Time has polities, settlements, economic flows, treaties and crises,
but no dedicated army/battle module was identified in the inspected
trees. The new narrow adapter does not invent an alternative combat
engine. c4e83e44 uses the original StockFlowLedger Recipe and established
faction asset/locality facts to record independently reviewed fictional
aggregate outcomes on a restored fixture fork. Fit personnel are
converted into wounded, missing or dead; named actors remain in the
existing PhysicalBinding. Food, medicine and equipment expenditure
uses the same conserved native stock ledger. No automatic battle
outcome, strength rating, healing, resurrection, deployment or conquest.
Exact native journal source and one persistent formation/source receipt
prevent duplicate accounting. Director must establish the causal outcome
and exclude individually tracked characters; hashes do not prove this.
No hidden military journal is a player-visible source.

2da6b9f3 registers a seventeenth capability, military-aftermath, in
the existing Astra catalog and adds a typed reviewed host route. The
private historical report verifies the exact retained receipt, fact and
native stock-flow records, uses the existing directed NoticeBinding,
and requires explicit trusted sender authority. Duplicate delivery
requests are rejected. Only the recipient may receive its claim; the
world-only time step uses existing autonomous review. No automatic
global military awareness. Retained-source/flow eviction refuses a
report rather than fabricating proof.

Core and External smoke on c4e83e44 passed. Dedicated native tests
48613680065 and expanded 48613929429 / 48613929401 are pending at
documentation time. Formation movement, actual NPC command decisions,
macro population linkage, replenishment/recovery, morale, battlefield
adjudication and successor-controller migration are not implemented
by this adapter. No real model, canonical state, main, live DB, PC or UI
changes.


## 2026-12-11 — formation readiness and native commander initiative

The previous military aftermath/report integration (2da6b9f3) passed
all four required workflows: Engine 48613929552, External 48613929457,
Native Adventure 48613929429, Native Talemate 48613929401. Optional
qualification 48613929441 failed and is not required for this feature.

ee6d5cad introduces stage_readiness on a disposable Adventure checkpoint
fork, using the existing native StockFlowLedger for local faction-depot
transfers and wounded-to-fit treatment recipes. Existing stocks, elapsed
native world time, retained loss receipts and an exact new reviewed
consequence are required; missing/dead personnel cannot be recovered.
The same formation/source cannot be consumed by both military adapters.
Morale is an explicitly reviewed qualitative collective condition stored
in private world facts with its receipt; it is not every NPC's emotion,
an automatic combat modifier or a globally known fact. No universal
medical rate or supply creation; remote transport, recruits and longer
medical schedules remain open. f7650a12 exercises conserved balances,
elapsed-time rejection, snapshot persistence and privacy.

28ddcb98 extends the existing native autonomous NPC step with a bounded
command-role prompt. 8dd1a042 requires a previously assigned commander,
a uniquely delivered historical formation report from NoticeBinding,
and matching retained dispatch/aftermath evidence before allowing a
world-controlled NPC to take its own native turn. No private current stock
or hidden morale is injected; the recipient's actual observations and
history are used. A consumed-report receipt prevents automatic repeat
on descendant checkpoints. The result goes through stage_autonomous;
orders are not guaranteed executed and no player input is consumed.
0ab16677 adds the report-delivery, assignment and duplicate regression.
Fixture model only; the new dedicated native CI is pending. This does
not prove autonomous military strategy with a real model, automatic
morale evolution, formation travel, civilian population linkage or
canonical readiness. The host still needs to establish the command
assignment and independently review the outcome. No changes to main,
canonical world, live database, PC or UI.


## 2026-12-11 — individual psychological development and received-report memory

The preceding formation readiness and command initiative commit 0ab16677
passed all four required workflows (48621768766, 48621768768,
48621768772, 48621768774). 8b785bc6 checks the content of the exact
historical report against its reviewed receipt and queues it using the
existing personal turning-point mechanism, explicitly as a received
claim, not an eyewitness event. Native Adventure 48623807487 passed.
4767e866 adds private memory checks after restore. The reserved military
and psychology facts cannot be written through ordinary resolved delta
or ordinary offscreen fact effects (f6c13381, 297017af, 91eb26d5).

583cf962 / 680b40bc retain up to four latest reviewed personal
interpretations by topic alongside existing identity and salient memories
in native associative recall. 97053647 adds a private reviewed route for
a specific Talemate add/update attribute with belief:, relationship:
or commitment: prefix. It writes one NPC's own interpretation into the
original Concordia memory, not objective truth or a new temperament,
and records exact source/proposal and independent review. Old revisions
cannot override a newer source for the same topic; no player psychology
or physical state is assigned. Cold actors must be active at application.

5d682d48 reads the existing native actor's own identity, relationship
notes and up to four latest retained verified psychological receipts into
the isolated Talemate character. It also permits established NPCs
without physical profiles and explicitly reviewed eyewitness sources;
mere co-location is insufficient. Physical acquisition still requires
the subject's own resolution and physical profile. Old development
receipts may be evicted from the native journal; the original personal
memory remains, but proposal context from the retained journal is
bounded. The reviewer must check earned meaning, continuity and actual
audience; hashes do not validate semantic truth or model behavior.

The native tests and separate cross-engine handoff now check private
belief persistence through cold save/restore, no player assignment,
prior belief context, individual identity and explicit witness boundary
(803cdd91, 5458b3c2, 7f95ef90, 492a90c8, d8ac605f).
The full latest CI is pending; fixture proposals are deterministic.
Automatic selection of moments for psychological review, real-model
qualification, actual formation movement, civilian effects and successor
migration are still open. No live world, main, PC, database or UI changes.


## 2026-12-11 — aggregate formation travel and native civilian effects

Previous report-salience regression 4767e866 passed Native Adventure
48624272832, Engine and External. Full psychological cross-engine
qualification d8ac605f: Engine 48624540550 and External 48624540414
passed; native workflows still running at this entry.

71d4bcd5 introduces two reviewed aggregate travel boundaries, using the
existing directed RouteBinding and native world minutes. Departure needs
an exact current resolved consequence by the assigned living local
faction commander, a known open edge, reviewed food/provisions and an
established aggregate roster. Native Recipe consumes the reviewed
provisions and native transfers move all aggregate stock to a transit
holder; neither origin nor destination then holds the formation. Dead
and missing counts travel only as accounting records, not as evidence
that bodies were transported. Named actors are never moved by this
adapter. Formation identity is unavailable to ordinary site aftermath
while in transit. Arrival is an explicit reviewed candidate after the
due time; it does not invent an arrival, an eyewitness or a player action.
ecfafad2 reuses RouteBinding.set_open to pause and resume remaining
travel time. Current design conservatively treats any unreviewed trip as
still in transit, even if its earliest due time passed; no new scheduler
or automatic arrival callback. The reviewed stock quantities are fixed
for the leg; no automatic travel casualties, consumption during delays,
transport modes or named-actor coordination. 84f9f6b8 adds actual native
restore, conservation, blocked route and subsequent local loss tests.

The pinned Deep Time Civilization.strike API already supports native
population loss and multi-cycle agricultural disruption; _feed and
step already implement food shortage, population evolution and blight
expiry. No duplicate simulation is needed. 2f388eec wraps the original
strike and ledger.withdraw for independently reviewed fictional civilian
consequences at a current native source and explicit local-to-polity
mapping. No estimated casualties, automatic mapping or deduction from
military stocks. Existing active blight cannot be silently overwritten.
The next normal macro cycle owns subsequent outcomes. 88ce13db reserves
civilian mapping/receipt facts from ordinary model delta writes.
fe3c161e tests a nonfatal harvest/stock consequence, unrelated polity and
local stock isolation, duplicate rejection and the next native cycle.

Latest native CI pending. Fixture macro cycles remain dimensionless
generations, not canon days; geography, population units and military/
civilian separation must be validated before any canon mapping.
No changes to main, live database, PC installation, UI or canon.


## 2026-12-11 — bounded private world agenda and native capability routing

All four required workflows for d8ac605f (psychological development)
now passed: Engine 48624540550, External 48624540414, Native Adventure
48624540489 and Native Talemate 48624540365. The subsequent military
and civilian suite fe3c161e failed at the civilian fixture's assertion
that the initial Deep Time granary was nonempty. The other three native
military tests, including travel, passed. 0b48f72c explicitly establishes
the synthetic initial grain stock via original ledger.deposit before
testing its loss; no production resource validation was weakened.

7a101322 creates a private agenda over the same disposable native
checkpoint, not a second world model. It discovers due formation arrival
review opportunities, actually delivered and unconsidered verified
historical command reports, existing reviewed personal witness sources
and the native local initiative selector. The trusted host supplies
the actual continue-world or player/successor boundary; a deceased player
forces successor_choice. The agenda has bounded choices and exact
checkpoint/selection integrity; no private data is supplied to the
shared Astra bridge. A choice invokes the existing stage_arrival,
stage_commander_initiative, prepare progression or native autonomous
turn. These are private candidates, not automatically approved
canonical effects or narrative text. 39677ff3 adds a deterministic
default next choice and explicit independently reviewed no-development
disposition (not every extraordinary event changes the person).
A new source can produce a new opportunity. efcda3ab filters missing
departure evidence, changed historical claims and inconsistent stock.

49c731fe expands the pinned public capability catalog to 20 entries:
world-agenda, formation-travel, civilian-effects. The existing typed
host route stage_selected_agenda accepts only the exact registered
selection and checkpoint; CLI stage-agenda writes a new private file
and emits only a status/hash to stdout. Never send private agenda files
or native diagnostic logs through the shared-context provider.
5164073c, 0b48f72c and 2acb9885 exercise delivery/due boundaries,
automatic personal opportunity, no-change disposition, stale checkpoint,
player boundary and registered routing. Latest native workflows pending.

The host still must review the semantic meaning of each source, decide
whether a genuine player decision is due, and approve/commit each
candidate through its corresponding existing review path. The default
order is due arrival, commander, psychology, then local initiative.
No general unattended multi-turn loop, private real-model evaluation,
canonical migration, or local site deployment. No change to main,
live database, canon, PC or UI.


## 2026-12-11 — bounded reviewed multi-step world sequence

Corrected civilian fixture 0b48f72c passed native Adventure 48626030780.
Registered private agenda 2acb9885 passed native Adventure 48626185274,
Engine 48626185247 and External 48626185337; Talemate still running at
this record.

a4b02d75 adds run_reviewed_sequence: a trusted private host callback
reviews each exact candidate against the current accepted checkpoint.
Up to eight selected opportunities, and a default 60 native-minute
budget (ee490bd9). Explicitly bound decisions accept, reject, defer or
review no durable development. The native autonomous approval function
validates each visible entry and the next control boundary. The existing
arrival and no-development paths provide private review receipts.
No automatic psychological mutation: a development proposal requiring
native Talemate pauses the sequence. Rejection, deferral and exceeded
time budget leave the last accepted fork untouched by that step.
78b1bf74 retains exact approval records and normalizes terminal control
boundary. All accepted steps retain base, candidate, approval and next
world hashes; player-controlled state, journal continuity and lack of
human action are checked. The sequence stops before any reviewed player
decision or terminal successor choice, or at the configured budget.
It returns a private candidate chain; no paired Talemate narrative
archive, publication or live write.

50a3c251 and c0371f2f add native tests for a three-step sequence with
two distinct personal opportunities followed by local initiative,
stop/reject/stale review, pending psychology and confirmed terminal
protagonist without invoking the reviewer. Native CI for these new
tests is still pending. The callback is a trusted host interface,
not a demonstrated independent real-model service; no claim that the
engine autonomously identifies every meaningful decision boundary.
Successor selection receipt exists; actual native controller/roster,
personal memory and Talemate perspective migration still not implemented.
No changes to main, live database, PC, UI or canon.


## 2026-12-11 — successor personal memory and detached native control/perspective

The reviewed multi-step sequence and terminal protagonist test at c0371f2f
passed all four required workflows: Engine 48627052315, External
48627052338, Native Adventure 48627052377 and Native Talemate 48627052309.

d1587123 adds prepare_handoff and build_detached_human. The exact original
terminal checkpoint and existing living successor selection are revalidated.
The native NPC identity, personal associative memory, emotional component
state, own physical profile/injuries and historical controller receipt IDs
are retained privately. Cold actors require actual saved native component
state. Native PlayerEntity is constructed with HumanActComponent on a
detached TopicBus, and its own associative memory state is copied and
verified. No old protagonist memory, inventory or ability inheritance,
no AI catch-up scene, no automatic placement into the live scheduler.
f9dbe0dc preserves the original cold archive using the native memory merge
and retains only the successor's own pending directed observations,
without delivering them into remembered knowledge.

564831cb adds an explicitly reviewed bounded personal recollection
projection, with exact memory hashes. 85a5302c seeds a fresh native
Talemate perception-mode scene with only that projection and the original
clock minute. Recollections are marked as such, not new world events or
player actions; no former protagonist archive or private GM checkpoint
enters that scene. 21695b3b, a8c022fd, dcbd0d60 wire an actual Concordia
fixture to the separate native Talemate test environment. f5998f60,
c21a0df1 and 022ba304 add native memory/control, cold archive, pending
observations and isolation regression tests.

Known migration blocker: PhysicalBinding.restore validates historical
controller flags against the *current* protagonist. A real switch must
preserve original control epochs and terminal actor identity, not rewrite
historical receipts. Full GM/scheduler/roster/player-bus migration, physical
authority transfer, preservation of old paired Talemate archive segments
and safe continuation of the same world remain unimplemented. Detached
native human and narrator adapters are not a playable successor session.
Latest specialized CI pending; earlier successor base tests and External
smoke passed on c21a0df1 and dcbd0d60. No changes to main, live database,
PC, site or canon.


## 2026-12-11 — immutable historical control epochs and native ledger projection

Previous successor memory, directed observations and isolated Talemate
perspective at 022ba304 passed all four required workflows: Engine
48628393763, External 48628393640, Native Adventure 48628393608 and Native
Talemate 48628393580. The separate cross-engine handoff dcbd0d60 also
passed all four.

1b4e5ab9 introduces stage_history and validate_history. A terminal handoff
freezes hashes of exact retained attempt and reaction IDs under the
original controller, with source checkpoint, handoff and death receipt.
The protected native world fact binds the ordered history. Same-minute
handoffs are unambiguous: time alone cannot determine historical roles.
The chain must end at the current protagonist; every frozen receipt must
remain unchanged. 43a3f370 rejects unresolved targeted attempts or
responses across a switch; 9f2a46b1 rejects subsequent receipts involving
already retired actors even at the same minute. No new combat formula,
history rewrite or automatic successor choice.

b1d4169d integrates historical authority validation into the existing
PhysicalBinding.restore and snapshot. Ordinary pre-handoff saves retain
the old shape. Current runtime eligibility and one-shot player permits
still use current control; archived NPC reflex definitions can remain
in profiles with history, but the original player-controlled reflex
execution boundary still rejects autonomous dispatch for that player.
014cb98d/cb3a114d reserve successor anchors in ordinary delta and offscreen
effects; also closes the missing civilian reserved-prefix case in the
offscreen fact adapter.

407b0830 creates stage_ledger_projection, a private native WorldLedger
identity projection from the exact selected NPC, requiring explicit
reviewed own inventory and status rather than inheriting player fields.
It retains the former actor as a nonacting DEAD technical identity at
the death location; old inventory/status and the complete original NPC
record are in the private migration receipt, not public prose. Clock,
locations, story and journal are retained. The source checkpoint remains
untouched. No GM, scheduler, observation subscription or bus rebinding is
performed; the ledger projection is not a playable checkpoint.

e5544cf3 adds a native structural restore regression for the projected
ledger, preserved old physical receipts and current same-minute player
attempt, original stock conservation and no old capability inheritance.
a78344ac/a23b20b0 add non-native repeated epoch and tampering contracts;
396a52a6 adds reserved authority fact tests. At the time of this record,
Engine and External passed e5544cf3 and a78344ac, but latest native
qualification remains pending. Still required: new human-controlled
native simulation with correct GM/scheduler/roster/bus, old archive
segment continuity, actual same-world playable successor turn, real
model qualification and canon migration. No live story, main, DB, PC
or site modifications.


## 2026-12-11 — restricted native same-world successor session and archive boundary

Structural control history and projected physical restore e5544cf3 passed
all four required workflows: Engine 48629349483, External 48629349564,
Native Adventure 48629349535, Native Talemate 48629349676.

c0eba138 extends the diagnostic factory to build the actual selected
human name, omitting that identity from initial NPC seeds. 808715fc
adds migrate(): fresh native identity-bound PlayerEntity/GM construction,
then existing combined checkpoint restore using the exact reviewed
ledger projection, original other NPC state, original world clock,
stock, routes, notices, macro and physical history. The selected NPC is
removed from the AI roster, the deceased actor retained as terminal
identity, the old stop flag cleared, and old player-specific pending
observations/access removed. Only the successor's actual saved memory
is installed into the human entity. No inherited human action or old
player component state. The original source checkpoint remains intact.
The function verifies preserved state before returning a stopped session.

First qualification is intentionally restricted: co-located HOT actor,
fixture model, no unresolved physical encounters, no active
player-specific clues/knowledge journal/inner voices/faction standing,
no incompatible custody/travel policy or pending scheduler work for
the affected identities. Remote/cold active control, per-character
story knowledge and faction standing migration are separate work;
the prior detached cold memory path remains valid. No claim that this
works for an arbitrary canonical world.

8156a990 adds actual native human play, verified new actor and source
view, protected personal memory, conserved resources and subsequent
restore tests. 8cb47e11/cd77339e seal the exact terminal-to-successor
boundary and optionally reference the validated former paired archive;
retired inventory and successor NPC identity/emotional state remain in
a private manifest, not narrator input. New segment source validation
requires preserved journal overlap and the exact migrated boundary;
former player turns cannot be attributed to the new actor.
eb55630c exercises the segment validation in the native test.
This is not yet a full cumulative native Talemate segment writer.

Engine/External passed 8156a990, Engine passed eb55630c at the time
of this record. Actual native same-world turn qualification pending.
No main, live DB, PC, site or canon edits. Next: resolve any native CI
failures, then qualify real model and broader migration/canon mapping
rather than adding unneeded standalone mechanics.


## 2026-12-11 — successor qualification failure, macro restore fidelity and real-model readiness

The same-world successor test at eb55630c failed in native Adventure
48630886454 while comparing the restored macro checkpoint. Other nine
military tests passed. 37048a94 / 22b30af2 compare JSON values of every
native restore input, ignoring only UI component_info not consumed by
the original generic loader. 66b309ec adds a real macro roundtrip and
tampered native-state regression. Native CI 48631707806 identified the
first mismatch precisely: Gaia's World news.current_value after restore.
The first repair dbb7bd4d invoked native subscriber hooks again, but
native CI 48632217348 then failed at Census of the peoples. Those hooks
can own delayed delivery and shared scheduler state. 34941239 replaces
the second invocation with the original base Subscriber.set_state on
the exact saved cached current_value only. It does not rerun transport
hooks or manufacture deliveries. Full restore-state comparator and
existing native future-cycle regressions remain intact. Latest native
qualification is pending; same-world human successor turn is NOT yet
verified.

31a88d61 extends scripts.native_model_probe with --out (exclusive private
receipt creation), records actual installed Ollama generation/embedding
digests, and checks them before and after the probe. No automatic
download or endpoint expansion. 3119a929 / c61b60cc add and test a
private review gate for recent and old memory probes on identical actual
installed artifacts. Fixture results are rejected, and an independent
review must bind both exact receipts. This only qualifies private recall
and choice protocol; actual narrative semantics, autonomy, provider
isolation and canonical activation are explicitly not established.
Engine tests 48632373479 and External 48632373376 passed the receipt
contract. No real model was contacted in this step.

Local operator (after existing engine environment installation, with
already-installed model names) can run:
  python -m scripts.native_model_probe --model MODEL --embedding-model EMBED --out private/recent.json
  python -m scripts.native_model_probe --model MODEL --embedding-model EMBED --long-recall --out private/long.json
Review both private samples, then call review_probes with the bound
independent decision. The current capability gate remains synthetic-only.

A separate read-only source audit compared the old runtime status against
the live Notion endpoint and inventoried the active and canonical graph
tables. Private findings are in the established technical Notion page,
not in this repository. Do not copy raw world snapshots into GitHub,
Astra shared context or public CI. The transfer needs a source manifest
from both the active runtime and canonical graph, exact endpoint/version
selection, explicit excluded rollback versions, and mappings that do not
invent quantities or promote claims to facts. No source runtime or
canonical record changed. No live DB writes, main, local installation
or site modifications.


## 2026-12-11 — old-engine private capture and native restore progress

34941239 native Adventure 48632758986 and documentation head
19703975 / 48632845576 still failed the strict macro roundtrip at
Gaia.World news.operator_state[0].window.length. 264e68d0 restores
only native pure local operator states (rolling_digest, with_age,
deadband, combine_labelled) after bus replay, alongside the saved
subscriber value. It does not call transport hooks a second time.
Native Adventure 48633333325 advanced past the macro tests and the
first native successor migration; the successor test then stopped
at seal_transition on a second capture. The pinned generic native
make_checkpoint_data increments checkpoint_counter on every capture,
without time or gameplay. 3cc58f0e excludes only this counter in addition
to UI component_info from macro semantic comparison; 2f9c37af reports
the exact changed transition field; 537ce88f tests repeated captures
on both source and restored worlds. Full successor turn remains
unqualified until native CI completes. No removal of inventory,
scheduler, knowledge or world-state comparisons.

a4532ec7, ae8f974a, e17a23b5, b4edfc52 add private source capture and CLI
using the existing local database connection. The host supplies the exact
reviewed stopped boundary (world, revision, minute, scene, source id,
source hash and endpoint), and the separate canonical graph identity.
Read-only repeatable-read captures world-scoped base tables, selected
canonical import batches and their source-linked population records;
registry rows and global definitions are classified separately. Sections
retain deterministic ordering, row counts, column metadata and row
hashes, plus a sealed envelope. Any unclassified table remains explicit.
A fresh read-only transaction rechecks the source boundary before output;
this is a point-in-time capture, not a write lock against future turns.
CLI refuses output inside the repository or overwriting an existing file.
Raw capture must remain private and outside GitHub, CI, provider prompts
and player-facing history. It is not a native checkpoint or automatic
conversion. Source-linked records outside selected imports must be
reviewed if necessary; no claim that every row in the database is copied.

84269d57 / 0339ab89 add source identity preflight: one living player,
exact actor/character-state coverage, claim access and relationship
references independently checked. No claims are promoted to facts,
nor are personal memories exposed in summary. 693f7206 and 5cd5f467
test boundary, deterministic hashes, invalid references, and the lack
of raw claim text in the report. Engine/External passed e17a23b5 and
537ce88f; latest checks pending.

Read-only database schema and referential-count audit were performed.
Private results and capture plan reside in the existing technical
Notion page. Full local capture CLI has not yet been executed against
the actual source database; no raw world snapshot was exported.
No real model inference, canonical migration/activation, DB writes,
main, local PC or site modifications.


## 2026-12-11 — exact per-actor mapping and native memory import rehearsal

All four required workflows for 537ce88f now passed: Engine 48633933847,
External 48633933784, Native Adventure 48633933782, Native Talemate
48633933774. This includes the actual same-world human successor turn
and restore, within the explicitly restricted fixture scenario. The
source export preflight 5cd5f467 also passed Engine, External and
Native Adventure. No broader canonical successor migration is implied.

Verified the existing legacy canon_known_claims SQL rule rather than
inventing a different knowledge model. a9cfaf28 maps each runtime ID to
one explicitly reviewed unique native name, with old actor/card/grounding
hashes, directed relationship references, exact captured source snapshot
identity and explicit unresolved issues. Only confirmed direct/reported/
limited_perception entries can become candidates; limited_perception
uses the perceived statement ONLY. Unknown, not_delivered and unconfirmed
claims are withheld without their text. The individual review projection
contains only exact candidate hashes selected for that actor, including
original access and channel. No assertion that a reported claim was
personally witnessed. 2ac7b39b tests isolation, missing sources and
colliding names.

50a6f6f4 / b1a740dd preserve and independently review exact own grounding
memory fields, characterization fields and directed relationship anchors;
no other actor's card is used. Traits and relationship assessments are
not silently turned into memories. Engine and External passed b1a740dd.
03e54910 stages approved recollections (including reviewed relationship
source memories) in the original Concordia memory on a disposable
synthetic checkpoint, requiring an exact source-to-native actor/location
binding. Source and target have separate immutable receipts. No new
event, no time advance, no ability or personality change, no global
facts or duplicate memories. No real model allowed by this adapter.
b3070b5e tests native memory import, restore, source immutability and
absence of other actors' information in both target and other memories.
Latest native qualification pending. a76fd4bc adds the local count-only
mapping CLI, requiring capture, explicit identity mapping, reviewer,
new private output outside the checkout.

A read-only source audit verified actor/card/source coverage, actual
legacy knowledge access categories, source-linked grounding and memory
field shape. Findings remain in the private technical Notion page.
No raw canonical payloads committed or sent to external providers.
Full real source capture and mapping have not been executed on the PC;
no real model inference, active canonical checkpoint, location/faction/
physical migration or Talemate archive conversion. No main, DB,
Notion canon, local PC or site modifications.


## 2026-12-11 — exact geography and polity projection, empty route safety

All four required workflows for b3070b5e (native personal memory import)
passed: Engine 48635229085, External 48635228860, Native Adventure
48635229114, Native Talemate 48635228906. The personal memory import
and isolation regression is qualified on the synthetic native fixture.
No canonical activation or actual installed model inference.

f00d7e6f / bc586cef introduce a private geography projection from the
exact old-engine capture. Preserve runtime places, actor position
references, canonical place/polity bindings, model rows, affiliations,
polity constituents, journeys, historical travel, and the original
Russian geography/state/organization/religion/legal catalog categories.
Canonical rules must match source ID/hash snapshots. Unknown positions
are explicitly unresolved, not new map nodes or inferred current
locations. Old political numerical model fields are retained with
their original meaning and not activated as canonical stocks. No
invented sovereignty, loyalty, trade, distances, or travel durations.
Historical travel is not a current route. Current routes require exact
source hash and independently reviewed positive duration; overlapping
modes are rejected because the native RouteBinding has a single duration
per directed edge. No reverse route synthesized.

3070e0e6 allows an empty reviewed route set while retaining the original
movement guard. af008687 / f4a06516 test local action allowed and all
unreviewed movement rejected. 104757ea / 2075a686 build a detached
original WorldLedger topology with explicit unique ASCII slugs because
the pinned native normalize_location_id strips Cyrillic. Original
display names survive; only explicitly reviewed edges are present.
The detached native ledger is not a playable canonical checkpoint;
no NPC placement, stocks, faction dispositions, calendar or memories
are activated. It starts at a diagnostic zero minute. 7bc1c699 adds
scripts.map_migration_geography, a local private CLI with explicit slug
and route-review files, count-only stdout and new output outside the
repository.

Read-only source audit verified the actual 12 place/polity calibration
bindings, source snapshots, and model references without mismatch.
The current legacy source has no travel_routes rows; unresolved
positions must not be resolved by guessing. Private counts are in the
technical Notion page. Engine and External passed 2075a686; latest native
route/topology regressions are pending. Full capture on the local PC,
canonical location review, physical state/ability migration, faction
stock/unit calibration and active-world construction remain outstanding.
No DB, canon, main, local PC or site modifications.


## 2026-12-11 — exact physical capability and prior-condition migration

All four required workflows for 2075a686 (native geography topology)
passed: Engine 48636413334, External 48636413643, Native Adventure
48636413636, Native Talemate 48636413460. The detached synthetic map
is qualified, not a fully imported canonical world.

913cc4f0 / 3e42d1cb preserve exact legacy ability statuses, source-backed
combat capability conditions and limitations, qualitative current
physical state, and bounded combat estimates without converting the
latter into mana, damage or power. Runtime/catalog status conflicts and
missing source provenance block profile review. Exact reviewed native
costs, required stocks and body dependencies are explicit, even if
empty. Conditional, forbidden and unestablished techniques keep their
statuses. No new capability is inferred. 134051cc stages the reviewed
profile through the existing native combined checkpoint restore,
requiring an exact source actor/location binding, rejecting overwrite
and preserving old records and stock. 9d333afb native Adventure
48637430535, Engine and External passed: original eligibility checks
reject insufficient mana, conditional and forbidden techniques, and
other actors do not inherit them. Talemate still pending at inspection.

46eb3b02 adds prior_condition as a distinct reviewed present restriction
in the existing physical condition ledger, with exact legacy origin.
7bfa9024 / 49424c19 require exact source field and independent review of
the remaining blocks, movement and optional recovery horizon. A missing
recovery time is not a permanent-injury assertion, nor permission to
erase the condition. No fabricated prior attack, date, lost body part,
death or recovery event. f609660f preserves existing permanent loss
error contract. 1aba7ceb adds native restore regression showing an
imported prior limitation blocks an otherwise eligible technique,
without new attack or time advancement. It cannot be healed without
established recovery. Native qualification of latest condition changes
is pending.

0b4d00ad / 0de28e0d retain original private magic-system and artifact
catalog records separately, including certainty and exact source.
A world law or artifact record does not grant knowledge, ownership,
power, immunity or a numerical coefficient. 9a54fdd6 adds local
scripts.map_migration_physical accepting capture, existing identity
mapping, explicit reviewer and new output outside checkout; count-only
stdout. No actual model call.

Read-only source audit verified the 34 canonical capability records,
10 overlapping runtime ability records, 20 estimates, source bindings
and qualitative condition fields. Wounds table is empty, which does
not establish that everyone is healthy. Private audit is in technical
Notion. Actual legacy conditions, resources and individual numeric
conversions remain independently reviewed work; no real source
capture or active canonical checkpoint was produced. Canonical
placement, native actor/faction construction, cumulative historical
perspective, actual model and rehearsal remain outstanding. No live
DB, canon, main, local PC or site modifications.


## 2026-12-11 — integrated migration plan and detached native assembly

All four required workflows for f609660f passed: Engine 48638011236,
External 48638011325, Native Adventure 48638011338, Native Talemate
48638011396. This qualifies the synthetic prior-condition import and
original physical eligibility/persistence, not canonical data activation.
Documentation head 359a7594 passed its three triggered workflows.

e262c429 combines the exact existing capture, actor identity/knowledge,
geography, routes and physical mapping receipts. Each projection is
rederived against the same source. Every actor receives a disposition:
human boundary, explicitly reviewed detached NPC, retained deceased,
unresolved location or awaiting review. No unknown position is assigned
a location. Exact card hash binds original role, personal goal and
speech/temperament fields. Existing per-actor claim and material review
functions select actual recollections, directed relationship notes and
separate characterization; physical profiles and prior conditions must
match the same actor/source, and holders cannot collide. 164c49ab tracks
unmapped capability codes, physical fields, unselected claim candidates,
withheld knowledge and unresolved world layers explicitly. Missing
native data is not evidence that a canonical capability/condition is
absent.

43af2ccd builds one detached native WorldLedger, reviewed map/guard,
cold NpcRecord roster, reviewed formative memories/relationships,
original ResourceBinding and PhysicalBinding, including imported prior
conditions. No resources deposited or legacy stock numbers interpreted
as canon. No NPC inference, scheduler, public story, time advance or
human action. Synthesized default inner voices are diagnostic only.
It is intentionally not an active AdventureSimulation checkpoint;
the private source/plan retain excluded actors and other layers.
Player physical state/inventory and political/macro initialization remain
unmapped. Unknown resource quantities must not be interpreted as actual
zero holdings; the detached stock ledger is simply unseeded.

1884af20 / 1f953afa test complete actor disposition coverage, same-source
validation, knowledge isolation, actor/placement collisions and explicit
unconverted fields. 0b9f49d2 tests actual native assembled roster,
Cyrillic names, personal memory seeds, physical restrictions and
empty-route guard together. Engine and External passed 0b9f49d2 and
164c49ab at inspection; latest native assembly qualification pending.

55c8f9cb provides scripts.prepare_migration_plan consuming the existing
sealed private source and mapping files plus explicit reviewed placement
records. 2ab0618b provides scripts.rehearse_migration_assembly producing
a new private detached structural receipt, never a playable save.
Both refuse inputs/outputs inside the checkout and existing outputs;
stdout is a summary without raw canonical prose.

Read-only legacy card schema audit confirmed the role, goal and
speech/character fields exist as text for each active source card.
Actual canonical field review, local capture, placement approvals,
complete native simulation factory (including removal of native
starter inventory/opening defaults), player state, world politics,
calendar, historical archive, real model and playable rehearsal remain
outstanding. No source database, canon, main, local PC or site changes.


## 2026-12-11 — opt-in resume boundary and active local native rehearsal

All four required workflows for 0b9f49d2 (combined detached native
migration assembly) passed: Engine 48639131424, External 48639131447,
Native Adventure 48639131436, Native Talemate 48639131444. Coverage
regression 1f953afa and documentation 2e48fcc4 passed their three
triggered workflows.

8324ef23 / cacc04d5 add a narrowly scoped pinned upstream patch
concordia-reviewed-resume.patch. The original constructor accepts an
explicit reviewed opening observation and player status, uses the
exact authored inventory even if empty, starts a relative diagnostic
clock at zero, and queues only that observation without recording a
new intro or refreshing the opening voices. Normal fresh game startup
is unchanged. aa173450 extends the verified profile installer; it can
upgrade only the exact prior six-patch profile and still rejects other
local edits. aa61f1fd / ab8f5571 forward the opt-in parameters through
the existing emotional Adventure factory. 0a078261 wires the new patch
into the native workflow. Engine/External/Native Adventure passed
cacc04d5 (48640794468/48640794645/48640794558), Talemate pending at check.

8ed021d9 creates open_rehearsal, which rederives the exact combined
migration plan and explicit resume review (observation, inventory,
status, reviewer/evidence). Reuses the qualified detached native
assembly for map, stock and physical state; then builds actual original
AdventureSimulation, PlayerEntity, GM and emotional NPCs from reviewed
seeds. Local NPCs are hot; only reviewed actors are seeded. Initial
exits are empty to avoid upstream auto-generated shortcuts; reviewed
directed edges are installed afterward. Validate actual location,
personal memory, inventory, condition, no intro, no elapsed time and
no additional player observations. Scope is synthetic and model must
be a trusted RichLocalMockModel fixture. Unresolved data are not inferred.
No real provider, no canonical source writing or new canonical scene.

ceb51f6b tests an actual independent local NPC action without consuming
human input, then one real native human turn. f6943995 extracts the
existing native roster verification for shared use; f8b82395 adds
snapshot_local/restore_local with native checkpoint, resource and
physical states, exact plan/resume hashes and local scope. Local receipt
intentionally excludes any fabricated Deep Time world, pending archive
or notice/journey layers. Restore validates identity, clock, journal,
world records, native roster/emotional states and human memory. b2e601b3
extends the test with fresh native restore and second human turn.
d9b1b05f adds explicit resume contract regression. Engine and External
passed b2e601b3; full native local gameplay/restore regression pending
at inspection. Do not call it qualified or a playable canonical save
until those tests and actual canonical integration pass.

Next: verify latest CI and fix actual native issues; map player state,
political/macro source data and historical Talemate archive, execute
private source capture and real model checks. Actual source review and
canon activation are not completed. Main, DB, Notion canon, local PC
and site untouched.


## 2026-12-11 — local gameplay qualification, restoration diagnosis, historical source review

All four required workflows for ceb51f6b passed: Engine 48641199733,
External 48641199738, Native Adventure 48641199551, Native Talemate
48641199739. This qualifies the first local synthetic NPC initiative
and subsequent human turn without default opening/inventory.

Extended save/restore test b2e601b3 failed at native NPC record comparison
in Adventure 48641429667 (12 other military suite tests passed).
9b538f57 adds exact mismatch path without values. Adventure 48642272014
identified npcs.Моряк.last_winning_voice. The upstream NPC council
component duplicates and writes ledger sub-minds and winning voice
during restore. ca13e03e reapplies the authoritative saved ledger
council after native load using NpcRecord.from_dict and existing
update_npc_sub_minds, requiring exact native serialization of the
saved definitions, winner and options. All other record comparisons
remain strict. Engine and External passed ca13e03e; native replay and
restore qualification still pending. Do not claim a completed fix.

200e81a2 inventories exact scene source ID/hash/body hash, retaining
all batch/version references. Explicit include/exclude/defer for each
source version, at most one included version per source, exact reviewed
nonoverlapping excerpts and personal access evidence. No automatic
latest-version selection, chronology inference, global knowledge or
replayed human actions. f8d02491 imports only these exact excerpts as
original Talemate NarratorMessage objects with native source perspectives,
in a fresh private reference archive separate from active history.
No calendar-to-minute invention; no source body or excluded passage
sent to the scene. f0b10f03 / 0b6f1fd4 add actual native archive isolation
regression to the existing joint checkpoint suite.

3b87e478 / 3cf7327b validate both captured current canonical/runtime
checkpoint rows, exact reviewed current scene source/hash, current
protagonist card, source actor conditions/profile and calendar label.
Player resume requires independently reviewed inventory completeness,
explicit status/observation and source excerpts. Unknown inventory
cannot be treated as empty. Evidence must be exact current scene/card
or excerpts approved in the version-reviewed historical receipt; an
older version of the active scene/card cannot establish the boundary.
This is evidence validation, not automatic semantic qualification.
07ead401 adds source-version, knowledge and inventory tests.

Read-only source audit confirms both current checkpoint rows match
exactly, including date and choice boundary. Historical snapshot
inventory contains repeated references and multiple versions; see
private technical Notion for counts. No complete source capture,
actual scene adjudication, real inventory reconstruction, canonical
archive activation, real model or full world migration yet. Latest
new test runs pending. Main, DB, Notion canon, PC and site unchanged.


## 2026-12-11 — restored local cycle and reviewed native macro attachment

All four required workflows for ca13e03e passed (Engine 48642999874,
External 48642999979, Adventure 48643000169, Talemate 48642999939).
The local synthetic migration rehearsal now passes NPC initiative,
human turn, checkpoint restore with exact winning inner voice, and a
second human turn. All four for 0b6f1fd4 also passed (Engine 48643251039,
External 48643251169, Adventure 48643251197, Talemate 48643251105);
the legacy historical Talemate perspective archive regression is
qualified, not an actual canonical archive import.

Read-only legacy database schema and model audit confirms that the
political data are explicitly provisional normalized simulation
resources, not census, treasury currency or army headcount. All
eight current rows match their initial model counters. Legacy
faction_tick advances in local 1440-minute intervals; original Deep
Time fire_and_iron uses 25-year scenario ticks. Neither cadence nor
stock units are automatically mapped to the other engine.

0b96dc2d preserves initial and current political model counters
separately, validates exact geography/source and requires a complete
include/defer disposition for each polity. New native population,
labor, yield and stock values must be independently specified in
diagnostic units. The generated native map is not canonical geography.
eae18d0e uses the pinned Deep Time scenario's existing overrides
mechanism to replace the built-in polity roster with explicit specs,
checks available recipes, goods, yields, exact roster and starting
stocks, and persists the configuration for native restoration.
38b8527d tests private source scope, counter distinctions, and review
validation; Engine/External passed. bd34f97b adds real native economy
cycles, conservation and restore regression. Adventure 48644667549
failed at the data loader import; 474f0619 fixes the import to
examples.deep_time.world.data (as in upstream game.py) and detaches
the saved specs. Native repeat still pending.

e500370c binds the reviewed native diagnostic profile and explicit
cycle cadence to the exact integrated migration plan. 8d68f688 allows
an opt-in macro attachment in local active rehearsal, synchronized
explicitly at a stopped boundary, included in snapshot and checked
against the exact review on restore. No implicit macro cycle in a
snapshot, no omniscient macro report delivered to local NPCs, no
canonical activation. 3093aa68 / e3de1c1c extend the synthetic local
gameplay test with two reviewed diagnostic polities and checkpoint
continuation of both layers. Engine/External passed e3de1c1c; latest
native tests pending. No claim that the new joint macro/local cycle
is qualified.

Full actual capture, source-specific review and canonical activation
still have not occurred. Actual economic units, political relations,
population, geographic macro map and calendar rates remain unqualified;
the new calibration is a test-only facility, not permission to invent
those values. No real inference, DB writes, canonical changes, main,
PC or site modifications.


## 2026-12-11 — supplemental history qualified; source encounter perception

All four CI workflows for 6840935d passed (Engine 48646712374,
External 48646712409, Adventure 48646712356, Talemate 48646712436).
The existing live historical supplement can be reviewed without changing
the immutable old database capture.

e31405c8 / ff014394 introduce source-bound fixed encounter review of
actor identity, original speech mode, coarse and detailed placement,
explicit player-facing label, established name knowledge and local
perception. All placed NPCs need explicit review. d3c24deb binds a
real reviewed draft to exact source actor and grounding source/hash,
without pretending that unexported row hashes have been computed.
84eea1a3 adds explicit speaker-specific translation bridges; absent
companions may still be mentioned if actually known, but explicitly
undisclosed identities remain protected. No automatic language acquisition
or identity reveal.

d5390071 / 9f633c04 / 26602c92 add an independently reviewed local
native journal projection, with exact base/candidate origin, journal
continuity, unchanged placement, visible vs omitted resolution entries,
untranslated vs direct/nonverbal/translation channels, explicit prior
utterance and reviewed speaker-specific translator. The first local
turn can start with an empty journal. The narrator receives only the
reviewed passages, not the native actor IDs or raw journal. A conservative
literal identity guard is supplementary to semantic review, not a proof
of privacy. This is a fixed-boundary review facility, NOT an automatic
room-level native observation ACL or guaranteed linguistic inference;
native agent input and raw observation queues still need qualification
before real gameplay. Do not send unreviewed output to a player.

0744eaa5 / 9ca11b15 test source and projection contracts including
unauthorized translation, hidden names, offscreen positions and stale
source drafts. Engine and External passed 9ca11b15. ae5dc6db / bfb7ea7c
exercise the same projection against an actual native autonomous
fixture action; latest native regression still pending. b0bf3821
adds scripts.prepare_migration_encounter to bind reviewed local files.

Actual source review: the seven local NPCs of the stopped scene were
reviewed against exact DB grounding metadata, the live scene and the
relevant personal language cards. The private updated local draft
Edward_migration_review_294_v2.zip contains encounter_draft.json, earlier
boundary and supplemental history files. It is not a full database
capture or active simulation. No hidden real name is placed in the
player-facing draft. The local translation bridge is conservative and
does not assert complete ancient-language translation. No source/canon,
DB, main, local PC or site changes.


## 2026-12-11 — reviewed native inbox and batch private migration preparation

All four CI workflows for bfb7ea7c passed: Engine 48648718538,
External 48648718681, Adventure 48648718514, Talemate 48648718429.
Qualified the actual native autonomous fixture action and independently
reviewed player-facing projection; this is not canonical gameplay.

4997e470 adds an opt-in quarantine at the original native
ObservationQueue.add seam, shared by MakeObservation and
TopicObservations. Existing approved resume observation stays in
the original queue. Subsequent proposed raw observations are held
per recipient and exact ID/hash; the independent reviewer supplies
explicit delivery or omission and exact reviewed text. A stale
receipt cannot be replayed. No native LLM fallback or formatting
rewrite accepted. Player text receives the explicit hidden-identity
literal guard. 1c30a402 attaches the quarantine to the exact reviewed
encounter and preserves its private state in local snapshots/restores.
6031fea7 tests actual native queue delivery, NPC personal memory,
omission of unrevealed text and restoration of pending observations.
All four workflows passed (Engine 48649871713, External 48649871721,
Adventure 48649871679, Talemate 48649871676).

584e9234 / c1d53d42 require reviewed pending observations before a
subsequent explicit native world step, reject a changed fixed roster
or location, and refuse multi-agent sim.play in this opt-in diagnostic
mode. b4943c0a verifies the actual native approved queue separately
from quarantine at snapshot/restore; f8a6b219 tests these additional
constraints. Engine and External passed f8a6b219 at inspection,
native repeat pending. This does not constitute a room ACL for all
native observe calls or prove model language/knowledge behavior.
There is no full player-turn runner in this guarded mode yet.
Direct native observation paths and real-model inputs need review.

005564b5 extracts the existing read-only capture_current transaction
and final stopped-boundary recheck for reuse. f6ccb097 adds
scripts.prepare_migration_bundle: accepts the existing reviewed ZIP,
validates that all three JSON source files share one boundary,
captures the source via configured database connection or consumes a
previous exact capture, emits the immutable capture and independent
identity/geography/physical/economy/history/player/encounter/personal
material projections outside checkout, and reports blocked stages.
No auto-approval of missing values or final plan. 31b95613 tests ZIP
boundary matching and independent projections; latest CI pending.
The actual v2 ZIP structure was inspected: two historical excerpts,
seven encounter rows, all three JSON boundaries exactly match.
No actual full capture performed in this runtime. No database or
canon modification, real model invocation, main, local PC or site
changes.
