# Native delivered reports in actual NPC observations

Before writing: inspected original TopicObservations, ObservationQueue,
MakeObservation and Adventure's roster access mapping. Native TopicObservations
uses prefix grants and the stock Adventure global gossip stream; it cannot be
subscribed to undelivered private messages. Reuse the already configured
native Transport operator with a post-arrival ReactiveX tap to the original
ObservationQueue. MakeObservation already consumes the individual queue and
checkpoints it. No new memory or NPC scheduler.

An optional trusted map of synthetic recipient IDs to existing native actor
names is captured with NoticeBinding. The map rejects unknown actors, the
broadcast keyword "all", duplicate targets and unknown recipients. Only the
post-delivery hook adds the attributed claim to that actor's queue. Restore
reattaches the map to a fresh matching AdventureSimulation; the original
queue is saved by MakeObservation, and pending deliveries by Transport.
Neither undelivered reports nor the director's omniscient macro snapshot
enter an NPC prompt. This is not a full guarantee of secrecy elsewhere in
stock Adventure (its global gossip and scene inference still need review).

The native test invokes actual MakeObservation and actual NPC.observe
on an arrived private report, confirms memory isolation and that the queue
entry is consumed. The test deliberately does not run the entire guarded
asynchronous game loop or a real model. Canonical activation remains blocked.
