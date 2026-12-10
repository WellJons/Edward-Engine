# Native combined world and scene snapshot

Original Talemate Scene.serialize/json, load_scene_from_data,
insert_message_at, set_source_perspectives, scene-time and native revision
documentation were inspected. Native revisions restore scene-local state
but not external shared world files. The existing joint Adventure checkpoint
already owns local/macro/resources/transport serialization.

The synthetic pair checks the world snapshot boundary, exact reviewed
source entry content in the original native ledger, native Talemate history,
player view and the scene clock. The original Talemate source archive stores
the exact reviewed source (not a model-generated draft), with original
message/perspective APIs. The private market disclosure from the same world
boundary is retained separately in Talemate knowledge; not put into the
player's passage. The whole envelope is director-only and integrity-checked.
External shared context, linked agent settings, and node files are refused.
The first archive uses the saved world minute as a scene-time anchor;
it is not a canonical calendar or per-message time reconstruction.

CI generates a real original Adventure turn, native macro publication,
delayed private delivery, shipment still in transit, closed route and native
world checkpoint. The original Talemate environment then imports the reviewed
source and the delivered report, pairs the snapshots, rejects modified
boundary or action, and loads the original scene format. No model-generated
prose is approved by this test.

Limitations: paired snapshot, not an atomic multi-store transaction; world
restore must be performed separately through its existing verified factory.
No native Talemate revision database, external vector memory index, shared
world, assets or ongoing time-passage integration. Not a general timeline
or automatic semantic verification. Caller must be trusted, both engines
quiescent, and restore into new isolated sessions. Hash is not authentication.
Only synthetic data and fixture models; canon unchanged.

## Guarded native world profile

The cross-environment CI now applies the pinned directed-observations,
foreground route guard, and location-observations patches before creating
its Concordia packets. The actual human-input turn runs with RouteBinding
already attached and without a movement permit; its player stays at the
origin. The joint Talemate fixture verifies the native knowledge and movement
policy markers. This verifies a nonmovement reviewed turn with the guarded
runtime, not every possible action or a real model.

## Round trip through both native runtimes

The synthetic cross-engine source now additionally contains a real Cold NPC
journey started by the original daily routine and native SimTimeScheduler.
A reviewed movement mode and prepaid supplies are attached using the native
StockFlowLedger. The paired Talemate test verifies that journey metadata
stays out of its player-facing scene, loads the native scene, and writes
the actual verified paired snapshot to a temporary file. The next isolated
Concordia process reads that exact snapshot, uses the original native
world restore with the matching factory, completes the journey after its
remaining time, verifies the shipment and report, and checks that no extra
provisions are consumed. No real model or canon involved. This round trip
is still not an atomic multi-store transaction or continuous narrator loop.


## Cumulative native session rehearsal (2026-12-10)

First-play gate: use the original Adventure human input, asynchronous play
loop and saved state, not a bespoke turn engine. The original Talemate
Scene.insert_message_at, TimePassageMessage, perspective APIs and
load_scene_from_data continue a restored native scene. The new bounded
schema-2 session envelope links the existing native checkpoints and reviewed
turns rather than storing another narrative or clock implementation.

`python -m scripts.native_session_rehearsal --out external-runtime/adventure/native-session.json`
runs in the fully prepared Concordia environment. It attaches emotional
NPC components, physical context, resources, route/journey binding, private
notice transport and macro clock before the first turn. A deterministic
fixture model supplies two admissible nonmovement actions and one rejected
unauthorized movement proposal between them. The rejected branch cannot be
captured, and the next turn restores the previously approved native world
with fresh human input. The first turn and the final world are exported
privately; the fixture review does not generalize to real model output.

The cross-engine CI imports the first reviewed turn into Talemate, restores
the first paired native checkpoint, appends the second reviewed turn with
a native time passage derived from the exact world boundary, then saves
and restores the cumulative native scene. Every approved human action must
match the actual world journal; no skipped/unreviewed human action, changed
source, changed time passage or extra archive message is permitted. The
first session source IDs and exact messages remain intact. Each turn also
runs through the original narrator prompt with a mocked model response;
drafts are not inserted into the approved history. The final paired save
is passed back to a fresh Concordia process for a third human turn.

The Concordia two-turn rehearsal passed in native CI 227dc06c
(48511154875). The cumulative Talemate pipeline and subsequent third-turn
restore are separate updated CI coverage. This is a bounded eight-turn
synthetic archive (no journal eviction); not a continuous interactive
narrator process, real-model rehearsal, canonical migration, independent
semantic review or atomic multi-store publication. The elapsed time
message represents the difference between reviewed boundaries, not exact
subscene action timing. The fixed fixture cannot establish narrative
quality, autonomous offscreen macro behavior, or model performance.


## Individually reviewed native turn (2026-12-10)

Reuse the same pinned AdventureSimulation.play, HumanActComponent,
combined checkpoint, journal projection and Talemate native archive.
`scripts.native_turn` exposes separate synthetic propose/approve operations.
The former creates a disposable native session from a fresh fixture or
a copy of an approved paired checkpoint, admits exactly one explicit
human action, optionally authorizes an exact user-requested destination,
runs the native loop and synchronizes the existing macro clock.
Rejected native route proposals cannot become candidates. Neither the
previous save nor the live story is modified. No extra world simulator.

The sealed private candidate contains the actual complete native world,
the previous pair hash and exact projected candidate consequences. It
requires the complete prior player-action sequence and unchanged prior
native journal prefix; journal eviction is refused. Entry kinds are
not proof of perception. `approve` requires the entire reviewed
candidate world hash, individually reviewed consequence ID/hash pairs
and an explicit review evidence reference. It reuses the same
`_reviewed_log_turn` projection as the original live exporter.
An approval is not a pair or a publication. `archive_candidate`
validates the candidate, approval and base, then uses the existing
native first/archive or restored/append scene paths to produce the
new pair. The existing message IDs must match the base. Other scene
changes are not automatically accepted.

`review_draft` separately binds exact narrator output to the reviewed
turn. Player action is verbatim, native NPC resolution is verbatim,
block identities/order are checked, and a trusted semantic reviewer
must approve the exact draft hash. `approved_readout` supplies prose
only if the latest sealed native pair matches that receipt. The source
archive remains authoritative; this does not add a separate story engine
or automatically publish text. An integrity hash is not independent
semantic review or authentication.

Local commands (run in the prepared Concordia environment):
`python -m scripts.native_turn propose --fixture --action "Inspect the ferry gate." --out external-runtime/candidate.json`
and `python -m scripts.native_turn approve --candidate external-runtime/candidate.json --world-hash REVIEWED_WORLD_SHA --entry ID:REVIEWED_ENTRY_SHA --evidence REVIEW_REFERENCE --out external-runtime/approval.json`.
Both accept --base for a fixture continuation. For a fresh actual
local-model turn replace --fixture with --model and --embedding-model
using already-installed local Ollama names. Real-model continuation is
not enabled yet: the saved model/embedding configuration needs binding
and validation. New real candidate checkpoints are marked to prevent
restoring their memories through the fixture continuation command.
No real model is invoked in CI. The CLI has no direct standalone
Talemate archive/narrator worker yet; native archive and real template
rendering are exercised inside the existing isolated Talemate test
harness. No production interactive UI or automatic semantic reviewer.

Native individual-turn tests passed on 299da415 (48515594561).
The same commit passed the cross-engine suite with approved candidate
archival and third-turn restore (48515594716). Further coverage adds
first-turn archive, sealed readout, actual narrator draft review and
third-turn staging through the new individual-turn API. The final
expanded CI is separate. All fixtures are noncanonical, bounded to
eight turns, and no private story data is imported.


## Model-bound continuation and standalone narrative worker

The previous fresh-only restriction on local model turns is superseded
by a model profile for new diagnostic saves. The original Ollama client
list API provides the installed artifact digests for both generation and
embedding models. The adapter records normalized tags, SHA-256 digests,
and the exact validated local endpoint. Missing/ambiguous artifacts,
remote endpoints, and changed profiles are rejected; there is no pull.
The pinned Concordia OllamaLanguageModel constructs a default client
and ignores its per-call timeout, so the existing factory binds its
native client to the validated endpoint with an explicit request timeout.
The embedding client uses that same endpoint. The turn checks the
installed fingerprints before starting and after capture. This detects
ordinary tag replacement, not a malicious server or a transient swap
between checks. The matching profile is required for subsequent staged
continuations. Legacy unbound real-model saves require explicit
migration; old fixture checkpoints remain compatible. This is not
evidence of actual real-model restore quality.

Use the existing native_turn propose command with --model,
--embedding-model and --base for a compatible diagnostic continuation.
After explicit world/visibility review, export only the reviewed turn:

    python -m scripts.native_turn export-reviewed --candidate external-runtime/candidate.json --approval external-runtime/approval.json --out external-runtime/visible-turn.json

Include --base when the candidate was created from a base. The sealed
approval and candidate remain director-private. The renderer gets the
visible turn alone.

The new scripts.native_narrator uses the pinned Talemate
NarratorAgent.paraphrase, Prompt.request, native Scene, original
OllamaClient and the original template tree. It runs in a separate
Talemate Python environment:

    python -m scripts.native_narrator --model YOUR_LOCAL_MODEL --input external-runtime/visible-turn.json --out external-runtime/draft.json

Run with the Talemate environment's Python from the Edward repository
root. It initializes a transient local client config, no loaded story,
a viewer-only scene, disabled history retrieval and RAG, no editor
rewrites, temporary scene directory and built-in prompt priority.
The worker asks for Russian limited-perspective narration and does
not auto-advance, resolve actions, or archive a draft. The current
single-turn renderer does not provide continuity from prior prose; that
requires an explicitly reviewed viewer-only history projection. A
trusted semantic review is still required. No claim of OS sandboxing,
provider isolation or independence from arbitrary modified/untracked
executable code. Real model and hardware testing is still pending.

The model profile tests pass on CI 48517816060 (both OS), and native
Adventure 48517816160 passed. The standalone narrator and restored
base mismatch tests are added to the cross-engine fixture CI; latest
results must be checked before activation. A mocked native client
response verifies prompt construction, not real Ollama inference.


## Viewer history in the isolated native narrator

The prior viewer-history restriction is superseded by an optional
reviewed continuation packet. The existing `native_turn export-reviewed`
accepts `--with-history` (and `--base` for continuation).
`export_context` validates the candidate/approval/base and projects
only the prior approved turn envelopes and current approved turn,
never the complete world or Talemate save. `checked_context` enforces
the complete consecutive bounded turn sequence, same viewer/run,
nondecreasing time and disjoint source IDs. This is integrity and
structural validation, not authentication of an arbitrary input file.

The pinned Talemate `agents/summarize/context_history.py` already
delegates gated perspective history to
`knowledge/context.py:project_character_history`. The standalone
renderer reuses that original function with native source messages and
audience views reconstructed in a separate read-only temporary scene.
The original narrator paraphrase template receives the resulting
history via its existing scene.context_history entry point. Native
token accounting chooses a suffix within a capped 4096-token budget;
the renderer has no unrelated RAG or global memory query. The active
narration scene stays empty and uncommitted. Previously approved exact
source text and elapsed world time are the source, not generated
summaries or unreviewed narrative prose. A draft can carry a prior
turn hash that is checked against the actual approved pair before
readout. This does not yet retain previously approved stylistic prose
or perform long-range emotional semantic retrieval.

The fixture cross-engine test covers prior visible text reaching the
second native prompt, absence of rejected/private state, truncated
turn history rejection and readout rejection when the prior hash differs.
Actual real-model behavior remains untested.

## Long-session acceptance and remaining limits

The pinned Adventure world_ledger.py native narrative journal retains
only its last 2000 entries (record_narrative, lines around 2088–2090).
The diagnostic eight-turn bound and complete journal prefix check are
deliberate. Removing only the eight-turn check would eventually fail
on evicted history, and repeated source text may be coalesced by native
recording. Do not equate passing two/three turns with long-term canon
preservation. Before expanding, audit upstream Talemate stored-view
summaries, history selection, source references and revision support,
and Adventure journal retention / repeated-action recording. A durable
reviewed archive must prove continuity across journal eviction without
reconstructing omitted facts, retain precise event IDs and validate
rollback across archive boundaries. Use a single world authority.

The user did not request stopping engine improvements for the sake of
a first playable release. Keep the distinction between first playable
and target quality. Major target-quality gates include real-model
multi-turn runtime and latency; durable memory and long-session replay;
autonomous local and macro decisions with actual consequences; grounded
combat, magic and social consequences; private canon migration and
representative emotional/dramatic scene rehearsals. Avoid a fictitious
completion percentage or precise number of chat turns. Keep advancing
the existing engines and reuse upstream mechanisms, not more engines
or parallel state stores.


## Reviewed archive across native journal rollover (2026-12-10)

Previous viewer-history test failed because the original perspective
projection formats messages via Scene.conversation_format, which calls
the native summarizer's scene_history_format. The isolated renderer now
instantiates original SummarizeAgent without a model client. The
ordinary two-turn/three-step cross-engine qualification passed
(48524573312); the original perspective history reaches the actual
narrator prompt.

The native Adventure journal is a contiguous suffix capped at 2000.
The existing cumulative native Talemate archive holds the exact
previously reviewed visible source messages; it is not another world
authority. The diagnostic sequence now permits up to 256 approved
turns instead of eight. At each new staged boundary, the complete
retained overlap with the actual prior approved native journal must
match byte-for-byte in its JSON representation; only a front eviction
at full native capacity is accepted. IDs must be positive, consecutive
and unique, and the newly appended suffix must contain exactly one
explicit player action. A complete window rollover without overlap
fails closed. Latest reviewed source entries must still be present
in the native journal. Retained old source IDs must match their
reviewed projection, and older evicted ones remain in the already
reviewed Talemate archive. A first candidate cannot begin after
eviction. No unreviewed player action may appear in the retained
journal. This trusts the previous approved pair; a digest alone
does not authenticate a rewritten historical save after eviction.
Keep independent approved checkpoints for rollback.

Native upstream append_narrative_entry previously deduplicated equal
kind/text across its last four records, regardless of speaker, place
or tick. The guarded profile adds actor/location/tick equality to
that existing check, while preserving native same-tick duplicate
submission handling. Original unbound behavior is unchanged.
Repeated same-tick inputs still need a separate explicit input
identity if a future runtime allows multiple player turns without
a tick advance. The native server's submit_player_action and
foreground resolver both call record_player_action, hence the
same-tick guard is not simply removed.

The existing unified qualification supports
`python -m scripts.native_session --rollover`. It fills the actual
native ledger to 1999 entries using private fixture records, restores,
adds 100 more, completes a second native human turn, restores the
cumulative Talemate archive, verifies its first reviewed event reaches
the narrator, and attempts a third native turn after the shared save.
No real canon or model. Normal and rollover runs are part of CI.
Additional unit tests reject gaps, duplicate IDs, truncated non-full
suffixes, overlap rewrites, full window loss and regression of IDs.
Engine tests 48524998746 passed. The new rollover and guarded
deduplication tests are pending final CI verification. The increased
256-turn cap is not a measured 256-turn playtest or an unlimited
archive. Long-range semantic recall, native reviewed summary
coverage, performance and real-model narrative evaluation remain
separate requirements.


## Semantic recall of older approved viewer events

The earlier NPC recall qualification (48528310949) completed successfully.
For narrator recall, the pinned Talemate source already provides
`knowledge/memory.py:audience_documents`,
`agents/memory/audiences.py:AudienceMemoryMixin` (revision-aware index
reconciliation and fail-closed audience query), and
`agents/memory/__init__.py:ChromaDBMemoryAgent.multi_query` (native
semantic ranking, recency/diversity, multi-query merge and token
budget). Its `rag.py` normal agent flow is designed around the live
scene and may derive queries from other history or authored information.
The isolated paraphrase template receives context through
`scene.context_history`, not through a normal live RAG action.
Reuse the native lower-level retrieval path with the exact current
reviewed player action and up to three approved consequence cues.

`integrations/adventure_narrative_recall.py` builds an ephemeral
Chroma collection in the narrator's existing temporary workspace.
Only the detached viewer-only approved history scene is indexed.
The actual native audience reconciliation and `multi_query(viewer=...,
typ="history")` are used; disable recency penalty and optional
downloadable reranker to allow older matching episodes. Cross-check
every retrieved document against native audience_documents and the
original reviewed message marker; ignore synthetic elapsed-time
markers. Cap at 768 native tokens and eight distinct original
entry IDs. No database is retained as a second authority.
The optional recall section takes at most one third of the currently
available context budget; chronological native perspective history
continues to supply the remainder. Recalled events are explicitly
labelled past, not current actions. The active renderer scene remains
empty and the narrative is still a draft.

`native_narrator --embedding-model INSTALLED_LOCAL_EMBEDDING` enables
this path when passed a reviewed continuation packet exported with
`native_turn export-reviewed --with-history`. The optional Chroma
EmbeddingFunction delegates to the existing installed local Ollama
embedding API, checks model artifact digest before and after each
embedding operation, no download. Default behavior without this flag
remains recent perspective history. Native recall reports original
entry ID + reviewed entry digest in the draft (retrieved candidates,
not a claim that every candidate was inserted into every prompt).
`review_draft` validates the shape and prior ordering; approved_readout
checks exact source digests against the sealed prior turn sequence.
This is source binding, not independent semantic review, perfect
information isolation, or an authentication mechanism.

Expanded fixture test: actual native Chroma retrieval against the
previously paired source and negative wrong source digest; separate
25-turn synthetic approved-envelope history with long unrelated
reports pushes the original brass-hinge passage beyond recent
context. Compare prompts with and without native semantic recall,
check retrieved original ID, and no private/rejected marker. Only
embedding and generation are controlled fixtures; no 26-turn world
simulation or real language model. Native CI 48531561221 is pending.
General tests 48531390549 passed. The transient index is rebuilt each
render; indexing latency and long-range context quality require actual
model/hardware measurement before production use.


### Follow-up recall selection and local embedding efficiency

CI 48531984255 failed the long-history old-source assertion; the native
short history query and prior source digest checks completed before it.
The test expected the first consequence rather than identifying the
exact hinge source. Do not equate that assertion with a proven engine
fault. The pinned native multi_query merge also suppresses
near-identical vectors by default. Configure mmr_threshold=1.0 to
avoid suppressing different events merely because they are similar;
filter weak cosine matches (distance >= 0.8), bookkeeping and oversized
entries before native merge. The fixture now distinguishes exact hinge,
related ferry cues and orthogonal routine notes, and verifies the exact
source ID selected by text rather than array position. This threshold
is provisional, not calibrated for real models.

The isolated narrator uses native project_character_history entries
(type="dialogue") and message IDs to omit recall already present in the
recent window. Select individual older episodes within one third of
the prompt budget, capped at 768 tokens, rather than dropping the
entire recall section when one result does not fit. The draft's
recalled_sources now records only older sources supplied to the
context_history call, not all retrieval candidates. The union across
calls is validated against the reviewed prior source hashes. No claim
that the model used those facts appropriately. Short-history test
expects no duplicate old section; exact valid and forged historical
source reference checks remain separate.

Local embedding adapter uses the existing Ollama client and checks
installed artifact digests before and after each request to the
adapter, including cache hits. Batch up to 32 unique exact strings,
bounded in-process LRU of 512 texts, reject missing, nonfinite, zero
or mismatched-dimension vectors and refuse silent input truncation.
The cache disappears with the worker, does not persist knowledge or
collapse event identities, and is not an incremental cross-turn
index. Fixture tests cover 35 inputs, repeated strings, cache hits
and model replacement. Actual inference and latency not measured.
General engine tests 48538432881 passed. Latest full native cross-engine
CI 48538687879 is pending at this writing; do not claim long recall
is qualified before the run succeeds.


### Identity-preserving semantic recall and causal storylet gate

Latest follow-up native runs 48538432746 and 48538687879 failed the
exact long-recall assertion despite the earlier 48538154031 pass.
The native multi_query merge compares MemoryDocument strings, which
is insufficient for distinct equal-text historical facts. The recall
adapter now calls the original audience-scoped memory.get inside
audience_operation, with bounded candidate count (up to 128 per cue),
distance/source-ID ordering, and per-cue round-robin merge. Dedup is
by native document ID; the existing strict budget and approved source
checks remain. No second vector store. Native run 48558684021 reached
the subsequent batching test, proving the old-source and recent-dedup
assertions passed in its ordinary session. Its failure was the test
comparing NumPy arrays via ==; corrected with NumPy array assertions
in dba3a1ad. Full normal and rollover qualification on the final code
remains pending (48559320370).

Upstream dramaturgy audit: pinned examples/adventure/story_state.py
provides Truth, Clue, Storylet, native preconditions (fact_is,
clue_discovered, npc_present, relationship_contains, clock_between,
fired_count_lt etc.) and effects; StoryDirector.eligible/pick/fire_storylet
and on_delta own the actual causal state. No new plot engine is needed.
Original on_delta can infer an offered beat from words, fall back to
an offered payoff/climax/clue_gate even if not represented, and accept
a reported ID without revalidating its eligibility. It also appends
key specifics from the authored beat to the journal. Guarded profile
changes only this foreground storylet acknowledgment seam: explicit
model proposal beat_used must identify an offered, currently eligible
native storylet, in the actual active location, for the player
foreground resolution. No forced fallback, automatic keyword inference,
special upstream ending remap, or supplementary beat-specific journal
text. Once-only constraints remain native. Underlying unguarded behavior
unchanged. Warm and clock storylet paths and other native clue inference
are NOT yet qualified by this change. An eligible explicit beat is a
candidate world mutation, not proof it truly happened or that player
consent exists; existing staged director semantic approval still
required. Do not equate this with automatic semantic review or a
complete dramatic system.

Actual native regression in test_native_turn_review.py uses an
authored synthetic promise, fact_is, location_is and npc_present,
then tests missing prerequisite, offer without explicit acknowledgment,
unoffered ID, NPC foreground acknowledgment, cancelled prerequisite,
eligible explicit proposal and once-only state. Reuses native
StoryDirector and fact storage, no separate thread authority. Adjusted
later scheduled-journey hunk offset for the pinned patch profile.
CI 48559320436 pending. No canon/world database/PC changes. Next:
confirm both CI results, establish source-linked thread setup from
actual approved narrative and audit independent off-screen storylet
effects and hidden clue disclosure before introducing canonical arcs.


## Scoped autonomous Warm-NPC actions (2026-12-10)

Previous final native CI 48559320370 (Talemate) and 48559320436
(Adventure) completed successfully, including the final narrative recall,
cache, normal/rollover session and causal foreground storylet regression.

Pinned upstream audit: examples/adventure/story_director.py already has
WarmMove, choose_warm_move, apply_warm_outcome, native eligible and
fire_storylet. FastSceneResolver._resolve_warm_turn in
adventure_specific_components.py consumes a Warm decision and originally
adds a physical trace locally and in every expanded adjacent location,
then applies automatic reciprocal relationship knowledge, faction effects,
clue movement and rumors from free text. These are not grounded
communication or physical resolution. Reuse the native scheduler, world
clock, WorldLedger and Storylet state; no new timeline or world database.

The additional exact pinned patch concordia-offscreen-storylets.patch
(after terminal-NPC patch) delegates the guarded Warm choice and
resolution seams to RouteBinding and integrations/adventure_offscreen.py.
Unguarded upstream behavior is unchanged. For diagnostic authored beats:
- Require an actual living Warm NPC, exact remote location (not the player
  location or a transit location), native eligibility, actor-specific
  npc_present and location_is, once-only storylet, edward-offscreen tag.
- Allow at most eight set_fact effects on bounded edward.offscreen.*
  fact keys, each with a matching fact_is old-value precondition. These
  are source-authored actor-appropriate opportunities, not a way for an
  LLM to write arbitrary facts or directly move people/resources.
- NPC may explicitly EXECUTE the offered ID or DEFER NOW. The two-word
  defer is necessary because native CleanNpcActComponent substitutes a
  default action for one-word output. Permit only the exact native actor
  name prefix, never substring consent.
- Consume one native world minute, then recheck actor locality, eligibility
  and once-only state, including clock listeners. Commit via original
  fire_storylet and journal the exact prior/new facts at their real place
  as director-private offscreen_resolution. Free text is a private
  offscreen_intention, not success. No automatic trace/spillover, rumor,
  reciprocal beliefs or global narrative output. Actual native resolver
  puts confirmed result into the acting NPC's own observation queue only.
  New journal kinds are outside approved player scene handoff.
- Existing trusted NoticeBinding or physical courier can carry an
  attributed claim about an event later. This does not yet automatically
  validate a sender's right to transmit a particular source or produce
  a physical witness, and no new automatic report is dispatched.

Native regression at aa54acda: [48560828553] passed all four native
turn tests, including private remote state change once, stale/missing
decision rejection, unchanged player local events/props and other
character relationship, no broadcast, explicit trusted delayed report
to Tarin after 30 world minutes, not to the player/Mera. Follow-up
native actual NPC act (controlled generation fixture), actor-only result
and exact native profile are covered by expanded CI 48561340778,
pending at this writing. Additional patch means an already prepared
older tracked profile must not be blindly overwritten; use a fresh
pinned runtime checkout for qualification.

Limits: guarded Warm free-form intentions are not yet automatically
adjudicated into arbitrary economic, political, physical or social
effects. The new authored diagnostic transition is not an implemented
war/coup simulator. Actual semantic review remains necessary; warm
actor-visible authored guidance must be audited before canonical use.
Native on_clock/doom automatic outcomes and remaining clue/faction
inference are separate next audit targets. No real local model or
canonical live session tested; main, live database and user PC untouched.


## Independent timed world consequences (2026-12-10)

Expanded native Warm action qualification 48561340778 is confirmed
successful, including actual native NPC act with controlled generation,
private actor-only result and delayed directed notice.

Upstream audit: Adventure WorldLedger.advance_clock publishes the
native world clock then calls StoryDirector.on_clock. StoryState.DoomConfig,
doom_fraction, stage_for_fraction, and the original on_clock implement a
single short adventure countdown; native on_clock can broadcast authored
stage/clue text in the player's room and terminate the run. The ordinary
director notes and late-act on_delta also encourage a compulsory finale.
Do not use these as the history-wide clock for a long saga.

The existing guarded offscreen patch now extends native
StoryDirector.evaluate_condition with absolute integer
clock_minute_gte / clock_minute_lt conditions, and delegates its existing
on_clock seam to RouteBinding.advance_timed. No independent scheduler or
second state authority. The native StoryState storylets/fired IDs and
WorldLedger facts already serialize in the existing checkpoint. The
original unbound behavior is retained.

A trusted diagnostic timed storylet uses trigger=doom, once=true,
tag=edward-timed, exact location_is, one absolute clock_minute_gte
and optional exclusive clock_minute_lt, plus a bounded set_fact transition
on existing edward.offscreen.* keys with matching prior fact_is.
Other conditions are limited to local actor, native fired count and
facts; no hidden-clue or player progression effects. Reject arbitrary
end_run, revelation, resource transfer, player decisions or global map
effects. At an actual world clock boundary, consider due unfired
opportunities (max 256), ordered by deadline, descending weight and ID.
Recheck native eligibility in the real location immediately before
native fire_storylet. Record exact before/after state and actual world
minute in a private timed_resolution journal entry. No automatically
visible narration or actor knowledge is inferred. Native notes omit
the global countdown and its authored atmosphere; guarded auto-final
selection is disabled at the targeted notes/on_delta seams. Other
native clue/faction inference and manual trusted terminal effects
still require audit; this is not a universal proof against premature
story endings.

Time semantics: if the clock jumps past a deadline, evaluate the facts
at the actual resulting boundary, not a fictional earlier instant.
An expired window is not retroactively played. This is deliberately
not a continuous exact-minute scheduler or historical catch-up for
unknown intermediate facts. Independent irreversible physical effects
and actual resources remain subject to the appropriate reviewed native
bindings. No arbitrary LLM-generated world facts or canon added.

Native regression at 0fd36803 checks two dependent deadlines at +10/+20,
a fulfilled/cancelled cause, skipped expired window, rejected terminal
effect, disabled hard global countdown, private journal placement and
no automatic observation, native checkpoint restore before deadline
and after execution, and unchanged original fork. CI 48563478621 and
expanded native cross-engine CI 48563464015 pending at writing; general
engine checks 48563463873 passed. Real LLM, extensive world timeline and
canon migration not tested. No PC/live DB/main changes.


## Actual stock-backed causal consequences (2026-12-10)

Previous native timed CI 48563478621 succeeded. The cross-engine
48563464015 failed the old hinge recall assertion intermittently again,
despite the earlier native semantic search pass. Do not claim stable
approximate recall from a single successful run. Commit 4d92071e uses
the original native Talemate audience_operation reconciliation, Chroma
audience_where and original stored vectors, with exact cosine ranking
for the bounded immutable diagnostic archive (max 8448 indexed rows).
Verify indexed IDs exactly match authorized native audience_documents,
finite and nonzero vectors, matching dimensions, deterministic source
ID tie-break, native MemoryDocument/date formatting, original source
checks and token budget. No new vector database or persisted cache.
This small exact ranking extension addresses a concrete recurring
omission; it is not proof of the underlying ANN root cause. Full native
Talemate CI 48568190489 passed normal and rollover qualifications after
the change. Real model retrieval quality and indexing cost still need
measurement; this is not unlimited history retrieval.

Upstream-first audit: original
concordia/contrib/components/game_master/stock_flow_ledger.py Ledger
already owns stock, conserved transfer, flow audit, native partial
policy, recipes and delayed link shipment/capacity. Existing
ResourceBinding.apply_resolved is the reviewed effect seam.
TravelPolicy already consumes native stock for departures. No new
economy, duplicated balances or model-created arbitrary effects.

ResourceBinding registers one runtime authority on the original
WorldLedger and removes it on close; paired capture verifies the
saved binding is the active one. Existing native resource restore
reconstructs the binding, no new persisted copy. Guarded StoryDirector
condition evaluation adds stock_at_least and stock_below for an exact
established local holder, named resource and integer threshold.
Unknown holder is not inferred as empty; no resource access through
an unguarded director. Trusted authored Warm or timed storylets may
include at most one edward_transfer=[source,target,resource,amount],
in addition to an existing bounded fact transition. Both holders
must already exist in the native ledger, have exact site:<location>:<id>
names at the authored location, distinct identities, finite positive
integer amount <= 1e9. The naming scheme is a diagnostic authored
locality convention, not a proof of real ownership, authority or
physical contact. The author still establishes permission and source.

Recheck all native conditions at resolution. Apply the original
ResourceBinding.apply_resolved transfer (nonpartial native transfer)
only when source stock suffices. Commit the native storylet fact
changes and fired ID only after successful full movement; exact
before/after balances and native flow reason link the transfer to
its private offscreen/timed journal. Insufficient stock leaves the
commitment open; a separate eligible shortage storylet can fire.
Warm blocked outcome is private to the acting NPC. Other characters
learn nothing automatically. No remote transfer by renaming a
destination, no unsupported shipment/war resource effects. Unexpected
failure marks the existing RouteBinding rejected; capture must fail
and caller discard the candidate, rather than pretend a distributed
transaction was rolled back. Existing native checkpoint and approved
base remain the rollback mechanism. No broad autonomous fiscal or
political simulation yet.

Native regression at 10f3a502: source grain 5, local reserve 1,
independent remote reserve 1. At +10 transfer exactly 4 to local
reserve; at +15 shortage becomes active; subsequent obligation for
2 remains open, remote destination and unknown stock holder effects
blocked; conservation, private journal, native restore before and
after execution and independent original fork checked. Follow-up
022bb7c5 verifies native transfer flow audit and injected failure
between native transfer and storylet fire cannot publish partial
branch. Engine checks 48568646348 succeeded. Native Adventure CI
48568646290 / 48568989627 and cross-engine 48568635817 pending at
writing. No real language model, PC, live DB, main or canon changed.


## Native trade shipments and alternative Warm decisions (2026-12-10)

Previous stock-backed effect and failed-branch qualification
48568989627 and cross-engine 48568635817 completed successfully.

Upstream-first audit: original stock_flow_ledger.Link, Ledger.ship,
remaining_capacity, advance, shipments and flows already provide
capacity-limited transport, in-transit stock and delivery receipts.
Existing ResourceBinding.apply_resolved is the same trusted seam.
RouteBinding owns actual directed road availability/duration; native
CourierBinding is for individual message carriers, not duplicate
economic stock. No second trade balance, market or transport clock.

Trusted existing scoped Warm/timed storylets may now use one
edward_ship=[native_link_name, positive_integer_amount] instead of
the previous optional local edward_transfer, alongside a bounded
native fact transition. Exact existing local source and remote target
holders, direct existing directed route, established native link with
finite positive capacity, positive native tick latency, and available
stock are required. Dispatch checks route open and full remaining
capacity. Native ship allows partial shipment normally; the adapter
requires an entire reviewed amount before calling it and rejects
any unexpected partial outcome. Earliest actual arrival from the
current minute must be >= authored route duration; the native tick
is floor-based, so insufficient latency at a late tick phase blocks
dispatch instead of delivering too soon. The existing native fired
ID prevents duplicate departures. Actual shipment and exact native
receipt reference remain in private journal and native checkpoint;
the original departure and delivery audit flows are preserved.

Native condition shipment_delivered=[dispatch_storylet_id, link, amount]
requires the actual fired authored dispatch, matching native ship and
deliver audit flows (stable storylet-shipment:<id> reason, link,
resource, quantity, tick difference and actual destination). Already
existing goods at the destination are not proof that this shipment
arrived. Aged-out native audit evidence fails closed, not inferred
success. No automatic recipient knowledge. This is diagnostic
scheduled point-to-point cargo, not a physical caravan agent:
closure prevents new dispatches, but native in-transit cargo is not
intercepted/rerouted if a road closes later. Dynamic hazards, trade
prices, negotiation and authorization from canon still need work.

Native regression 821c4465 (CI 48570172039 success, 8/8 native turn
review tests) exercises closed road, insufficient remaining tick
latency, two shipments sharing capacity, native checkpoint mid-transit,
correct stock/conservation, receipt for the exact shipment/destination,
no early receipt even with prior destination stock, and no duplicates
after restore. Engine tests 48570171903 success. Cross-engine
48570012647 still running at writing.

Native WarmMove is a transient in-flight decision of the original
scheduler, not a persisted source of authority. The existing adapter
now offers up to four currently eligible authored alternatives in
native priority order, not only the first. A local immutable subclass
binds exact actor, location, and tuple of offered storylet IDs/content
digests. The native NPC can explicitly choose any offered ID or defer;
the chosen beat must still match its original digest and be eligible
after time advances. No new scheduler or automatic political decision
formula. New c795b03d regression uses actual native NPC act with a
controlled model selecting a lower-weight retain-reserve alternative,
rejects altered offer content, checks the competing choice remains
unfired. CI 48570557935 pending at writing. These choices are trusted
authored opportunities, not a claim that arbitrary political decisions,
real-model behavior or a canonical war/economic simulation is ready.
Main, user PC, live DB and story canon unchanged.


## Scoped political authority and unilateral decisions (2026-12-10)

Previous alternative-choice native CI 48570557935 and trade
cross-engine CI 48570012647 completed successfully.

Upstream-first audit: Adventure story_state.Faction already owns
assets, directional standing/relations, aim, recent_actions and native
serialization. StoryState.shift_inter_faction updates BOTH directions;
StoryDirector.apply_effects additionally sets a turf-war fact at low
standing. That behavior does not represent an independent unilateral
decision or establish that a war happened. Use the existing native
faction fields and native storylet/fact state, not another political
database. Deep Time remains a separate diagnostic macro candidate,
not the authority for these local political facts.

The guarded authored Warm opportunity may include one
edward_road_order=[faction,origin,destination,expected_open,new_open]
or edward_diplomatic_stance=[faction,target,expected_standing,
new_standing,reason], plus an existing bounded fact transition.
These effects cannot be combined with a stock transfer/ship in the
same storylet, nor with timed effects. Require the exact live Warm
actor at the local site, actual faction membership, native faction
asset and separate current trusted mandate fact
edward.offscreen.mandate.FACTION.ASSET = exact actor name.
Road asset identity is road_ORIGIN_DESTINATION; diplomacy asset is
diplomacy. These are diagnostic author-established permissions,
not proof of actual canon title, ownership or chain of command.
The new native mandate_is precondition binds actor and locality.
A scoped storylet cannot grant itself a mandate; guarded foreground
model world_facts deltas cannot write the reserved edward.offscreen
namespace. Trusted setup and revocation remain explicit director
operations. Existing authored storylets are trusted code/data, not
untrusted model-created authorization.

The candidate offer excludes stale political plans; revalidate
the original offer digest, mandate and current state after the
native clock advances. A road order uses existing RouteBinding
set_open and its native journey closure behavior. It affects
actual movement/dispatch permissions; native already-in-transit
bulk cargo interception remains unsupported. A unilateral stance
updates only the issuing faction's original standing/relations/
bounded recent_actions fields, with exact old/new [-5,5] native
polarity values and explicit authored reason. Both directional
standing entries must already be independently established; native
fallback to the reverse direction would otherwise create implied
knowledge. No automatic reciprocal change or turf-war fact in this
effect. Original native symmetric shift remains available upstream,
not a substitute for reviewed agreement. Suppress the global
faction/war block in guarded foreground director notes; no global
faction report is delivered to characters automatically. The new
private journal records the actual political transition, and the
existing native resolver delivers only the actor's own result.
Other upstream faction/clue inference paths still need audit.

Native regression at 20a4d209 exercises absent mandate despite
membership and asset, revocation after offer, unilateral protest
without reciprocal stance or turf-war fact, private actor result,
native checkpoint restoration of political authority and both
directions, actual route order on a restored independent branch,
and foreground forged mandate rejection. General Engine CI
48576666680 and upstream/guarded native CI 48576441802 passed;
the new explicit political test CI 48576666791 and final hardening
20aa186e CI 48576844670 / 48576844664 are pending at writing.
No full government/war simulator, bilateral negotiation, hostile
seizure, corruption or canonical office migration yet. No real
model or local PC test; main, live DB, and canon unchanged.


## Disputed control, lawful handover and reviewed displacement (2026-12-10)

Previous final political native CI 48576844670 and Talemate CI
48576844664 completed successfully (including the independent
directional stances and mandate checks).

Upstream-first audit: original Adventure Faction.assets/standing/
relations and WorldLedger facts supply persistent state, not a
general office/succession or distinct effective-control system.
The existing PhysicalBinding supplies reviewed attempts, reactions,
contact outcomes, current injuries and native checkpoint validation.
Reuse these rather than introducing a second political engine or
an automatic coup/strength score.

The scoped road asset's legal mandate remains the existing native
edward.offscreen.mandate.FACTION.ASSET fact. An optional separate
edward.offscreen.control.FACTION.ASSET fact owns effective control
when established; otherwise the existing mandate is the default.
Both checks require an actual local living Warm member of the
controlling faction and a registered asset. Effective control is
restricted to a real local directed road asset. Legal road orders
also require effective control, while control_is permits a scoped
physical road order by the effective controller without granting
diplomatic/legal office powers. A scoped generic set_fact cannot
self-grant either title or control; foreground reserved namespace
guard remains.

Trusted Warm storylet edward_control_handover=[faction,asset,
incumbent,claimant,acceptance_storylet_id,mode] allows one bounded
political effect with the existing ordinary fact transition.
Mode control requires current effective controller's explicit
choice and retains the old legal title; mode lawful requires both
current legal title and effective control, and changes both.
The named recipient must be a living local same-faction NPC and
must already have independently executed an authored once-only
edward-accept-control storylet with an exact acceptance effect
edward.offscreen.willing.FACTION.ASSET from open to its own name.
Generic willingness facts do not suffice: validate actual original
native fired ID and actor in fired_log, retained offscreen_resolution
journal receipt at that location and current willing fact. Missing/
evicted evidence fails closed. On handover consume that willingness
fact. Author must establish actual lawful succession authority and
actor-visible opportunity; this is a diagnostic same-faction
handover, not a universal constitutional law or transfer of all
other assets. No automatic knowledge for the player or counterparty.
The existing native resolver observes only its own actor result.
A new claimant does not magically receive all the predecessor's
memories or relationships.

Native regression ed743e76, CI 48578561207 success (11/11 native
review tests). Actual native move and two separately executed local
NPC choices, forged willingness without receipt blocked, restore
accepted branch into two independent alternatives: lawful title and
control transfer vs effective control alone. Former controller cannot
execute a stale road order; new controller can; subsequent native
checkpoint restore preserves real road state and separate title.
Original branch unchanged. General engine CI 48578561075 success.

Follow-up afeba77a/a4c61d66: existing PhysicalBinding exposes
displacement_evidence for the exact prior reviewed claimant->incumbent
local attempt, contact/partial-contact result, associated still-active
movement-blocking reviewed injury, both participants alive and still
at the same location, claimant not movement blocked. This is necessary
evidence for a narrowly authored contested-control opportunity,
NOT proof that physical contact or injury alone grants authority.
Trusted scoped edward_control_displacement=[faction,asset,incumbent,
claimant,incoming_id,injury_id], tag edward-reviewed-displacement,
requires exact local current effective controller, eligible same-
faction claimant and existing asset. The claimant chooses this
offered opportunity explicitly; recheck current physical receipt
after native clock advancement. Changes effective road control,
not legal title, and records the physical receipt with exact old/new
controller. No inferred success from arbitrary NPC prose, no automatic
military outcome, no death/succession or whole-state seizure.
No other actor is automatically informed. A fully reviewed actual
takeover still needs existing trusted semantic approval.

New test 5970a592 / 0966f6d2 verifies absent attempt, mere attempt,
contact without injury all insufficient, active matching reviewed
injury creates eligibility, native restore, recovered incumbent blocks
stale offer with explicit blocked receipt, live branch changes
effective control only, no automatic player observation. Latest
expanded CI still running at writing; this new forced variant is
not yet qualified. Real LLM, detailed canon law, multi-asset/
cross-faction conflict, bribery, military command and succession
after death still open. Main, canon, user PC and live DB unchanged.


## Succession, corruption, negotiated agreements and repudiation (2026-12-10)

Previous final native CI 48579150168 and Talemate CI 48578876041
succeeded, including reviewed contested control and recovery blocking.
User requests larger multi-part development batches rather than
stopping after each small change.

Upstream-first audit: original Adventure Faction, native storylets,
WorldLedger facts/fired_log and the existing PhysicalBinding supply
local state and reviewed death/contact evidence. Original
StockFlowLedger already has conserved personal stock transfers, and
ResourceBinding.apply_resolved is the reviewed effect seam.
Pinned Deep Time examples/deep_time/world/treaties.py implements
Treaties.propose/answer/check, resource caps, generation expiry and
embargoes; components/pact_mind.py uses a directed polity offer sheet.
That native system remains in the independent diagnostic macro
simulation. It is not a suitable local NPC contract store (generation
caps, grace ticks, automatic embargo), and we do not copy it or
create a parallel polity authority. Adventure local agreements below
use existing local native facts and original storylet/journal receipts.

New integrations/adventure_political.py is a bounded helper of the
existing guarded offscreen storylet seam. All effects are trusted
authored synthetic opportunities with one ordinary scoped fact
transition and one political effect, never arbitrary model-generated
law or automatic success. New successor/agreements/death_notice
namespaces are reserved from generic set_fact and the existing
foreground reserved-fact rejection. No separate persistence.

1. Succession: edward_succession=[faction,road_asset,previous,
successor,death_receipt_id] requires a trusted established native
successor fact, exact native terminal receipt and DEAD previous
holder, living local same-faction successor, actual registered road
asset, and the previous holder must still own legal title AND
effective control. A disputed controller is not displaced by
inheritance. A separately trusted review_death_notice binds the
living local viewer to the actual death receipt, queues the
recognized death via original ObservationQueue and journals source
evidence. The offer requires both this native fact and retained
receipt; death alone is not automatic knowledge. Missing/evicted
receipt fails closed. Successor makes the explicit native choice;
legal title and effective control change once. No other office,
relationship, archive or assets are inherited automatically. No
remote death report or generalized constitutional law here.

2. Corruption: edward_offer and edward_answer use exact authored
terms (stable agreement ID, participants, actual local site, offer
deadline, terms text; bribe additionally faction/road asset and
resource/quantity; treaty independently established faction IDs).
Existing native storylets and facts maintain open, pending:<digest>,
signed:<digest>, declined:<digest>, repudiated:<digest>. No second
agreement table. Offer requires explicit proposer action, valid
counterparty and current relevant authorization. Answer requires
exact independent recipient action, retained original offer ID/
fired source/private journal with identical terms, same active
pending digest, and current time and authorization. Forged fact
alone is insufficient. Offer and answer are explicit addressed
local speech via original native resolver observation queue; only
counterparty gets the report, not global faction or player. Actual
structured terms and amount are shown to both decision prompts.
This is immediate direct local speech, not proof of remote
communication; queueing is not the same as acquired memory.
Bribe acceptance requires two distinct established personal holders
from existing PhysicalBinding profiles and sufficient actual
stock; call original full transfer, preserve audit reason, exact
before/after balances and conservation. Decline or missing money
does not transfer anything. Payment is not automatic performance
of a favor, and does not open a route. Existing reviewed order
and mandate still control actual physical action.

3. Bilateral political agreement: both independently authorized
local faction representatives must choose matching exact terms
before deadline; stale or altered offer, revoked mandate, or
missing receipt fail closed. No automatic change to bilateral
standing or roads. The signed fact can condition a separate
native authorized action (tested actual road order). Terms here
are authored local promises, not universal treaty enforcement,
automatic sanctions, alliances, or macro policy. An expired
pending offer cannot be accepted, even if its native fact remains
pending. The original macro Treaties component separately owns
its own generation-based cap agreement state.

4. Explicit repudiation: edward_repudiate references actual
original offer and accepted answer IDs and exact signed terms,
requires one of the original parties (for treaty, that party
still has the native diplomatic mandate), both currently local,
and both retained source receipts. A separate native choice
sets repudiated:<digest>. No automatic refund, undoing already
executed actions, reciprocal relationship change or war.
Only the addressed counterparty is queued the actual declaration.
This is explicit local renunciation, not automatic detection of
arbitrary breached natural-language terms.

CI 48581182706 initially failed two agreement tests after native
resolver rebalanced the roster; new succession test passed.
CI 48581644985/48582140673 and diagnostic output confirmed actual
cause: make_emotional_adventure defaults to ONE Warm slot, so a
physically present counterparty becomes Cold after the other
actor acts. Exact original offer receipt was present and valid.
Fix eac03342: distinguish actual living local presence from
computational tier. Active decision maker still must be Warm,
passive counterpart can be Cold, with separately checked native
mandate and actual local asset. Directed local report may be
queued for living Cold recipient; later acquisition uses original
roster and observations. Test helper alternates original
hibernate_to_cold/demote_to_warm explicitly at one Warm slot.
Follow-up 08e95861/087eb455 applies the same passive-presence
rule to earlier handover and reviewed displacement. Do not equate
Cold simulation tier with unconsciousness or physical absence.

Three new native regression cases in test_native_turn_review.py:
succession (no death, death without recognized receipt, exact
reviewed observation, competing control blocked after restore);
corrupt offer (forged pending, directed offer, decline, insufficient
stock, exact conserved payment, restore, separate repudiation with
no refund); treaty (changed terms, expired offer, revoked mandate,
decline, acceptance, restore, actual separate authorized road
order and later repudiation). Existing forced and voluntary
control tests now exercise serial Warm activation. First complete
new test run had 13/15 passes; newer single-slot fix is under CI
48582434705 and latest complete suite 48582587571; latest general
engine checks 48582587678 succeeded. Latest cross-engine smoke
48582547631 pending at writing; earlier cross-engine 48581497584
passed. Do not claim final new agreement cases passed until actual
native review completes. No real language model, PC, live DB, main
or canon change. General constitutional succession, remote diplomatic
delivery, physical evidence of treaty breach, public reputation,
political/military simulation and source-based canonical migration
remain open.

Final native confirmation: 48582434705 and 48582587571 both
completed successfully, including all 15 native review tests;
48582547605 also succeeded. The latter runs cover the passive
presence fix in earlier handover/displacement as well as the new
political cases. General Engine 48582587678 succeeded. Latest
Talemate 48582547631 is still executing; earlier 48581497584 passed.


## Follow-up: private political receipts and shared CI coverage

Talemate run 48582547631 completed successfully, as did the general
engine and native Adventure workflows for 0eaa9572. This confirms
the previous 15-case review suite and existing cross-engine smoke,
not a new live-model or canonical session.

9f15fc9 adds a native regression that takes an actual human turn,
then executes private local offer/payment choices via the original
Warm resolver, stages a private checkpoint, rejects attempts to
include either offscreen receipt in the player-facing approval,
and checks the public narrator projection plus restored private
state. It is an additional synthetic test, not yet qualified.
b989686 broadens native Talemate workflow path coverage to include
physical/resources/macro bindings, native review tests, upstream
pins and other dependencies that may affect the joint session.
No new simulation mechanism or canonical state introduced.

Next open items remain remote political delivery through the
existing transport, real-model qualification, and private
source-based canonical migration. Do not equate fixture tests
with a finished story runtime.


## Source-bound diplomatic courier and independent recipient choice (2026-12-10)

Previous native review 48592914449 passed (16/16). All four
workflows at 68db02f passed, including 48593167462 (17/17)
and 48593167938 (Talemate). The prior historical abstract report
with a repudiation during transit is now qualified.

ddf81448 extends the existing Warm native Storylet effect seam
with edward_treaty_dispatch and edward_treaty_reaction; no separate
scheduler, journal, storage or political engine. The author must
explicitly choose the authored opportunity and own the exact
retained accepted treaty receipt. The physical courier is a trusted
preassigned carrier; no independent courier-consent model here.
The existing CourierBinding can_start is a read-only structural
preflight. Actual JourneyBinding and TravelPolicy still own
route checks and conserved provisions; insufficient stock does
not commit the ordinary scoped fact or fire the storylet. No
automatic dispatch at signing; the author may defer. Sealed
claim reports a past acceptance, not current treaty status.

566fa438 links a recipient choice to an actual delivered custody
record, native digest, original authored dispatch, fired log and
retained acceptance hash. Only the exact mapped recipient may
act. Missing/evicted sources fail closed. No automatic acceptance
of the report, change in faction standing, or war. The new
18th native test uses a separate synthetic distant clerk, original
agent.act/resolve path with a fixture model, defer, insufficient
supplies, exact provision consumption, native journey, repudiation
after departure, blocked road, checkpoint/restore, delayed
delivery and independent recipient defer/acknowledgment.

e8749cf0 presents only the verified historical report to the
eligible recipient in the original Warm call-to-action. The same
native exercise exports the actual delivered envelope to the
independent Talemate process. The existing original disclosure
and save/load test is parametrized with a diplomatic receipt,
verifying author, courier, time and private audience. This test
does not establish real-model story quality. CI 48594602663
and 48594602720 started; do not mark the new 18th and the new
cross-engine case passed without actual confirmation.

No changes to main, live DB, PC or canonical story. Autonomous
courier consent and broader spontaneous report content, response
actions beyond authored acknowledgement, canonical migration
and real-model qualification remain open.


## Deliberate concealment, false historical claims, and attributed rumor relay

All four CI runs at e8749cf0 completed successfully (including
48594602663, 18 native review tests, and 48594602720, actual
native diplomatic handoff into the independent Talemate process).

b929b19f extends the existing source-bound treaty dispatch with
three authored report modes: accurate (default), withhold_terms,
and false_rejection. Only the original accepting actor can select
these opportunities, and the original actual accepted treaty
receipt is still mandatory. The latter two modes omit the terms;
false_rejection states the opposite of the actual past decision.
The private native journal stores the decision mode; transport
and recipient perspective contain only the selected outward claim
and source reference, not the hidden terms or a deception label.
No change to the authoritative agreement state is implied.

An existing guarded Warm Storylet can use edward_report_relay to
choose a local second-hand report from an actual received treaty
courier receipt. The original source and dispatch must remain
verifiable. The exact mapped recipient can address only a living
co-located NPC, not the player or a global audience. The receiver
learns the immediate speaker and attributed original author, not
that the report is true. Deferral does not disclose anything.
The current adapter supports this single additional local hop;
arbitrary multi-hop propagation and autonomous open-ended rumor
generation are not enabled.

79547a26 adds two native review cases (20 total expected) and
extends the original physical courier case. It compares available
honest and deceptive options, tests delayed false/withheld claims,
preserves authoritative agreement state and confirms no automatic
relay to uninvolved characters. 7601b382 adds exact mode/source
validation, native MakeObservation and actual NPC memory
rehydration after relay, and real export of all three variants
to original Talemate perspective/save-load tests. Distinct test
timeline IDs avoid conflation. General Engine and External smoke
on 7601b382 passed. The new native suite and cross-engine
qualification (48595561500 and 48595561461) were still running
when this entry was drafted; verify results before calling them
passed. No live model or canonical data used.


## Saga quality gate and continuity across scene fragments

All four CI workflows on 1d6468b1 passed (including the stopped autonomous
world step and successor-selection preflight). That is not live controller
migration. 1ab69ebc records the future private LAN client plan, no frontend.

467bd4be, a4c7e84f: the new native scene-quality adapter reuses the existing
core.direction and core.continuity contracts. It binds a reviewed native
turn, exact retained approved history, individual witnesses/communication
modes, previous emotional pressure and earned motif setup to a trusted
director brief. Native NPC performers may not be omitted. The review
requires explicit judgments for eleven criteria: agency, knowledge,
identity, emotional debt, event weight, initiative, variety, payoff,
immersion, endpoint, causality. Each judgment cites an exact draft excerpt.
A failed criterion or incompatible reviewed communication mode rejects
publication. A structurally valid but emotionally flattened passage is
not automatically accepted. prepare_next derives pressure and recent
modes from an exact immediately preceding quality approval, not a fresh
model's guess. Witness knowledge and source applicability still need
trusted review; retained viewer history does not prove a witness knew it.

aefaa346: the original Talemate narrator receives earlier already approved
observations of the current scene, within a bounded token budget, rather
than isolated fragments with no immediate continuity. No future source
or private state is added. Russian rendering instructions favor immediate
experience and grounded emotion, not invented drama or a recap.
Verbatim resolved NPC behavior remains unchanged; source-level mistakes
must be corrected in a disposable native candidate, not hidden by prose.

2ebf2329 tests the strict saga readout on the actual native paired save:
a rejected or legacy diagnostic receipt cannot publish through this path.
All four workflows on this version passed. 2eb7a339 and cf2641e3 add
14 synthetic regression cases for the failure classes and a native
prompt-context test. Engine tests on cf2641e3 passed on Windows and Linux
(351 discovered tests, including all 14 quality cases; native-only
tests can be skipped). Native Talemate 48602802003 still running at
documentation time; earlier real paired-save smoke 48602184168 passed.
45b65769 adds the director-private CLI scripts.native_scene_quality
(prepare, review, readout). It is synthetic and rejects continuation
without prior quality files. A separate model-based reviewer, live canon
source import, autonomous selection of emotional debts/opportunities,
and a production caller that always uses this strict path remain open.
Neither a hash, reviewer attestation, nor a passing fixture proves
dramatic quality on a real model. No real saga content, DB or PC changes.


## 2026-12-11 — extraordinary events, private identity, autonomous encounter

Previous Talemate failure 48602802003 was a launcher contract error:
all four pytest cases actually passed, but verify_junit still required
three cases. 8baa0914 now requires the exact four named passing cases
and rejects duplicates/skips/failures. All four workflows on 8baa0914
passed, including 48604614473. No test was removed.

00461fa6 extends existing native Adventure observation and Island
emotional recall: a trusted stopped-boundary review of exact retained
scene/npc/revelation source, verified by hash, can queue one personally
perceived consequential observation to an existing living NPC at the
actual place/time. A private native journal salience_review receipt
records the source and makes retained-source replay idempotent.
No broadcast, private reviewer text, new world outcome, inferred
witness, forced fear or worship. Actual native observation delivery
puts the marker into the original associative memory; up to three
recent marked personal events and the native identity/voice context
are retained in relevant-memory prompts even after ordinary churn.
Older events remain in memory and normal cue retrieval. No extra
emotion engine. Marking is trusted review, not automatic detection;
the caller must establish that the exact source was perceived.
The local initiative option selects an actual living local HOT NPC
by pending consequential observation, address and last active tick;
the native agent chooses its own action. No fictional player input.
Prompt calls for action/speech driven by individual goals, not waiting
for a question; introductions through immediate purpose and conduct,
not revealing private character dossier. Stops remain director-reviewed.

c6f5f5ef adds native tests for individual consequential memory after
160 unrelated notes and checkpoint/rehydration, different fixture
emotions on the same witnessed event, no automatic transfer, and a
real autonomous native local action with no player question. General
Engine and External smoke passed; 48605308358 still running when
first recorded. These fixtures demonstrate wiring, not a real LLM's
ability to produce believable fear.

6e6ce2fd adds character_discovery and felt_danger to the existing
quality criteria (now 13). The strict readout compares the director
brief to exact actual current visible-event salience receipts in the
final native checkpoint: a confirmed witness cannot silently be
omitted. CLI prepare accepts the private world checkpoint, while the
narrator receives no private receipt/dossier. Serious stakes should
come from established uncertainty and consequences, not invented
injury, forced player emotion or reduced power. Added two quality
regressions. Current native/combined CI 48605638162 / 48605638304
pending at this entry. No canonical scene, live model, PC or UI
changed. The production integration still needs automatically
qualified director/reviewer, source-based canon import, complete
successor migration and military simulation.
