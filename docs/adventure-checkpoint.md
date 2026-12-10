# Coordinated native checkpoint

Checked original Adventure adventure_test.py (native simulation checkpoint,
dynamic state, roster hibernation and rehydration), native RosterManager
get_state/set_state, generic Simulation.make_checkpoint_data/load_from_checkpoint,
and Deep Time simulation.load_checkpoint before implementing. The original
components own their state. The added capture/restore only bundles and checks
one stopped boundary, with an atomic private-file save and SHA-256 integrity
check (not cryptographic authentication). No new agent serializer.

One packet includes native Adventure entity, GM, roster and ledger state,
resource native state without a second copy of the local world, route metadata,
native transport state, and native Deep Time checkpoint. Restore uses a fresh
matching Adventure factory, then attaches native bindings; original running
session is never changed. The checkpoint is trusted and director-only.
The Deep Time native JSON is retained as a string to preserve NaN sentinels
inside an otherwise strict JSON envelope.

Scope: synthetic, stopped boundaries only. Native generic checkpoints do not
guarantee restoration of arbitrary engine cursors or live asynchronous
callbacks, and the original Adventure roster keeps some archived memories as
text. This does not yet support mid-turn resume, a complete guarded play
loop, live Talemate or real model state, canonical migration, or atomic
cross-store Notion publication. The factory must use matching configuration;
identity/time checks are not a full scenario equivalence proof.

Tests use actual native Adventure human-input turns, capture local history
and roster, then attach resources, routes, notices and native macro state.
Restore into a new native sim, check timeline, pending shipments, pending
reports, route closures, and independent evolution. No actual saga characters
or local hardware required.

## Emotional prefab compatibility

Native EntityAgent.set_state skips unknown keys and logs errors rather than
always raising. The combined restore now verifies the live NPC identity and
component layout, including exact state of the attached Island emotional
components. Tests run the same joint checkpoint with the enriched native
NPC prefab, and reject restoring it through the ordinary Adventure factory.
This check is not a full audit of every generic component or cold factory
configuration; matching trusted constructors remain required.
