"""Private narrative continuity for the restored Astra-directed local world.

The native ledger supplies actors, locations, elapsed time and journal.
Astra proposes one optional narrative development in its existing GM call.
No independent clock, extra generation, public gossip or material effects.
"""
from __future__ import annotations
import copy
import json
from core.turns import digest

MAX_THREADS=24
MAX_DELAY=365*1440

def _text(x,n):
    return isinstance(x,str) and 0<len(x.strip())<=n

def _delay(x):
    return type(x) is int and 1<=x<=MAX_DELAY

def director_context(world,state):
    """Only director context; never include this in public or NPC prompts."""
    now=world.clock_minutes
    remote=[]
    for name,r in sorted(world.all_npcs().items()):
        if r.location_id==world.player_location_id or r.location_id.startswith("edward_transit_") or r.tier.value=="dead":continue
        remote.append({"actor":name,"location":r.location_id,"role":r.role_summary,"goal":r.goal})
    # Keep existing story actors in the prompt even in large restored worlds.
    active={t["actor"]:t for t in state if t["next_minute"] is not None}
    remote.sort(key=lambda r:(r["actor"] not in active,
        active[r["actor"]]["next_minute"] if r["actor"] in active else 0,r["actor"]))
    locations={r["actor"]:r["location"] for r in remote}
    rows=[dict(t,location=locations[t["actor"]],previous_location=t["location"],due=t["next_minute"]<=now)
          for t in active.values() if t["actor"] in locations]
    rows.sort(key=lambda t:(not t["due"],t["next_minute"],t["id"]))
    # Reuse actual committed native outcomes, not a second simulation.
    # Select only nearby-to-thread or actor-specific evidence, within a
    # compact budget. Intentions, blocked actions and private NPC speech
    # do not count as material outcomes.
    sites={t["location"] for t in rows}|{t["previous_location"] for t in rows}
    evidence=[];room=2400
    if sites:
        for entry in reversed(world.get_narrative_log()):
            if entry["kind"] not in ("offscreen_resolution","timed_resolution"):continue
            if entry["location_id"] not in sites and entry["actor"] not in active:continue
            try:data=json.loads(entry["text"])
            except (TypeError,ValueError):continue
            if not isinstance(data,dict):continue
            outcome={k:data[k] for k in ("beat","minute","changes","transfer","shipment","political","military","military_readiness","military_departure","military_report") if k in data}
            if not any(k in outcome for k in ("changes","transfer","shipment","political","military","military_readiness","military_departure","military_report")):continue
            row={"id":entry["id"],"actor":entry["actor"],"location":entry["location_id"],"outcome":outcome}
            size=len(json.dumps(row,ensure_ascii=False))
            if size>room:continue
            evidence.append(row);room-=size
            if len(evidence)>=6:break
    return {"minute":now,"remote_actors":remote[:80],"threads":rows[:MAX_THREADS],"native_outcomes":list(reversed(evidence))}

def propose(state,proposal,*,now,remote,source_id,source_hash):
    """One optional narrative update; a malformed idea is simply ignored.

    Open means an intention/premise, not a future outcome. Advance means
    an actual ordinary narrative development decided when the thread is due.
    """
    if not isinstance(proposal,dict):return None
    op=proposal.get("op")
    note=proposal.get("note")
    delay=proposal.get("next_in_minutes")
    if not _text(note,1400):return None
    result=copy.deepcopy(state)
    if op=="open":
        if set(proposal)!={"op","actor","note","next_in_minutes"} or not _delay(delay):return None
        name=proposal["actor"]
        if not isinstance(name,str) or name not in remote:return None
        if any(t["actor"]==name and t["next_minute"] is not None for t in result):return None
        ident=digest([name,source_id,source_hash])[:24]
        if any(t["id"]==ident for t in result):return None
        # The private native journal already holds every committed revision.
        # Reclaim only a finished slot; never discard an unresolved story.
        if len(result)>=MAX_THREADS:
            finished=[t for t in result if t["next_minute"] is None]
            if not finished:return None
            oldest=min(finished,key=lambda t:(t["updated_minute"],t["id"]))
            result.remove(oldest)
        row={"id":ident,"actor":name,"location":remote[name],"premise":note.strip(),"latest":None,
             "next_minute":now+delay,"updated_minute":now,"revision":0,"source_id":source_id,"source_hash":source_hash}
        result.append(row)
    elif op=="advance":
        if set(proposal)!={"op","id","note","next_in_minutes"} or (delay is not None and not _delay(delay)):return None
        row=next((t for t in result if t["id"]==proposal["id"]),None)
        if row is None or row["next_minute"] is None or row["next_minute"]>now:return None
        if row["actor"] not in remote:return None
        row.update(location=remote[row["actor"]],latest=note.strip(),next_minute=None if delay is None else now+delay,
                   updated_minute=now,revision=row["revision"]+1,source_id=source_id,source_hash=source_hash)
    else:return None
    return result,copy.deepcopy(row)

def apply_director_thread(sim,proposal,after_id):
    """Append private native journal evidence and retain the current thread."""
    if proposal is None:return False
    from integrations.adventure_talemate_scene import _entry
    w=sim.ledger
    state=getattr(sim,"_edward_director_threads",[])
    source=next((e for e in reversed(w.get_narrative_log()) if e["id"]>after_id
                 and e["kind"]=="scene_resolution" and e["actor"]==w.player_name),None)
    if source is None:return False
    remote={r["actor"]:r["location"] for r in director_context(w,state)["remote_actors"]}
    # A proposal may only advance a thread that was due when the GM saw
    # its context, not one that became due after its prompt was sent.
    seen=getattr(getattr(sim,"_edward_director_model",None),"thread_context_minute",None)
    if type(seen) is not int:return False
    if proposal.get("op")=="advance":
        row=next((t for t in state if t["id"]==proposal.get("id")),None)
        if row is None or row["next_minute"] is None or row["next_minute"]>seen:return False
    decision=propose(state,proposal,now=w.clock_minutes,remote=remote,source_id=source["id"],source_hash=digest(_entry(source)))
    if decision is None:return False
    updated,row=decision
    w.append_narrative_entry(kind="director_thread",actor=row["actor"],location_id=row["location"],
        text=json.dumps(row,ensure_ascii=False,sort_keys=True))
    sim._edward_director_threads=updated
    return True

def validate_state(state):
    """Old checkpoints omit this optional director-only continuity state."""
    if not isinstance(state,list) or len(state)>MAX_THREADS:raise ValueError("Invalid director thread state")
    ids=set()
    keys={"id","actor","location","premise","latest","next_minute","updated_minute","revision","source_id","source_hash"}
    for row in state:
        if not isinstance(row,dict) or set(row)!=keys:raise ValueError("Invalid director thread row")
        if (not _text(row["id"],24) or row["id"] in ids or not _text(row["actor"],160) or not _text(row["location"],160)
            or not _text(row["premise"],1400) or (row["latest"] is not None and not _text(row["latest"],1400))
            or type(row["updated_minute"]) is not int or row["updated_minute"]<0
            or (row["next_minute"] is not None and (type(row["next_minute"]) is not int or row["next_minute"]<=row["updated_minute"]))
            or type(row["revision"]) is not int or row["revision"]<0 or type(row["source_id"]) is not int or row["source_id"]<=0
            or not _text(row["source_hash"],64)):
            raise ValueError("Invalid director thread continuity")
        ids.add(row["id"])
    return copy.deepcopy(state)
