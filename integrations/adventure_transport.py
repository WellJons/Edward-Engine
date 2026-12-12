"""Connect original Concordia Transport to original Adventure world minutes.

Upstream-first: TopicBus, TopicSubscriber, Transport, rolling_digest and
SimTimeScheduler already implement the messaging and pending-delivery state.
This adapter only configures directed audience channels and the clock.
No courier body, new scheduler, global rumor broadcast or NPC model call.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
import json
import math
import re


@dataclass(frozen=True)
class Channel:
    sender: str
    recipient: str
    minutes: int
    drop_rate: float = 0.0
    mode: str = "abstract"


def _identity(value):
    return isinstance(value, str) and re.fullmatch(r"integration-test-[a-z0-9-]{1,60}", value)


class NoticeBinding:
    """Trusted dispatcher, not a tool available to untrusted agents.

    Only each recipient's subscriber value should be passed to that recipient.
    TopicBus and checkpoints contain private data and are director-only.
    A report is an attributed claim, not proof it is true. Latency alone
    does not establish a physical courier or route.
    """
    def __init__(self, world, channels, *, scope, simulation=None, recipient_entities=None):
        if scope != "synthetic":
            raise ValueError("Canonical transport not enabled")
        from examples.adventure.world_ledger import WorldLedger
        from concordia.contrib.pubsub import topics, operators, sim_time
        from reactivex import operators as ops
        if not isinstance(world, WorldLedger):
            raise TypeError("Expected original Adventure WorldLedger")
        self.world = world
        self._closed = False
        self._channels = {}
        for c in channels:
            if (not isinstance(c, Channel) or not _identity(c.sender)
                or not _identity(c.recipient) or c.sender == c.recipient
                or c.mode not in ("abstract","contact")
                or type(c.minutes) is not int
                or (c.mode=="abstract" and c.minutes<1)
                or (c.mode=="contact" and (c.minutes!=0 or c.drop_rate!=0))
                or type(c.drop_rate) not in (int,float) or not math.isfinite(c.drop_rate)
                or not 0 <= c.drop_rate <= 1):
                raise ValueError("Invalid synthetic directed channel")
            key = (c.sender,c.recipient)
            if key in self._channels:
                raise ValueError("Duplicate directed channel")
            self._channels[key] = c
        if not self._channels:
            raise ValueError("At least one confirmed channel required")
        self._scheduler = sim_time.SimTimeScheduler(start_tick=world.clock_minutes)
        self._bus = topics.TopicBus(clock=lambda: self._scheduler.tick,
                                    default_retention=topics.Retention.NONE)
        self._subscribers = {}
        self._recipient_entities = dict(recipient_entities or {})
        self._observation_queue = None
        if self._recipient_entities:
            from examples.adventure.adventure_prefab import AdventureSimulation
            if not isinstance(simulation, AdventureSimulation) or simulation.ledger is not world:
                raise ValueError("Expected original Adventure observation queue")
            allowed = {c.recipient for c in self._channels.values()}
            names = set(self._recipient_entities.values())
            if (not set(self._recipient_entities) <= allowed
                or len(names) != len(self._recipient_entities)
                or any(not isinstance(n,str) or not n.strip() or n.strip().lower()=="all"
                       or (n != world.player_name and
                           (world.get_npc(n) is None or world.get_npc(n).name != n))
                       for n in names)):
                raise ValueError("Invalid private recipient mapping")
            self._observation_queue = simulation.observation_queue
        def render(message):
            report = json.loads(message.payload)
            value={"from":message.source, "sent_minute":int(message.time),
                   "message_id":message.seq, "claim":report["claim"],
                   "evidence":report["evidence"]}
            if "contact" in report:
                value["contact"]=report["contact"]
            return json.dumps(value,ensure_ascii=False)
        def deliver(message, recipient):
            # Native Transport emits only after arrival; only this recipient
            # receives a native MakeObservation queue entry.
            target = self._recipient_entities.get(recipient)
            if target is not None:
                self._observation_queue.add(
                    target, "Received report (claim, not established fact): "+render(message), ())
        for recipient in sorted({c.recipient for c in self._channels.values()}):
            def spec(message, recipient=recipient):
                c = self._channels[(message.source,recipient)]
                return operators.Transport(latency=c.minutes,drop_rate=c.drop_rate,
                                           keep_late=True)
            self._subscribers[recipient] = self._bus.make_subscriber(
                self._topic(recipient), subscriber_name=recipient,
                initial_value="", pre_act_label="Received reports (claims, not verified facts)",
                transform=lambda stream, spec=spec, recipient=recipient: stream.pipe(
                    ops.filter(lambda _: not self._bus.is_restoring),
                    operators.transport(spec, scheduler=self._scheduler, per_message=True),
                    ops.filter(lambda _: self._recipient_alive(recipient)),
                    ops.do_action(lambda message: deliver(message,recipient)),
                    operators.rolling_digest(32,render=render)))
        self._clock_subscription = world.bus.observable("world.clock").subscribe(self._on_clock)
        if simulation is not None:
            # Runtime pointer to the existing native directed channel; no saved state.
            world._edward_notice_binding=self

    def _recipient_alive(self,recipient):
        target=self._recipient_entities.get(recipient)
        if target is None:
            return True
        if target==self.world.player_name:
            from integrations.adventure_physical import deceased
            return not deceased(self.world,target)
        rec=self.world.get_npc(target)
        return rec is not None and rec.tier.value!="dead"

    @staticmethod
    def _topic(recipient):
        return "notice." + recipient

    def _on_clock(self, message):
        if not self._closed and message.source == "WorldLedger":
            self._sync()

    def _sync(self):
        if self._closed:
            raise ValueError("Transport binding closed")
        self._scheduler.advance_to(self.world.clock_minutes)

    def send(self, *, sender, recipient, claim, evidence):
        """Trusted caller establishes sender knowledge and channel authority."""
        channel=self._channels.get((sender,recipient))
        if channel is None or channel.mode!="abstract":
            raise ValueError("No approved abstract directed channel")
        return self._publish(sender,recipient,claim,evidence)

    @staticmethod
    def validate_report(claim,evidence):
        if (not isinstance(claim,str) or not claim.strip() or len(claim)>8000
            or not isinstance(evidence,str) or not evidence.strip() or len(evidence)>256):
            raise ValueError("Expected bounded attributed claim and evidence reference")

    def _publish(self,sender,recipient,claim,evidence,*,contact=None):
        self.validate_report(claim,evidence)
        with self.world.lock:
            self._sync()
            payload={"claim":claim,"evidence":evidence}
            if contact is not None:
                payload["contact"]=contact
            msg=self._bus.publish(self._topic(recipient),
                json.dumps(payload,ensure_ascii=False),source=sender)
            # Zero-latency native transport may schedule on the current tick.
            if contact is not None:
                self._scheduler.run_due()
            return msg.seq

    def _deliver_contact(self,mission,binding):
        """Internal trusted physical handoff, never a model tool."""
        from integrations.adventure_couriers import CourierBinding
        with self.world.lock:
            if (not isinstance(binding,CourierBinding) or binding.notices is not self
                or binding.journeys.couriers is not binding
                or binding._handoff_id!=mission.id
                or not binding.can_handoff(mission)):
                raise ValueError("No verified physical contact")
            return self._publish(mission.sender,mission.recipient,mission.claim,mission.evidence,
                contact={"dispatch_id":mission.id,"author":mission.author,
                    "courier":mission.courier,"place":mission.destination,
                    "entrusted_minute":mission.started,
                    "received_minute":self.world.clock_minutes})

    def received(self, recipient):
        """Bounded recent delivered reports only; not a full memory archive."""
        if not _identity(recipient):
            raise ValueError("Unknown synthetic viewer")
        with self.world.lock:
            self._sync()
            sub = self._subscribers.get(recipient)
            return sub.get_current_value() if sub else ""

    def recipient_entity(self, recipient):
        """Trusted recipient identity used by the native observation bridge."""
        return self._recipient_entities.get(recipient)

    def snapshot(self):
        """Trusted director-only native operator checkpoint."""
        with self.world.lock:
            self._sync()
            return {"schema":1,"scope":"synthetic","minute":self.world.clock_minutes,
                    "channels":[asdict(c) for _,c in sorted(self._channels.items())],
                    "recipient_entities":dict(self._recipient_entities),
                    "bus":self._bus.get_state(),
                    "scheduler":self._scheduler.get_state(),
                    "subscribers":{r:s.get_state() for r,s in self._subscribers.items()}}

    @classmethod
    def restore(cls, world, packet, *, scope, simulation=None):
        """Restore into a fresh quiescent world already at the saved minute.

        Native TopicSubscriber restores Transport's pending messages; native
        SimTimeScheduler alone deliberately does not serialize queued callables.
        Checkpoint is trusted, not a model-provided input.
        """
        if (scope != "synthetic" or not isinstance(packet,dict)
            or packet.get("schema")!=1 or packet.get("scope")!=scope
            or packet.get("minute")!=world.clock_minutes
            or packet["scheduler"]["tick"]!=world.clock_minutes):
            raise ValueError("Mismatched notice checkpoint")
        bound=cls(world,[Channel(**c) for c in packet["channels"]],scope=scope,
                  simulation=simulation,recipient_entities=packet.get("recipient_entities",{}))
        try:
            if set(packet["subscribers"])!=set(bound._subscribers):
                raise ValueError("Mismatched notice recipients")
            with world.lock:
                bound._bus.set_state(packet["bus"])
                bound._scheduler.set_state(packet["scheduler"])
                for r,sub in bound._subscribers.items():
                    sub.set_state(packet["subscribers"][r])
            return bound
        except Exception:
            bound.close()
            raise

    def close(self):
        if not self._closed:
            with self.world.lock:
                self._closed=True
                self._clock_subscription.dispose()
                for sub in self._subscribers.values():
                    sub.close()
                self._bus.close()
                if getattr(self.world,"_edward_notice_binding",None) is self:
                    self.world._edward_notice_binding=None
