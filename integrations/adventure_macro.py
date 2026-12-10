"""Use native Deep Time Simulation and checkpoints on Adventure turn boundaries.

The diagnostic cadence is deliberately dimensionless: fire_and_iron uses
generations, not days. No canonical rates, maps or events are inferred.
No independent scheduling loop, economy or polity decision algorithm.
"""
from __future__ import annotations

import json


class MacroBinding:
    """One local clock, bounded explicit catch-up at a quiescent boundary.

    The upstream simulation owns macro stocks, settlements, political agents,
    transport and its native checkpoint. This binding does not copy stocks into
    Adventure or expose omniscient macro state to any NPC.
    """
    def __init__(self, world, *, minutes_per_cycle, scope, seed=0, max_cycles=12,
                 treaties_enabled=False, polity_specs=None):
        if scope != "synthetic":
            raise ValueError("Canonical Deep Time adaptation is not approved")
        if (type(minutes_per_cycle) is not int or minutes_per_cycle < 1
            or type(max_cycles) is not int or not 1 <= max_cycles <= 12
            or type(seed) is not int or not 0 <= seed <= 2**31-1
            or type(treaties_enabled) is not bool):
            raise ValueError("Invalid diagnostic cadence or budget")
        from examples.adventure.world_ledger import WorldLedger
        from examples.deep_time import simulation, model_setup
        if not isinstance(world, WorldLedger):
            raise TypeError("Expected original Adventure WorldLedger")
        self.world = world
        self.epoch = world.clock_minutes
        self.minutes_per_cycle = minutes_per_cycle
        self.seed = seed
        self.max_cycles = max_cycles
        self.treaties_enabled = treaties_enabled
        self._broken = False
        self._closed = False
        # Reuse the original scenario override mechanism. This is a
        # deliberately synthetic map and economy, not a reconstruction of
        # actual population, geography, or rates in the canonical world.
        self.polity_specs=None
        overrides={"civilization":{"treaties":True}} if treaties_enabled else {}
        if polity_specs is not None:
            from copy import deepcopy
            from examples.deep_time.world import data
            from integrations.canon_migration_economy import validate_specs
            self.polity_specs=deepcopy(validate_specs(polity_specs))
            native_recipes=data.load("civ.yaml")["recipes"]
            available={r["key"] for r in native_recipes if not r.get("requires")}
            goods={g for r in native_recipes for k in ("inputs","outputs") for g in r.get(k,{})}
            yields={r["yield"] for r in native_recipes if r.get("yield")}
            for spec in self.polity_specs:
                if (set(spec["allocation"])-available or set(spec["stocks"])-goods
                    or set(spec["endowment"])-yields):
                    raise ValueError("Unknown or unavailable native recipe, good or yield")
            overrides.setdefault("civilization",{})["polities"]=self.polity_specs
        self._sim, self._context = simulation.build_simulation(
            "fire_and_iron", model_setup.make_models("mock"), seed=seed,
            overrides=overrides or None)
        if self.polity_specs is not None:
            civ=self._context.planet.civ
            if (set(civ.polities)!={s["key"] for s in self.polity_specs}
                or any(civ.polities[s["key"]].name!=s["name"]
                    or civ.polities[s["key"]].population!=s["population"]
                    or any(civ.stock(s["key"],g)!=amount for g,amount in s["stocks"].items())
                    for s in self.polity_specs)):
                self.close()
                raise ValueError("Native diagnostic polity initialization differs")
        if (self._context.planet.treaties is not None)!=treaties_enabled:
            raise RuntimeError("Unexpected native treaty scenario configuration")
        if self._context.planet.tick != 0:
            raise RuntimeError("Unexpected initial native macro tick")

    @property
    def cycle(self):
        return self._context.planet.tick

    def _require_active(self):
        if self._closed or self._broken:
            raise RuntimeError("Macro binding unavailable; restore a trusted checkpoint")

    def due_cycle(self):
        self._require_active()
        due = (self.world.clock_minutes - self.epoch)//self.minutes_per_cycle
        if due < self.cycle:
            raise ValueError("Local time rewound; restore both worlds")
        if due > self.max_cycles:
            raise ValueError("Diagnostic macro budget exceeded")
        return due

    def sync(self):
        """Advance the original engine once for every elapsed test interval.

        Caller must be at a stopped local turn boundary. No LLM is called
        from a clock callback. If native play fails, mark the binding unusable:
        never publish a partially resolved macro turn or retry blindly.
        """
        with self.world.lock:
            due = self.due_cycle()
            count = due-self.cycle
            if count == 0:
                return 0
            try:
                self._sim.play(premise="",max_steps=count)
                if self.cycle != due:
                    raise RuntimeError("Native macro simulation terminated before target")
            except Exception:
                self._broken = True
                raise
            return count

    def director_state(self):
        """Trusted diagnostic projection; not player context."""
        self._require_active()
        if self.cycle != self.due_cycle():
            raise ValueError("Macro synchronization required first")
        planet = self._context.planet
        return {"cycle":self.cycle,
                "civilization":planet.civ.payload(),
                "market":planet.trade.payload(),
                "history":list(planet.history),
                "moves":{name:list(actor.log) for name,actor in self._context.actors.items()}}

    def public_market_report(self, notice, *, sender, recipient):
        """Explicitly dispatch the actual native market publication as a claim.

        This is a trusted synthetic public-market channel, not an assertion
        of canonical observer knowledge. No full census, private plans or
        hidden stocks are transferred. Native NoticeBinding handles latency.
        """
        self._require_active()
        if notice.world is not self.world or self.cycle != self.due_cycle():
            raise ValueError("Market report requires the synchronized same world")
        msg = self._context.bus.latest("econ.prices")
        if msg is None or msg.source != "market":
            raise ValueError("No native market publication")
        data = json.loads(msg.payload)
        prices = data.get("prices")
        if not isinstance(prices,dict) or not prices:
            raise ValueError("No market prices in native publication")
        return notice.send(sender=sender,recipient=recipient,
            claim=json.dumps({"macro_cycle":self.cycle,"prices":prices},
                             ensure_ascii=False,sort_keys=True),
            evidence=f"deep-time:fire_and_iron:econ.prices:{msg.seq}")

    def public_treaty_report(self, notice, *, sender, recipient):
        """Forward the original public record, not pending/private offers.

        A report describes the publication cycle, not current conditions
        when it arrives. The caller must establish the actual channel.
        No second treaty ledger, no automatic new diplomacy.
        """
        from core.turns import digest
        with self.world.lock:
            self._require_active()
            if notice.world is not self.world or self.cycle != self.due_cycle():
                raise ValueError("Treaty report requires synchronized same world")
            if not self.treaties_enabled:
                raise ValueError("Native treaty feature not enabled in this saved profile")
            msg=self._context.bus.latest("civ.treaties")
            tick=self._context.bus.latest("world.tick")
            if (msg is None or tick is None or msg.source!="civilization"
                or tick.source!="world" or json.loads(tick.payload)["tick"]!=self.cycle):
                raise ValueError("No current native public treaty publication")
            data=json.loads(msg.payload)
            # Original public projection excludes pending offers, hidden
            # actor motives, private stock levels and unpublished plans.
            selected={k:data[k] for k in ("treaties","embargoes","breaches","caps","kinds")}
            if any(not isinstance(selected[k],list) for k in ("treaties","embargoes")):
                raise ValueError("Invalid native public treaty publication")
            claim={"macro_cycle":self.cycle,"kind":"historical_public_treaty_record",
                "record":selected}
            return notice.send(sender=sender,recipient=recipient,
                claim=json.dumps(claim,ensure_ascii=False,sort_keys=True),
                evidence=f"deep-time:fire_and_iron:civ.treaties:{msg.seq}:{digest(selected)}")

    def polity_crisis_review(self, polity, *, scope):
        """Private director assessment using original polity_crises.

        Return only the named polity's own famine/unrest observations.
        Scenario victory deadlines and suggested actions are NOT story
        facts. No notice, automatic crisis creation or world advancement.
        """
        from examples.deep_time import crises
        from core.turns import digest
        with self.world.lock:
            self._require_active()
            if scope!="synthetic" or self.cycle!=self.due_cycle():
                raise ValueError("Crisis review requires a synchronized synthetic world")
            planet=self._context.planet
            if not isinstance(polity,str) or polity not in planet.civ.polities:
                raise ValueError("Unknown native polity")
            # No proposed moves: detection only, reuse native crisis rules.
            entries=[{k:c[k] for k in ("kind","title","detail","turns","where")}
                for c in crises.polity_crises(planet,polity,[],{})
                if c["kind"] in ("famine","unrest")]
            packet={"scope":scope,"macro_cycle":self.cycle,"minute":self.world.clock_minutes,
                "polity":polity,"crises":entries,"private":True}
            return {"packet":packet,"hash":digest(packet)}

    def dispatch_polity_crisis(self, notice, report, *, polity, sender, recipient, authorized_sender, scope):
        """An explicitly authorized local report of a polity's own crisis.

        Trusted caller identifies the source official/channel. Recheck
        exact current report; no model-defined grant or audience broadcast.
        """
        from core.turns import digest
        with self.world.lock:
            if (scope!="synthetic" or notice.world is not self.world
                or not isinstance(authorized_sender,str) or sender!=authorized_sender
                or report!=self.polity_crisis_review(polity,scope=scope)):
                raise ValueError("Expected reviewed current polity report and authorized sender")
            p=report["packet"]
            if not p["crises"]:
                raise ValueError("No native crisis to report")
            claim={"kind":"historical_polity_crisis_report","macro_cycle":p["macro_cycle"],
                "polity":polity,"crises":p["crises"]}
            return notice.send(sender=sender,recipient=recipient,
                claim=json.dumps(claim,ensure_ascii=False,sort_keys=True),
                evidence=f"deep-time:fire_and_iron:polity-crises:{report['hash']}")

    def snapshot(self):
        self._require_active()
        with self.world.lock:
            if self.cycle != self.due_cycle():
                raise ValueError("Cannot checkpoint an unsynchronized world")
            return {"schema":1,"scope":"synthetic","scenario":"fire_and_iron",
                    "minute":self.world.clock_minutes,"epoch":self.epoch,
                    "minutes_per_cycle":self.minutes_per_cycle,"seed":self.seed,
                    "max_cycles":self.max_cycles,"cycle":self.cycle,
                    "treaties_enabled":self.treaties_enabled,
                    **({"polity_specs":json.loads(json.dumps(self.polity_specs))} if self.polity_specs is not None else {}),
                    "native_checkpoint_json":json.dumps(self._sim.make_checkpoint_data(), default=str, allow_nan=True)}

    @classmethod
    def restore(cls, world, packet, *, scope):
        """Native full macro checkpoint restore into a fresh matching world."""
        if (scope!="synthetic" or not isinstance(packet,dict) or packet.get("schema")!=1
            or packet.get("scope")!=scope or packet.get("scenario")!="fire_and_iron"
            or packet.get("minute")!=world.clock_minutes):
            raise ValueError("Mismatched macro checkpoint")
        epoch,unit,cycle=packet["epoch"],packet["minutes_per_cycle"],packet["cycle"]
        if (any(type(x) is not int for x in (epoch,unit,cycle))
            or unit<1 or epoch>world.clock_minutes
            or (world.clock_minutes-epoch)//unit!=cycle):
            raise ValueError("Inconsistent macro checkpoint time")
        from examples.deep_time import simulation
        native=json.loads(packet["native_checkpoint_json"])
        saved=[m["components"]["context_components"]["__next_acting__"]["world"]
            for m in native["game_masters"].values()
            if "world" in m["components"]["context_components"].get("__next_acting__",{})]
        flag=packet.get("treaties_enabled",False)
        if (len(saved)!=1 or type(flag) is not bool
            or saved[0]["scenario_name"]!=packet["scenario"] or saved[0]["seed"]!=packet["seed"]
            or (saved[0]["planet"].get("treaties") is not None)!=flag):
            raise ValueError("Saved native macro treaty profile mismatch")
        specs=packet.get("polity_specs")
        if specs is not None:
            from integrations.canon_migration_economy import validate_specs
            validate_specs(specs)
            if (set(saved[0]["planet"]["civ"]["polities"])!={s["key"] for s in specs}
                or any(native["entities"].get(s["name"],{}).get("entity_params",{}).get("polity")!=s["key"]
                    for s in specs)):
                raise ValueError("Saved native diagnostic polity profile differs")
        bound=cls(world,minutes_per_cycle=unit,scope=scope,seed=packet["seed"],
                  max_cycles=packet["max_cycles"],
                  treaties_enabled=flag,polity_specs=specs)
        try:
            bound.epoch=epoch
            simulation.load_checkpoint(bound._sim,native)
            # Original generic restore can replay a shared retained bus while
            # loading later components. Reapply pure local operator state
            # and cached values, without rescheduling transport deliveries.
            _restore_saved_subscribers(bound._sim,native)
            if set(bound._context.planet.civ.polities)!=set(saved[0]["planet"]["civ"]["polities"]):
                raise ValueError("Native polity coverage differs after restore")
            if bound.cycle!=cycle or bound.due_cycle()!=cycle:
                raise ValueError("Native macro checkpoint cycle mismatch")
            if (bound._context.planet.treaties is not None)!=bound.treaties_enabled:
                raise ValueError("Native macro treaty profile mismatch")
            if flag and bound._context.planet.treaties.get_state()!=saved[0]["planet"]["treaties"]:
                raise ValueError("Native treaty state did not restore exactly")
            return bound
        except Exception:
            bound.close()
            raise

    def close(self):
        if not self._closed:
            self._closed=True
            self._context.bus.close()


def compare_saved_macro(before,after):
    """Compare native restore inputs rather than serialized inspection metadata.

    Generic.make_checkpoint_data includes component_info for UI inspection;
    Generic.load_from_checkpoint uses components, params, role, raw_log and
    counter instead. Compare every remaining value, including actor memory,
    bus state, scheduler, and native world. JSON key order is immaterial.
    Return first mismatching path, not private values.
    """
    import copy
    def normalized(packet):
        p=copy.deepcopy(packet)
        native=json.loads(p.pop("native_checkpoint_json"))
        # Original make_checkpoint_data increments this save-file counter
        # on every inspection, even with no simulated action or elapsed time.
        native.pop("checkpoint_counter",None)
        for section in ("entities","game_masters"):
            for e in native[section].values():
                e.pop("component_info",None)
        p["native_checkpoint"]=native
        return p
    def difference(a,b,path):
        if type(a)!=type(b):
            # JSON numeric values may round-trip as int versus float.
            if type(a) in (int,float) and type(b) in (int,float) and a==b:
                return None
            return path
        if isinstance(a,dict):
            if a.keys()!=b.keys():
                return path+".keys"
            for k in sorted(a):
                result=difference(a[k],b[k],path+"."+k)
                if result:
                    return result
        elif isinstance(a,list):
            if len(a)!=len(b):
                return path+".length"
            for i,(x,y) in enumerate(zip(a,b)):
                result=difference(x,y,path+"["+str(i)+"]")
                if result:
                    return result
        elif isinstance(a,float) and a!=a and b!=b:
            return None
        elif a!=b:
            return path
        return None
    return difference(normalized(before),normalized(after),"macro")


def _restore_saved_subscribers(sim,native):
    from concordia.contrib.pubsub.topics import TopicSubscriber
    from concordia.components.agent.pubsub import Subscriber
    for actors,section in ((sim.entities,"entities"),(sim.game_masters,"game_masters")):
        for actor in actors:
            saved=native[section].get(actor.name)
            if saved is None:
                raise ValueError("Unexpected macro entity on restore")
            for key,state in saved["components"]["context_components"].items():
                component=actor.get_component(key)
                if isinstance(component,(TopicSubscriber,Subscriber)):
                    # The subclass setter also restores transport operators
                    # and their shared scheduler; a second invocation can
                    # reschedule unrelated deliveries. Use the original base
                    # setter for the cached perception only. The full macro
                    # comparison still checks all serializable operator state.
                    if not isinstance(state.get("current_value"),str):
                        raise ValueError("Expected saved native subscriber perception")
                    if isinstance(component,TopicSubscriber):
                        hooks=getattr(component._subject,"_concordia_state_hooks",())
                        states=state.get("operator_state",[])
                        if len(hooks)!=len(states):
                            raise ValueError("Native macro subscriber operator layout changed")
                        for (get_state,set_state),saved_op in zip(hooks,states):
                            if saved_op.get("op") in ("rolling_digest","with_age","deadband","combine_labelled"):
                                if get_state().get("op")!=saved_op["op"]:
                                    raise ValueError("Native macro subscriber operator type changed")
                                set_state(saved_op)
                    Subscriber.set_state(component,{"current_value":state["current_value"]})
                    if component.get_current_value()!=state["current_value"]:
                        raise ValueError("Native macro perception did not restore: "+actor.name+"."+key)
