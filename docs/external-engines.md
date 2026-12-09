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
