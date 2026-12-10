# Reviewed physical capability and injury boundary

Upstream-first: reviewed the existing native Adventure resolver, stock
ledger/Recipe, route binding, scheduled journeys, upstream library map
and earlier Talemate GameState/character nodes. Native Adventure's
sub-mind combat is social rather than a physical injury system. The
legacy SQL validate_action/canon_combat_gate and start_journey were
read-only inspected in the existing database: controller, status,
source provenance, disarm/conditional limitations, ability only (not
outcome), route knowledge, mobility and resources. No legacy data or
canonical values exported and no database updates.

The optional trusted PhysicalBinding retains capability status and
source/limits as authored data, not inferred stats. Only established
abilities are eligible; conditional requires external resolution.
The original native stock ledger owns the amounts. Exact one-shot
human permission precedes a reviewed attempt, distinct from success.
NPC attempts require world controller and a trusted caller. Targeted
attempts require actual shared place. Native Recipe consumes the
authored costs atomically, exact replay is idempotent. No automatic
outcome, damage, HP, probability or power ranking.

A separately reviewed injury links to the actual attempt and target
at the same stopped boundary; it may block named abilities and
movement. Existing RouteBinding and JourneyBinding check the wound,
so both structured foreground moves and cold routine departures
are restricted. Free-form native player_status changes are rejected
at foreground review when this profile is attached. Time alone
does not heal: recovery requires earliest time and explicit reviewed
evidence. The combined native checkpoint preserves the records and
same stock binding; it refuses an unconsumed player ability permit.
The restored session is independent.

Limits: synthetic only, trusted caller (not untrusted agent API),
source references are labels not validated Notion hashes yet, no
automatic injury adjudication, hit/defense/armor/range, physiology,
mana regeneration, healing procedure, death or active combat loop.
Ability attempt does not advance the world clock or write visible
narration; free-text model may still claim effects, requires external
review. Injury permissions are qualitative reviewed conditions, not
a physical damage model. No claims of actual Qwen or canon testing.

Additional native resolver test supplies an invented healing status and
unreviewed reward through the original FastSceneResolver. The existing
route review rejects the entire delta before native time/inventory
mutation, and rejects saving the unresolved turn. A direct guarded
apply_delta also refuses player_status in this profile. Trusted wound
recovery is only through the separate reviewed recovery call. This does
not detect arbitrary healing claims in free prose without a delta.
