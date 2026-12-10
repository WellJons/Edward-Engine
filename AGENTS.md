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
