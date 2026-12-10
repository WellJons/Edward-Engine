# Native directed notices and simulated-time delivery

Upstream reuse check: [Transport and state hooks](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/contrib/pubsub/operators.py),
[TopicSubscriber and bus](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/contrib/pubsub/topics.py),
[SimTimeScheduler](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/concordia/contrib/pubsub/sim_time.py).
Original stateful-operator checkpoint test and 40 native transport/time tests
already passed in the audit. No need to invent a message queue, clock or RNG.

NoticeBinding configures native per-message latency and loss on directed
channels, with a private recipient subscriber. The separate bus is not the
global Adventure gossip stream. The original scheduler follows Adventure
minutes; native Transport keeps late news and serializes pending deliveries,
and native rolling_digest retains 32 recent reports per recipient.
A synthetic checkpoint restores native bus, scheduler and subscriber state
at an already-restored WorldLedger minute. Scheduler alone cannot restore
pending callbacks, which is why the operator state is included.

This is a binding, not authenticated knowledge or a full communication
simulation. A trusted caller must establish source knowledge, physical means,
recipient authority and evidence; the reference string is not validated
against an event archive yet. A report remains a claim. This does not move
a courier, determine interception or route availability, insert memories
into NPCs or activate Deep Time. The full bus/checkpoint is director-only;
only the recipient projection can be used as agent context. No canonical
data or real model is enabled. The recent digest is not a durable event
archive. Restore is for a fresh quiescent world, not a live replacement.

Tests exercise simultaneous delayed messages to separate recipients, loss,
out-of-order arrivals, independent restoration and shared resource timing.
The native component tests use no LLM. No full player/NPC play loop is
claimed for this binding.
