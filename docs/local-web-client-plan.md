# Local Chronicles web client — deployment and interface plan

Decision recorded from the author: finish the Concordia/Talemate integration first, install the qualified build on the author's computer, then build a private web interface accessible on the home router's LAN. This document is a design contract, not an installed server or completed frontend.

## Deployment gates

1. Finish native protagonist succession, autonomous scene/archive integration, military/world process and canon migration acceptance checks. Keep the existing canonical snapshot untouched until the migration is verified.
2. Install both pinned engines with separate environments on the author's hardware. Test local model and embedding performance with the actual supported models; no assumption that synthetic CI proves narrative quality.
3. Rehearse save/restore, rejected drafts, a complete autonomous/player turn, and successor isolation. Only then enable the live story on the local server.
4. Inspect the pinned Talemate frontend and APIs for reusable chat/session components before selecting a new frontend framework. Add the map and Chronicles-specific panels around existing capabilities rather than creating another world simulator.

## Proposed local topology

Browser (PC / phone / tablet on the same home LAN) -> single authenticated web application -> reviewed turn orchestration -> Concordia native world, Talemate narrative, local model provider, authoritative saves and Notion synchronization.

The host can be the main PC initially; a Mac mini can be considered for the web service and persistence if measurements support a split with model inference on the main PC. Do not select hardware placement or framework until the installation and performance checks. Keep inference endpoints and the database private to the server or explicitly authorized hosts. Use a reserved LAN address or local hostname, a local login, firewall rules restricted to the intended LAN, no router WAN forwarding and no public exposure by default. Keep secrets server-side. The browser does not receive private world snapshots or NPC planning data.

## Player interface

- Center: chronological immersive story/chat, player input in natural language and a distinct Continue command for world-driven continuation. Do not expose implementation steps, dice, or forced RPG dialogue choices as the default.
- Map: initially only canon-confirmed geography known to the current protagonist. Distinguish heard-about, visited, and currently observable locations. No omniscient army positions, enemy routes or secret locations; uncertain reports are labelled. Travel updates after committed world events, not by dragging a marker.
- Character panel: known appearance and physical condition, established abilities, equipment, current companions, personally known relationships and obligations. Do not publish hidden attributes, NPC intentions, exact unknown capabilities or unobserved deaths.
- Journal: previous approved scenes, personally learned stories, letters/rumors, chronology and optional summaries, with known uncertainty and provenance. Retain the former protagonist's story in an out-of-character archive; never inject it into a successor's private in-character context.
- Atmosphere: optional dark fantasy visual treatment and a responsive layout; mobile chat/map tabs can replace desktop columns. The player's focus remains the story.

## Interface boundaries and acceptance

A chat submission is not a world update. Use a unique request ID and expected revision; keep a single writer and a durable pending/review/committed state. The browser may show activity status or a clearly marked draft; only approved narration becomes story history. Reconnection or a second browser tab must not repeat a turn. Save/restore and rollback must keep world and story in agreement. Serve only current-viewer projections for map/character/journal. Switch viewpoint only after a validated successor transition; all secret knowledge stays private. World time advances through story simulation, not elapsed wall time while the user is offline.

All layout/framework/host details remain proposed; no deployment, external port opening, canon advancement, or new engine is authorized by this plan.
