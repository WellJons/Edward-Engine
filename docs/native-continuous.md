# First connected native player loop (synthetic only)

This is the **first single entry point** joining the original pinned
Concordia Adventure player world and the original pinned Talemate Scene.
It does not replace either engine, or become the canonical online game.
The API deliberately uses the same reviewed checkpoints, not a new
world/event simulator.

**Entrypoint:** `python -m scripts.native_continuous`  
**Storage:** `core.native_session_store` (immutable pairs and request chain)
**Talemate process:** `python -m scripts.native_archive_worker`

## What this actually runs

1. Original native `AdventureSimulation.play` receives **exactly one**
   player-submitted action from `HumanActComponent` (no model-generated
   Ed actions). Existing physical, route, stock, time, personal NPC and
   world guards run as usual.
2. `adventure_turn_review.stage` seals a **private** candidate including
   the complete original saved world and only potentially reviewable
   source entries. A separate director review must approve the exact
   overall world and individually selected witnessed entries.
3. `native_archive_worker` runs in Talemate's **own Python environment**.
   It creates/restores the original `Scene`, appends the previously
   approved native source events, maintains source IDs and time passage,
   and seals the original `pair_session_checkpoint`. It never inserts
   unreviewed narrator drafts.
4. The parent Concordia process independently restores that exact
   saved world and validates both SHA-sealed envelopes plus all original
   **restorable** world, actor and memory data. Upstream Deep Time UI
   `component_info` / snapshot counters, Adventure UI `component_info`,
   TopicBus numeric time representation, and original associative memory
   `stored_hashes` rebuilt using process-local Python hashes are
   normalized only as specified by their pinned native implementations.
   Real NPC memory text, embeddings, world and stock effects must match.
5. The host writes immutable content-addressed `pairs/` and
   `commits/` files **before** atomically publishing `HEAD.json`.
   Every commit identifies the original player request, approval,
   prior commit and paired world/scene. Replaying a known request does
   not rerun Concordia, change the original world or publish another
   turn. If Talemate or restore fails, the previous HEAD remains
   authoritative; the pending exact candidate and review can be retried.

`core.native_session_store.locked` permits only one cross-process
writer, supports process crashes on Windows and POSIX, and does not
accept symlinked private save records. Only the single HEAD is active;
partially completed or orphaned stage files are not visible history.

## Usage (PowerShell, from the pinned project checkout)

Before use, the pinned submodules and exact Adventure patches must be
prepared; Concordia and Talemate run from **separate** Python 3.12
environments. The combined runner does **not** load local models or
migrate canon. All commands are one line for easy pasting.

**One complete *fictional* deterministic fixture turn:**

```powershell
& .\.venv-concordia\Scripts\python.exe -m scripts.native_continuous --root .\external-runtime\native-continuous turn --request demo-001 --action "Inspect the ferry gate." --fixture-review --talemate-python .\vendor\talemate\.venv\Scripts\python.exe
```

**Continue the same saved world, not a new initial state:**

```powershell
& .\.venv-concordia\Scripts\python.exe -m scripts.native_continuous --root .\external-runtime\native-continuous turn --request demo-002 --action "Examine the ferry chain." --fixture-review --talemate-python .\vendor\talemate\.venv\Scripts\python.exe
```

**Inspect source-only saved history or independently restore:**

```powershell
& .\.venv-concordia\Scripts\python.exe -m scripts.native_continuous --root .\external-runtime\native-continuous history
& .\.venv-concordia\Scripts\python.exe -m scripts.native_continuous --root .\external-runtime\native-continuous verify
```

For custom fiction, use `propose --request ... --action ...` first;
it returns exact candidate source IDs and hashes. The trusted reviewer
uses `approve --request ... --entry ID:SHA256 --evidence "..." ` with
the Talemate interpreter; `--fixture-review` is a **testing shortcut
only**, allowed only for a deterministic fixed fixture with exactly one
eligible local scene resolution. It does NOT prove independent semantic
review or permission to write canon.

## Test status

`tests/test_native_session_store.py` exercises single-writer locks,
idempotence, symlink rejection, crash before HEAD publication, and
native memory / revived NPC source integrity across fresh processes.

**Passing checked-in integrated proof**:
[Native continuous player loop, commit 9e9b2ad, success](https://github.com/WellJons/Edward-Engine/actions/runs/48789895039).
The new `.github/workflows/native-continuous.yml` performed two real
original native Adventure turns, started a fresh Talemate process for
each, saved exact reviewed world+scene pairs, independently restored
the world after the second turn and repeated the first request
without replaying it. It also passed the crash-safety tests.
The broader `native-talemate-smoke.yml` is separate coverage.

A successful fixture test proves the plumbing, **not** real model quality,
autonomous offscreen simulation, canonical migration or production readiness.

## Still missing

- Real local Qwen/Ollama narrator and independent trusted semantic review;
  native source text is archived, not automatically polished prose.
- A continuous host-controlled offscreen `adventure_agenda` cycle
  between player turns with a safe visible-events queue.
- Canonical Notion source migration, full NPC truth separation across
  real model prompts, robust long-session recovery beyond fixture tests.
- A player-authenticated local LAN web interface. Upstream stock
  Adventure's debugger is not a suitable player-facing canonical UI.

**Do not enable live canon, write secret dossiers to GitHub or claim the
story is running until these gates pass.**
