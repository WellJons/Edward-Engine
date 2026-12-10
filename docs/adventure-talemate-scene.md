# Native scene direction and viewer-only narration draft

Read original Adventure StoryDirector, WorldLedger journal, FastSceneResolver,
HumanActComponent, LastNObservations, ObservationQueue and Talemate Director
planning/autonomous direction, NarratorAgent.paraphrase, actual paraphrase
template and original prompt tests before implementing.

The original Adventure director selects eligible storylets and controls world
outcomes; it is not replaced by a second director. Talemate autonomous
direction can edit characters/world state and auto-execute arcs, so it is
not enabled as a second authority. Its existing paraphrase API is used
for reviewed visible consequences only. The original journal includes
offscreen rumors and may contain generated private thoughts or claims.
It is NOT a witness ledger; the trusted reviewer must approve exact entry
hashes and confirm visibility, causal outcome and player agency. Direct
player actions are returned verbatim, not rewritten. NPC performance is
also preserved verbatim; only selected scene resolution/arrival text is
paraphrased. No narrator draft is published or changes world state.

The CI runs a genuine original Adventure human-input turn and checks
original StoryDirector eligibility, creates a private offscreen log entry,
rejects that entry and altered review hashes, and exports reviewed entries
to Talemate's separate environment. The original NarratorAgent and real
Jinja prompt rendering are tested using upstream prompt fixtures (model
response and context dependencies stubbed); the actual client input is
inspected. No mock of Prompt.request. An isolated viewer-only blank scene
is required; persistent omniscient scene/history/disclosures are refused.
The caller must provide a fresh isolated process, public-only metadata,
and no external RAG/hidden context. The guard alone is not a security sandbox.

Limits: synthetic only, fixture reviewer and mock model, no automatic
perception reconstruction or semantic draft validation. Native Adventure's
global rumor/inner-thought leakage and arbitrary player actions in model
resolution still require a deeper audit. Native Talemate shared context
and coordinated snapshots not yet integrated. No claim that every scene
can be safely narrated without review.
