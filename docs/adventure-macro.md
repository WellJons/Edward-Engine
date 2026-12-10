# Native macro/local synchronization diagnostic

Upstream-first review: Deep Time's own simulation.build_simulation,
generic.Simulation.play, WorldStep, and simulation.load_checkpoint already
provide a full macro loop and restore, including polity agents, markets,
production and queued observations. No duplicate political simulator is
required. See [checkpoint tests](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/deep_time/checkpoint_test.py)
and [simulation](https://github.com/google-deepmind/concordia/blob/d9024c0591384bc3d9434c3c709aeef562ea9973/examples/deep_time/simulation.py).

MacroBinding calls the actual native simulation at stopped Adventure turn
boundaries according to elapsed local minutes. It rejects stale checkpoints,
time rewinds and excessive catch-up; failed native turns poison the binding
rather than allowing blind retry. Macro numeric stocks remain in Deep Time,
not copied into Adventure. A deliberately explicit trusted market-report
operation selects prices from the original econ.prices publication and
sends only that attributed claim through original directed notice transport.

IMPORTANT: fire_and_iron normally runs 25 years per tick. The diagnostic
minutes_per_cycle is an artificial test cadence, not a conversion of these
rates into daily history. The upstream economy, population, climate,
technologies and geography are not calibrated for Chronicles. The native
world and all agents use the shipped mock model; no real inference, automatic
NPC knowledge update, local-macro resource exchange or canon is enabled.
The report is sent at the actual current local boundary, not retroactively
at the original macro tick. No automatic broad dissemination.

Tests exercise native whole macro turns, no extra tick when local time is
unchanged, native full macro save/restore, delayed selective reports, and
repeatability of the original mock after loading. The existing local
WorldLedger save is not yet a full Adventure agent/engine checkpoint.

The original checkpoint test uses Python's JSON serialization with nonfinite
values. The full macro native checkpoint contains NaN sentinels. Preserve its
native JSON string (including those sentinels) inside the strict outer JSON
checkpoint, rather than silently replacing unknown numerical values with zero
or null. Native Python restoration uses the same json.loads behavior as upstream.
