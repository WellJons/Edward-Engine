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
