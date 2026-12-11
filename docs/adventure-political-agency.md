# Autonomous political agency (main / synthetic qualification)

The native Concordia Adventure engine already has a **StoryDirector**,
original `StoryState` factions, `NpcRecord` goals and Sub-Minds,
`WarmMove`, original narrative receipts and guarded political effects.
Edward does **not** create an independent politics simulator, force a
democratic election, declare a king, mint soldiers, or make a remote
character automatically obey a rival.

## Original systems now connected

`integrations.adventure_political_initiative.opportunities` inspects
**actual living WARM remote NPCs**, each from its original roster.
For an NPC to be offered at all, its own original
`StoryDirector.eligible("warm", ...)` must contain a pre-authored
storylet with a political plan which passes:
- `adventure_offscreen._allowed` (native local actor, location, tags,
  original initiative/available choices);
- `adventure_offscreen._political_plan` (existing faction authority,
  accepted counterparty or sworn mandate, actual asset, evidence and
  present controls, route availability and restrictions).

Native supported effects cover different motives and paths, among them
succession, bribery, proposals and answers to agreements, repudiation,
treaty delivery and reaction, disputed control/physical displacement,
lawful handover, road closure, and **unilateral** diplomatic stance.
A challenger therefore need not win a vote to pursue power, but cannot
make the world accept a coup with mere prose.

Options are ranked by each actor's original `last_active_tick`;
the module supplies neither a desired outcome nor a forced `EXECUTE`
string. On an independent host selection, `stage` restores the
checkpoint on a throwaway branch and delegates the actual action to the
**original native actor + StoryDirector + guarded resolver**. The actor
may choose, refuse, defer, or attempt an unrelated action. Existing
`stage_autonomous` and the director review are still mandatory.

## Keeping political consequences historical, not omniscient

The original `offscreen_resolution` event contains the actual
successful political effect. Only outcomes that were really fired in
the original StoryState become private `political_receipts`. The
`private_history` reader extracts source-bound historical records and
authenticates against the original fired log; it **does not** claim that
the historic victor still rules now, or broadcast the result to Ed.
Existing `MacroBinding`, `NoticeBinding`, courier transport and
personal receipt rules control any later revelation.

The original faction standings, contested control, road access,
resources, mandates, authority and deadlines remain authoritative.
Neither this adapter nor its private history keeps a competing table
of kings, borders, wars or peace treaties. Repeated political decisions
may happen as the source StoryDirector permits, never as fake guaranteed
one-line state transitions.

## Checks and boundaries

- `tests/test_adventure_political_initiative.py`: actor choice ordering,
  coup history proof and rejection of unfired or imaginary events.
- `tests/test_adventure_political_initiative_native.py`: source-bound
  native WARM political options, independent world fork, actual actor
  resolution and no changes to Ed's actions or automatic knowledge.
- `Native Adventure foundation` workflow runs the native test with
  `EDWARD_REQUIRE_NATIVE_POLITICS=1`.

**Not yet production-ready:** canonical political actors and map from
Notion, long-distance country-level wars, automatic generation of
conflicts when motives collide, population/family succession over
years, semantic trust checks using the local model, and full
human-readable geopolitical chronicles. This module is testable in
`scope="synthetic"` only, not a live replacement of the user's canon.
