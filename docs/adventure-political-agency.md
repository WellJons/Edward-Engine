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

## Autonomous nation-level treaty history (original Deep Time)

`adventure_macro_treaties` observes **only** the original
`civ.treaties` publication from the synchronized Deep Time simulation.
This publication includes actual native signed treaties, sanctions,
breaches and limitations, but excludes unpublished treaty offers and
private intentions. It does not create new nations, treaties or rules.

A changed publication creates a **private director review option**
(`native_macro_treaty_review`). On a disposable checkpoint it records
the original publication's cycle, source sequence, counts and digest in
the protected world journal; an opaque world fact prevents duplicate
recording. The actual TreatyLedger and its `get_state()` remain the
authoritative political source. After the private event is reviewed, the
same underlying treaty publication cannot repeatedly become 'new news'.

The player and arbitrary NPCs receive **nothing** from this log.
An authorized sender may use the existing
`MacroBinding.public_treaty_report` and `NoticeBinding` to deliver
an attributed, time-stamped historical claim to its recipient. That
is distinct from confirming present political conditions.

The synthetic profile has its own `treaties_enabled` configuration.
When disabled, no treaty opportunity is emitted. A native test uses the
original TreatyLedger to sign multiple pacts, validates private
change detection and checks restoration of the technical receipt.
No claim is made about canonical borders, dynasties or governments.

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
