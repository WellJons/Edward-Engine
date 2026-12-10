# Native emotional components on Adventure NPCs

Upstream-first review: Adventure NpcEntity supports extra_components and
RosterManager accepts an entity_builder, with native hibernation/rehydration
and state restore. Island ESA uses native AllSimilarMemories,
PeriodicWorkingMemory, EmotionalExperience, EmotionalExpression, and
DailySelfPerception. The latter parses modern weekday/month timestamps and
hardcodes 2026, so we use the generic native SelfPerception instead.

The pinned AdventureSimulation hardcodes its roster builder; the diagnostic
factory overrides its existing _seed_npcs_from_bible hook to install a
builder before any NPC is created. That builder uses the original NpcEntity
prefab with extras and a single individual memory bank. Existing roles, own
goals, wounds, relationships and formative memories stay with the native
record/roster. No Island modern schedules, location decision, second actor
or duplicate memory. Native emotion components propose internal experience
and outward expression; neither is an automatically witnessed fact.

The factory is synthetic-only, requires a marked diagnostic WorldBible, and
uses the same constructor on restore. NPC-only components never drive the
human player. Native roster cold checkpoints and generic Simulation
checkpoints include these components automatically. The tests exercise
independent NPCs, actual expression JSON, working memory, hibernation and
fresh restore, then a short original Adventure human-input play loop.

Limits: fixtures, not real emotion quality; global gossip and the native
resolver still need privacy and agency audits. Native emotional components
add several LLM calls per active NPC and their concurrency/caching needs
real-model evaluation. Working-memory theories are beliefs, not evidence.
Native expression is generated as a candidate; it is not guaranteed to be
the behavior eventually resolved by the GM. Daily reflection and calendar
mapping remain unintegrated. The private builder seam is pinned-version
specific. No canon or full guarded play loop is enabled.
