# Edward / Concordia / Talemate

Both upstream projects are real Git submodules, not reimplemented copies.
The pinned source versions are in external-engines.lock.json and .gitmodules.

## Responsibility boundaries

- Edward PostgreSQL remains the authoritative world, clock, resources, actions,
  evidence, and revision. Notion remains the canonical narrative archive.
- Concordia is the generative NPC decision layer: entity prefabs, perception,
  private observations and memory. It proposes intentions, not world changes.
  The existing Edward validation contract still permits observe, prepare,
  gesture and communicate only. Expanding that contract to general executable
  intentions is separate work, not a formula per human motive.
- Talemate is a separate narrative service. Its native narrator can rewrite
  an approved passage into a draft. It never advances Edward's clock, saves
  Edward canon or controls the player's choices. The existing Edward review
  must approve drafts before publication.
- Each process has its own environment. One model endpoint may serve both
  if configured, but prompts and sessions must stay separate. Do not feed real
  canon to an unverified provider or the shared Astra conversation.

## Installation

Use Git and Python 3.12 (both pinned projects permit it), plus uv for Talemate.
The user can choose local Ollama/Qwen or a supported remote model later.
No keys, personal histories, or database credentials belong in this repo.

From the integration branch:

    python scripts/external_engines.py fetch
    python scripts/external_engines.py install-concordia
    python scripts/external_engines.py install-talemate

The first command initializes full source checkouts and verifies commits.
Concordia uses .venv-concordia; Talemate uses its own upstream .venv and
uv.lock. Concordia's transitive pip dependencies are not yet locked for
all platforms. Talemate includes large ML/audio dependencies; its full install
and GPU support must be verified separately (particularly on macOS and older
GPUs). Do not install all environments into the existing director-venv.

Optional Talemate backend launch:

    python scripts/external_engines.py launch-talemate

The backend is local-only, port 8765. The frontend and model configuration
follow the pinned upstream instructions. Configure Ollama via Settings /
Connections / Clients / Ollama and choose a model already installed locally.
Do not expose the backend or model endpoint publicly.

## Actual adapters

integrations/concordia_provider.py invokes the native Concordia basic Entity
prefab and associative memory. It adapts the result to core.agents.validate_proposal.
The synthetic gate prevents a premature live cutover. It does not execute SQL.
The smoke test uses a fake LLM and embedding intentionally; it tests real
Concordia code, not the quality of a real model.

integrations/talemate_provider.py defines a hash-bound handoff and calls the
native NarratorAgent.paraphrase on an initialized isolated synthetic scene.
The adapter returns a draft pending Edward review, not a committed event.
It still needs a process transport and native scene lifecycle integration;
installing the submodule does not complete that integration.

## Acceptance gates

1. Install/check both pinned sources; test the native Concordia prefab.
2. Run an actual local model in isolated actor contexts; prove no cross-actor
   knowledge leaks and validate proposals from multiple independent agents.
3. Connect the Talemate process and renderer; ensure no independent canonical
   state changes and no accidental control of Edward.
4. Integrate open-ended proposals with the authoritative action resolver and
   the live scene transaction, then test in rollback-only scenes.
5. Enable only after end-to-end verification, with no change to the current
   story checkpoint before approval.

## License

Concordia: Apache-2.0. Talemate: AGPL-3.0. Their original source and licenses
are retained in their submodule checkouts. Talemate is deliberately a separate
service, not copied into Edward's proprietary/core files. Any redistribution
or modification must comply with its AGPL obligations, including corresponding
source where applicable; service separation is not an automatic legal exemption.
See vendor/concordia/LICENSE and vendor/talemate/LICENSE.

Sources: [Concordia](https://github.com/google-deepmind/concordia) and
[Talemate](https://github.com/vegu-ai/talemate).

## Native agent round

The adapter now inserts each individual memory/known claim into the real Concordia entity separately. A batch builds a new native entity, memory bank and model/embedding client per NPC and prevalidates common revision and distinct identity. No intentions are sent to other actors as observations. The native test checks two different decisions with deliberately different private memory markers and rejects unlearned evidence. The test model is deterministic, not evidence of actual LLM creativity.

`scripts/concordia_round.py` runs the real upstream Ollama language model and local Ollama embeddings. In the Concordia virtual environment, pass a list of synthetic, hash-bound contexts via stdin, with `--model` and `--embedding-model` identifying already installed local models. This is intentionally not connected to the canonical DB. No remote endpoint or paid API required for that path. The endpoint must be local and trusted. Real model inference and provider isolation remain unverified. A separate native Talemate CI job exercises its actual narrator on an upstream isolated scene fixture with the LLM prompt response mocked, not a live model or canonical scene. No direct upstream file modification is needed at this stage.

The existing Director can now invoke the native separate environment through `edward_director.py concordia-round --input synthetic-contexts.json --model LOCAL_MODEL --embedding-model LOCAL_EMBEDDING_MODEL`. This process transport has a timeout, no automatic retries, an environment allowlist excluding DB and Notion credentials, JSON-only result validation, and a second Edward-side validation of each decision. No private actor thoughts are sent to the generic journal. The command remains synthetic-only until a real local model and live resolver are verified.


## Native conversations and authoritative consequences

The original Concordia conversational Entity prefab now receives a private
Edward dialogue/meeting turn packet. It chooses one existing PAIR or GROUP
action (including payment/promise offers, acceptance or refusal, known fact
disclosure, proposals and positions). Edward reuses its existing validator and
database resolver; no new formula is introduced for a character's motivation.
The next NPC gets a fresh packet containing actual observed results rather
than the previous NPC's internal reasoning.

The native worker accepts a private dialogue JSON packet through
edward_director.py concordia-dialogue --input synthetic-dialogue.json --model
LOCAL_MODEL --embedding-model LOCAL_EMBEDDING_MODEL. The transaction-side
adapter resolve_native_turn calls the existing submit_npc_turn, and
prepare_visible_narration obtains scene_packet for an explicit viewer and
selects only the actual receipt IDs. Talemate receives that bounded passage
as a draft input, not private actor packets. All new entry points are gated
to integration-test identities; no automatic commit or canonical publication.

The PostgreSQL rollback diagnostic verify_external_dialogue_resolution_rollback.sql
uses the actual existing resolver: a three-coin offer transfers nothing,
acceptance transfers exactly once, replay does not duplicate it, only the
participants see the three dialogue events. CI native conversational tests use
the same hypothetical actions with a deterministic language-model response.
The SQL and CI checks are separate environments, not a live end-to-end LLM
test. A native Talemate process launcher and real-model semantic review remain
required before activation. Draft paraphrase must not silently change speech
or event meaning. The story checkpoint is not advanced by development.


### Native dialogue rehearsal entry point

The Director now has a single rollback-only local command:
edward_director.py external-dialogue-rehearsal --model LOCAL_MODEL
--embedding-model LOCAL_EMBEDDING_MODEL --turns 4. It uses the real local
Concordia worker and existing PostgreSQL conversation resolver against
temporary, fully initialized diagnostic NPCs. It lets agents choose their
own valid actions, reloads the next speaker's packet after each effect,
prepares a viewer-scoped Talemate handoff and checks that an uninvolved
viewer cannot see those exact events. The transaction always rolls back.
The fixture SQL was verified separately in Supabase; the transaction
orchestration is covered by mock-based tests. Actual local LLM+DB execution
is still unverified, and this command prepares but does not invoke Talemate.
The native Talemate CI test separately feeds the actual viewer-scoped
adapter output into its native narrator with a deterministic model response.


## Current native-first direction and first-play gates (2026-12-10)

The original responsibility boundaries above describe the early hybrid
experiment. The later user-approved [native-first migration](native-first-migration.md)
supersedes its choice of the legacy PostgreSQL simulator as the default
runtime. Adventure is now the primary local simulation, Deep Time is the
macro candidate with verified shared-clock adapter, Talemate supplies
story and perspectives, and the old SQL state is a migration/fallback
source. Do not run both simulators as concurrent authorities.

The checked-out Concordia base is not the final Adventure profile:
five ordered pinned patches add directed observations, guarded turns,
location observations, scheduled journeys and terminal NPC lifecycle.
Use the same profile installer locally and in cross-engine CI:

    python scripts/external_engines.py fetch
    python scripts/external_engines.py prepare-adventure
    python scripts/external_engines.py check-adventure
    python scripts/external_engines.py install-concordia
    python scripts/external_engines.py install-talemate

The installer verifies both submodule identities and clean real Git index.
It builds the expected patched tree in a disposable Git index, applies
only the exact known patches to a pristine tracked worktree, and verifies
the entire tracked tree afterwards. Repeated preparation is a no-op;
unexpected tracked edits and partial profiles are refused, not reset.
Untracked files are not validated or deleted. Do not use a checkout with
arbitrary untracked executable code. An earlier manually patched partial
profile requires explicit clean checkout or reviewed migration. No
credentials, DB writes, model requests or canon imports occur here.
Actual Windows/macOS environment installation is not proven by this
source change; it is separate from verifying the patch set.

Current cross-engine tests already exercise a human turn, visible source
handoff, Talemate native prompt, private report, paired checkpoint and
independent Concordia restore. Component-level tests cover emotions,
travel, resources, physical consequences, death and observer boundaries.
They use synthetic content and deterministic fixture models. The raw
`scripts/adventure.py` upstream launcher is a diagnostic/example, not the
fully bound Chronicle session. Do not present it as a playable canonical
runtime.

First-play work is now prioritized as three gates, not indefinite
feature expansion:

1. One executable native session entry point: attach the existing
   adapters, route human-only input, run world turns, review actual
   consequences, invoke an isolated Talemate narrator and preserve a
   jointly restorable approved boundary. No autonomous irreversible
   consequences from unresolved proposals. Verify a multi-turn synthetic
   session, including rejected action, restore and resumed narration.
2. On the actual intended local hardware, configure a real model and
   embeddings, run the original model harness and private NPC contexts,
   then measure turn latency, consistency, dialogue quality and knowledge
   leakage. Mock CI is not evidence that local inference is fast or good.
3. Read Notion protocol and canonical checkpoint privately, map only
   verified identities, places, abilities, relationships, obligations,
   and event history, replay representative scenes without publication,
   compare state and narrative against the source, then request approval
   for the first live continuation. Keep the legacy state intact.

Full tactical damage simulation, universal laws for every ability,
global inheritance, advanced visual presentation and full off-screen
societal coverage can follow the first playable release, provided
unsupported consequences are explicitly review-gated rather than
silently invented. Do not replace grounded canon with test fixtures.
A first release is playable only when the three gates are actually
verified; passing component tests alone does not establish a percentage
of completion.


## One-command native session qualification

The cross-engine third-turn check initially failed with a checkpoint
integrity mismatch. The pinned Talemate load/__init__.py
prepare_scene_data and _prepare_history migrate the supplied input
dictionary in place (including popping history type and ID fields).
Both paired loaders now pass a deep copy to the original native loader.
Tests assert the original sealed envelope remains identical and can be
serialized/revalidated after restore. The checksum is not weakened.

With the prepared profile, installed Concordia environment and Talemate
development test dependencies, run:

    python -m scripts.native_session

For the optional diagnostic test dependencies, from vendor/talemate use:

    uv sync --locked --extra dev --python 3.12

The command calls the existing two-turn Adventure rehearsal, actual
Talemate session/perspective/prompt tests and a fresh Concordia process
that executes the third human turn. It uses separate Python executables,
an explicit child environment allowlist, bounded process timeouts and
temporary fixture files (never overwrites different existing files).
All three native Talemate cases must really pass; skips are rejected.
Only after the independent third-turn receipt matches the paired
checkpoint are paired.json and report.json written under a new private
external-runtime/native-session/run-* directory. The saved pair is
revision 2; revision 3 proves resumption, not a third archived
Talemate passage. CI 48512965410 passed this exact command. It is a
synthetic diagnostic, not yet the interactive Chronicle runtime.

## Native local model qualification (no model downloads or canon)

Original Concordia OllamaLanguageModel and Ollama embeddings are already
available; use the actual native Adventure NPCs and their existing
emotional/memory components rather than implementing a model harness
from scratch. With both local models installed, use:

    python -m scripts.native_model_probe --model YOUR_LOCAL_MODEL --embedding-model YOUR_LOCAL_EMBEDDING

The command uses the existing Adventure session factory and the original
NPC act/observe interfaces. Two native NPCs acquire different random
synthetic memory markers. The diagnostic audits actual text, choice and
embedding inputs and returned text for cross-actor markers; requires
private recall and a valid native choice for each actor; reports elapsed
time and model/embedding call counts. No action is resolved, no world
time is advanced, no data is committed. A parent worker timeout is used
because the pinned upstream Ollama sample_text ignores its timeout
argument. Provider-level isolation and semantic narrative quality still
require separate evaluation. The fixture mode only tests the diagnostic.

For Talemate's real model test, use its original bundled Model Testing
Harness scene (Home > Scene Library > model-testing-harness.json) with
the intended local clients assigned. It automatically tests instruction
following, structured data, conversation, narration, FOCAL functions and
problem solving. Knowledge effort is intentionally Off in this harness;
the isolated native scene and recall tests are additional checks, not
a replacement for it. No actual user hardware or real model has been
tested by these changes.
