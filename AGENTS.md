# Chronicles development rules

## Upstream-first (explicit user decision, 2026-12-10)

Before implementing any feature from scratch:

1. Consult docs/upstream-library-map.md, the pinned upstream documentation,
   example catalog, source and relevant tests for Concordia and Talemate.
   Search by capability, not just the feature's proposed name.
2. Check existing Edward adapters and legacy data/constraints too. Do not
   revive the old SQL simulator as the default world engine.
3. Prefer an original configured component, then a small adapter or extension,
   then an upstream patch with license compliance. Write a new implementation
   only if a concrete unmet requirement remains, with evidence of the gap.
4. Record the upstream path/version, reuse choice, actual validation and
   remaining limits in the relevant documentation. Test native behavior, not
   only mocks of its interface. A skipped test is not a pass. Distinguish
   deterministic fixture models from real language-model evaluation.

Do not combine all demo worlds into competing authorities. Adventure is the
local world foundation, Deep Time is a macro candidate, Island ESA supplies
candidate emotional components, Talemate supplies story/perspectives, Notion
is canon. One world clock, one authoritative state per fact and resource.
Keep the legacy engine as migration source/fallback until parity is proven.

## Safety of the canon

Do not publish actual private NPC dossiers, unseen plot, tokens or private
migration exports to this public repository. Synthetic test identities and
content only. Do not move the live story or alter its database during
development. No invented major player actions. No assumption that a model
proposal, rumor, or narrative description is a verified fact or world effect.
The existing project instructions and Notion canon remain authoritative.

## Integration-first freeze (11 December 2026)

The user explicitly stopped repeated implementation of politics, economy,
military and NPC mechanisms. The repository audit is in
`docs/repository-audit-2026-12-11.md`, the status summary in
`STATUS.md`, and the first connected native execution seam in
`scripts/native_continuous.py` / `docs/native-continuous.md`.

**Default next task order:** fix integration failures, prove full native
player action -> director review -> source-only Talemate Scene -> paired
save/restore, add an isolated local narrator and independent semantic
review, then migrate private canon, then build player-facing LAN client.
A source archive is not finished narrative prose. A mock/model fixture
pass is not evidence that real Qwen/Astra can run the true Chronicles.
Never open live canon on the basis of CI alone.

Do not add a competing politics, economy, memory, clock, narrative, or
NPC scheduler merely because the previous assistant claimed such a
feature was missing. Identify and test a specific unreachable native
capability or failed end-to-end requirement first.

## Astra-first host requirement (user confirmation, 11 December 2026)

**Astra must be the primary user-facing AI and orchestration surface** of
Chronicles. Do not silently make Talemate the main chat assistant or
swap the promised Astra-based application for a Talemate demo. Native
Concordia remains the sole executor/authority for world state,
NPC choices, timing and material outcomes. Native Talemate supplies
source/perspective-scoped scene storage and selected capabilities.

The first actual Astra integration is in
`providers/astra/native_scene.py`,
`scripts/native_continuous.py` and
`docs/astra-native-session.md`. It can narrate ONLY independently
approved Ed-visible source from a sealed paired checkpoint, then must
pass separate narrative review before a player readout. Astra's current
`providers/astra/client.py` is a SHARED conversation
(`isolated_context=False`): **never send actor-private memories,
unseen plot, offscreen agenda or canonical secrets to this shared bridge**.
For private NPC cognition, require proven per-agent isolation in a
separate model worker (local Qwen is a candidate) coordinated by Astra,
not an assertion that separate prompt labels create isolation.

Do not claim the actual user's Astra desktop plugin or real model passed
CI. The test bridge only qualifies the wire protocol on a synthetic
world. The next unblocked milestone is to connect reviewed autonomous
offscreen world progression to this same persistent save path, without
diverging from existing Concordia and Talemate.

## Single-session remote NPC causality (December 2026)

Native autonomous progress is staged by `scripts/native_world_prelude.py`
and `scripts.native_continuous world-discover/world-stage/world-inspect/world-review`.
This must stay attached to the **existing saved pair** with an exact
`base_commit` and an independently reviewed candidate. The original
`adventure_agenda.stage`, `stage_autonomous` and
`approve_autonomous` must be reused. Until the separate visible-events
archive exists, permit only actual `remote_initiative` with ZERO directly
visible events for Ed; never invent a player "wait" or silently replay
an unreviewed NPC event. `native_turn.propose` may run the user's
next explicit human turn from the reviewed native remote checkpoint, and
the final independent `approve` must check journal continuity again.

**Security:** world-inspect output is director-private, NEVER shared
Astra input or player readout. Astra receives only the normal reviewed
player-view after that real human action is archived through Talemate.
The remote prelude pending files are non-authoritative; HEAD moves only
after the full original world+scene paired human turn commit. Do not
misrepresent this as an autonomous background runner or live/canonical
simulation. See `docs/native-remote-prelude.md`.
