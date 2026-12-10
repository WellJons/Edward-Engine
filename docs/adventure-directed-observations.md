# Opt-in upstream patch: directed observations

Reviewed the pinned Adventure prefabs, roster access, native TopicBus,
TopicObservations, ObservationToMemory, MakeObservation, NpcSubMindCouncil,
AdventureNextActing and rehydration. Existing native directed transport
already works, but there is no one stock switch for all global rumor paths.

The tracked patch is applied only in dedicated diagnostic CI after the stock
tests. It removes publishing offscreen reports to the global rumor topic,
keeps the original director journal and scheduling, removes global access
from native roster and warm interrupt masks, omits global rumors from the
GM local prompt, replaces council omniscient player lookup with the original
individual observation memory, removes the next-acting global player-action
and travel-history prompt, and stops rehydration from inventing witnessed
historical room events or player travel. Rehydrate-only authored beat
injection is consequently disabled on this profile pending a grounded
delivery/encounter route. No new memory, agents or scheduler.

The patch additionally removes the stock GM instruction forcing an
unrequested mechanical pivot. This is a prompt improvement, NOT an
enforceable agency validator. Native logs and director-only state remain
private. Existing direct rumor subscribers are inert for this producer;
other arbitrary publications and native prefix matching still require
audit. Existing non-patched saves are not safe to load blindly; a policy
marker and combined-checkpoint profile check prevent mixing. Native generic
set_state can swallow exceptions: use the combined guarded restore.

CI uses actual native emotional Adventure NPCs, observes a directed notice,
checks the council against a remote action, cold rehydration, restored
memory, and two human-input turns. Tests are synthetic with fixture model.
No live canon enabled, no claim of complete privacy: GM generated prose,
adjacent spillover, local topic prefix collisions, other director knowledge,
arbitrary physical outcomes and real LLM still need audit. Apply only to the
exact pinned source with git apply --check --unidiff-zero; do not mutate
the gitlink or upstream project. No production installer change yet.
