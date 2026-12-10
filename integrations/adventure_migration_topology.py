"""Detached native geography rehearsal; not a playable canonical checkpoint.

Original Adventure normalizes labels using ASCII. Explicit native slugs
are necessary for Russian display names. Build exact reviewed edges via
the existing WorldLedger and RouteBinding, not a second map engine.
"""
from __future__ import annotations
import re
from integrations.canon_migration_geography import review_route_durations
from integrations.canon_migration_mapping import prepare_mapping

def build_topology(capture,geography,route_projection,identity_mapping,*,scope):
    """Return a stopped native ledger and its guard for structural rehearsal.

    Only the player identity and registered places are materialized here.
    The legacy minute is a relative source counter, not a calendar date.
    No unconfirmed actor positions, NPCs, stocks, faction dispositions,
    invented descriptions, memories or historical paths are activated.
    """
    from examples.adventure.world_ledger import WorldLedger,normalize_location_id
    from integrations.adventure_routes import Route,RouteBinding
    if scope!="synthetic":
        raise ValueError("Detached structural rehearsal only")
    rp=route_projection["packet"]
    if route_projection!=review_route_durations(capture,geography,locations=rp["locations"],
            reviews=rp["reviewed"],reviewer=rp["reviewer"]):
        raise ValueError("Changed exact native route projection")
    ip=identity_mapping["packet"]
    if identity_mapping!=prepare_mapping(capture,identities=ip["identities"],reviewer=ip["reviewer"]):
        raise ValueError("Changed exact identity mapping")
    gp=geography["packet"]
    slugs=rp["locations"]
    if any(not re.fullmatch(r"[a-z0-9][a-z0-9_]{0,99}",s)
           or normalize_location_id(s)!=s or s=="unknown_location" for s in slugs.values()):
        raise ValueError("Explicit unique ASCII native location slugs required")
    player=next(a for a in ip["actors"] if a["controller"]=="player")
    start=slugs[player["source_location"]]
    world=WorldLedger(premise="Private structural migration rehearsal; not playable canon.",
        player_name=player["native_name"],starting_location_name=start,
        starting_location_description="",start_clock_minutes=0)
    guard=None
    try:
        # Create nodes before applying display names or edges. Verify
        # native fuzzy matching did not alias distinct source identities.
        for slug in slugs.values():
            if world.ensure_stub_location(slug)!=slug:
                raise ValueError("Native location alias collision")
        exits={slug:{} for slug in slugs.values()}
        for r in rp["native_routes"]:
            exits[r["origin"]][r["destination"]]=r["destination"]
        for loc in gp["places"]:
            slug=slugs[loc["id"]]
            world.expand_location(slug,name=loc["name"],description="",exits=exits[slug])
        guard=RouteBinding(world,[Route(**r) for r in rp["native_routes"]],scope=scope)
        actual=world.to_dict()
        if (set(actual["locations"])!=set(slugs.values())
            or actual["player_location_id"]!=start or world.clock_minutes!=0
            or actual["npcs"] or actual["narrative_log"]):
            raise ValueError("Detached native topology differs from reviewed source")
        for loc in gp["places"]:
            node=world.get_location(slugs[loc["id"]])
            if node.name!=loc["name"] or node.exits!=exits[node.location_id]:
                raise ValueError("Native place display name or directed edge changed")
        return world,guard
    except Exception:
        if guard is not None:
            guard.close()
        world.bus.close()
        raise
