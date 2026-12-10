# Native world reports in Talemate knowledge

Upstream-first review: native Concordia Transport, rolling_digest,
ObservationQueue; native Talemate Character Perspectives, knowledge
disclosures, add_disclosure, source_reference, select_character_view,
project_character_history, native scene JSON and load_scene_from_data.

The bridge exports one existing report from the actual recipient's
post-arrival digest. The actor is selected by the native notice binding's
trusted map, not the model or the receiving narrator. No whole macro snapshot,
rumor stream, other recipient's content or private motives are sent. The
import runs in the separate Talemate Python environment and uses the original
add_disclosure API in a Character Perspectives scene. The native acquisition
order establishes when the character can learn it, with sender and source
attributed in the text. No fictional spoken dialogue is added; no change to
reader history is made. Exact replay of the same stable timeline/recipient/
message is idempotent and a conflicting replay is rejected.

The new CI creates the actual report from original Deep Time econ.prices,
delivers it to Adventure through native Transport, rejects early and wrong-
recipient exports, and transfers the resulting JSON into the real Talemate
environment. The Talemate test uses original perception queries, history
projection, serialization and load. A separate world observer's secret must
never enter this packet or scene.

Limits: synthetic only, trusted caller, director-controlled isolated scene,
no cryptographic source authentication (integrity hash only). Recent native
digest has 32 items; evicted reports are rejected rather than fabricated.
Import is an explicit operation, not a continuous server or full narration
pipeline. Caller must ensure matching timeline and scene boundary and
coordinate the two native checkpoint files; no atomic two-engine save
including Talemate yet. Reports remain attributed claims, not necessarily
true. No canon, local hardware or real language model involved.
