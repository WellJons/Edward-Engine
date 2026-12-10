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


## Perceived-cue associative recall (2026-12-10)

Pinned native source audit:
- `concordia/associative_memory/basic_associative_memory.py` already stores
  individual embeddings, restores its DataFrame and supports cosine
  similarity retrieval without a recent-only restriction.
- `concordia/components/agent/memory.py` is the actual buffered memory
  component; `observation.py:ObservationToMemory` identifies received
  observations and commits them through the original entity update.
- `all_similar_memories.py:AllSimilarMemories` originally summarizes the
  configured component text with the LLM before embedding a query.
  That summary can discard a sensory cue or specific reference, and
  adds a language-model call on every relevant-memory refresh.
- Island `emotion_processing_components.py:EmotionalExperience`
  explicitly expects an AllSimilarMemories instance and consumes its
  retrieved memories; PeriodicWorkingMemory also receives this
  component, while the original NpcEntity action prompt includes it.

The existing emotional factory now subclasses native AllSimilarMemories
under the same RelevantMemories key. Among the last 24 actual individual
memory records, select up to three distinct received observations
(newest first); each query uses the exact observation text (bounded
6000 characters), the original memory.retrieve_associative method and
up to six matches. Interleave the ranked results, deduplicate identical
strings, stop at the existing total retrieval limit (12). With no
received cue in the recent window, use the existing recent memory
retrieval. The subclass inherits the original state layout and type
contract and is mounted on the same roster builder (including cold
rehydration). No global journal or other actor's bank is searched.
The change replaces the lossy LLM query-summary call with up to three
native embedding retrievals. It does not impose a new emotion formula,
new memory storage, perfect semantic recall or automatically true
memories. Earlier thoughts and subjective experiences remain beliefs,
not authoritative world events. Actual model latency must be measured.

Native regression test: two NPCs see the same broken brooch. One has an
old personal observation about a promise to protect a child; the other
about betrayal. After 160 unrelated memory entries each, both are
hibernated, a native checkpoint is serialized and loaded into a fresh
simulation, and the original roster rehydrates them. The old markers
are absent from the recent 24 entries yet appear in their own actual
EmotionalExperience and action prompts, never the other NPC's prompts.
Distinct emotional responses use the controlled fixture model. The
test passes (4/4 emotional tests and full native Adventure CI
48528123958 at ca25ef2a). This proves native retrieval/integration and
state retention, not realistic emotional writing or actual embedding
model semantic quality.

The previous rollover cross-engine CI 48525225590 is now confirmed:
normal and actual 2000-entry rollover paths both passed three
Talemate tests and resumed third native human turn; native repeated
event CI 48525225419 also passed.

The existing model qualification adds `--long-recall`: 40 unrelated
entries move each synthetic private code beyond the recent window.
The NPC receives a new cue about the old code; the real model must
recall its exact own code, no other actor's code in the prompt,
response or embedding input. The mode still executes no world action.
Run only with the intended installed local generation/embedding pair:
`python -m scripts.native_model_probe --model YOUR_LOCAL_MODEL --embedding-model YOUR_LOCAL_EMBEDDING --long-recall`.
Fixture mode uses a controlled embedding function; extended CI
48528310949 is pending at this writing. Future real-model review must
test ordinary indirect cues, ambiguous motives, conflicting memories,
actual recall after model-backed restore and narrative consequences.
Talemate's native audience-aware RAG (agents/memory/rag.py,
knowledge/memory.py) remains a candidate for longer narrator recall;
do not enable unrestricted narrator/omniscient retrieval. No canon,
live database or local user machine was changed.
