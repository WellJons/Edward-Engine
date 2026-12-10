"""Bind two original Concordia components via Adventure's simulated clock.

No SQL simulator, NPC behavior formulas, background wall-clock advancement or
implicit resource effects from LLM prose. Synthetic only until canon migration.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import tempfile
import os


class ResourceBinding:
    """StockFlowLedger is the numeric source; WorldLedger owns elapsed minutes.

    Public methods are for trusted, already-adjudicated effects, not direct
    model tool calls. The stock Adventure item list is qualitative and must
    not be treated as a second numerical balance.
    """

    def __init__(self, world, *, minutes_per_tick=60, scope):
        if scope != "synthetic":
            raise ValueError("Canonical resource activation is not approved")
        if type(minutes_per_tick) is not int or minutes_per_tick < 1:
            raise ValueError("Invalid resource time unit")
        from concordia.contrib.components.game_master.stock_flow_ledger import StockFlowLedger
        from examples.adventure.world_ledger import WorldLedger
        if not isinstance(world, WorldLedger):
            raise TypeError("Expected the original Adventure WorldLedger")
        if getattr(world,"_edward_resource_binding",None) is not None:
            raise ValueError("World already has an authoritative stock binding")
        self.world = world
        self.component = StockFlowLedger()
        self.minutes_per_tick = minutes_per_tick
        self.epoch = world.clock_minutes
        self._closed = False
        self._subscription = None
        self._subscribe()
        world._edward_resource_binding=self

    @property
    def ledger(self):
        return self.component.ledger

    def _subscribe(self):
        # No additional scheduler: native WorldLedger publishes after its
        # clock advances. TopicBus invokes observers synchronously.
        self._subscription = self.world.bus.observable("world.clock").subscribe(
            self._on_clock)

    def _on_clock(self, message):
        if self._closed or message.source != "WorldLedger":
            return
        # Ignore the retained notification on initial subscription. Use the
        # actual world clock, never a message's free-form text as a command.
        self._sync()

    def _sync(self):
        with self.world.lock:
            due = (self.world.clock_minutes - self.epoch) // self.minutes_per_tick
            if due < self.ledger.tick:
                raise ValueError("World clock rewound without resource checkpoint restore")
            self.ledger.advance(due - self.ledger.tick)

    def close(self):
        if self._subscription is not None:
            self._subscription.dispose()
            self._subscription = None
        self._closed = True
        if getattr(self.world,'_edward_resource_binding',None) is self:
            self.world._edward_resource_binding=None

    def _require_active(self):
        if self._closed:
            raise ValueError("Resource binding closed")

    @staticmethod
    def _amount(value):
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError("Expected a finite positive amount")
        return value

    def apply_resolved(self, effect):
        """One reviewed operation. Never accepts automatic LLM output.

        Caller establishes authority, contact, route and event provenance.
        The native ledger enforces quantities, recipes, capacity and latency.
        """
        self._require_active()
        if not isinstance(effect, dict):
            raise ValueError("Invalid effect")
        kind = effect.get("kind")
        shapes = {
            "transfer": {"kind","source","target","resource","amount","evidence"},
            "ship": {"kind","link","amount","evidence"},
            "produce": {"kind","holder","recipe","batches","evidence"},
        }
        if kind not in shapes or set(effect) != shapes[kind]:
            raise ValueError("Unknown resource effect")
        evidence = effect["evidence"]
        if not isinstance(evidence, str) or not evidence.strip():
            raise ValueError("Reviewed event reference required")
        with self.world.lock:
            self._sync()
            if kind == "transfer":
                if effect["source"] == effect["target"]:
                    raise ValueError("Cannot transfer to self")
                return self.ledger.transfer(effect["source"], effect["target"],
                    effect["resource"], self._amount(effect["amount"]), reason=evidence)
            if kind == "ship":
                return self.ledger.ship(effect["link"], self._amount(effect["amount"]),
                                        reason=evidence)
            # Recipe is a trusted native Recipe instance, not a model-created
            # definition. Positive inputs/outputs prevent negative-quantity exploits.
            from concordia.contrib.components.game_master.stock_flow_ledger import Recipe
            recipe = effect["recipe"]
            if not isinstance(recipe, Recipe):
                raise ValueError("Native reviewed recipe required")
            for amount in (*recipe.inputs.values(), *recipe.outputs.values()):
                self._amount(amount)
            return self.ledger.apply_recipe(effect["holder"], recipe,
                self._amount(effect["batches"]), reason=evidence)

    def snapshot(self):
        """Director-only paired native component snapshot, not a full agent checkpoint."""
        self._require_active()
        with self.world.lock:
            self._sync()
            return {"schema": 1, "scope": "synthetic",
                    "epoch": self.epoch, "minutes_per_tick": self.minutes_per_tick,
                    "world": self.world.to_dict(),
                    "resources": self.component.get_state()}

    def save(self, path):
        """Atomic write of both native states at one world-lock boundary."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.snapshot(), ensure_ascii=False, allow_nan=False)
        fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    @classmethod
    def restore(cls, world, packet, *, scope, restore_world=True):
        """Restore into a fresh quiescent WorldLedger, not a running simulation."""
        if scope != "synthetic" or not isinstance(packet, dict) or packet.get("schema") != 1 or packet.get("scope") != scope:
            raise ValueError("Invalid resource checkpoint")
        epoch, unit = packet["epoch"], packet["minutes_per_tick"]
        clock = packet["world"]["clock_minutes"]
        resource_tick = packet["resources"]["ledger"]["tick"]
        if any(type(x) is not int for x in (epoch, unit, clock, resource_tick)) or unit < 1 or clock < epoch or (clock-epoch)//unit != resource_tick:
            raise ValueError("Inconsistent resource checkpoint time")
        # Validate in an independent native component before changing the world.
        from concordia.contrib.components.game_master.stock_flow_ledger import StockFlowLedger
        candidate = StockFlowLedger()
        candidate.set_state(packet["resources"])
        if not candidate.ledger.is_conserved() or packet["resources"]["ledger"].get("allow_negative"):
            raise ValueError("Invalid conserved resource state")
        for holder in candidate.ledger.holders():
            if any(not math.isfinite(x) or x < 0 for x in candidate.ledger.holdings(holder).values()):
                raise ValueError("Invalid restored holdings")
        with world.lock:
            if restore_world:
                world.load_dict(packet["world"])
            elif world.clock_minutes != clock:
                raise ValueError("Already restored world clock mismatch")
            bound = cls(world, minutes_per_tick=unit, scope=scope)
            # Initial subscription above only observes the already-restored world.
            bound.component.set_state(packet["resources"])
            bound.epoch = epoch
            bound._sync()
        return bound
