"""Opt-in native ObservationQueue quarantine for stopped local rehearsal.

Reuse the native queue for approved delivery; do not make a parallel agent
memory. Raw candidate observations are private and need per-recipient
semantic review. This does not guard other direct native observe calls or
prove the model's inference. Never enable canonical play from this alone.
"""
from __future__ import annotations
import copy
import threading
from core.turns import digest
from integrations.canon_migration_perception import _contains_identity

class ReviewedObservations:
    def __init__(self,sim,policy,*,scope):
        from concordia.components.game_master.make_observation import (
            ObservationQueue,DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY)
        if (scope!="synthetic" or sim.is_turn_busy()
            or policy["status"]!="private_fixed_encounter_policy"
            or policy["canonical_activation_allowed"] is not False):
            raise ValueError("Stopped reviewed local encounter required")
        self.sim=sim
        self.policy=copy.deepcopy(policy)
        self.queue=sim.observation_queue
        component=sim.game_master.get_component(DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY)
        if (not isinstance(self.queue,ObservationQueue) or component._queue is not self.queue
            or component._allow_llm_fallback or component._reformat_observations_in_specified_style
            or getattr(self.queue,"_edward_review",None) is not None):
            raise ValueError("Native queue must have no fallback or observation rewriter")
        self._native_add=self.queue.add
        self._native_play=sim.play
        self._lock=threading.RLock()
        self._pending=[]
        self._next=1
        self._closed=False
        self._names={sim.ledger.player_name,*sim.ledger.all_npcs()}
        self._locations={n:sim.ledger.get_npc(n).location_id for n in sim.ledger.all_npcs()}
        self._player_location=sim.ledger.player_location_id
        self.validate_approved_queue()
        # Keep the already reviewed initial queue exactly as supplied by
        # reviewed_resume. Only future native queue.add calls are held.
        self.queue._edward_review=self
        self.queue.add=self._capture
        # Native play may execute several agents before returning to the
        # director. In this fixed diagnostic mode that would skip reviews.
        sim.play=self._blocked_play

    def _blocked_play(self,*args,**kwargs):
        raise ValueError("Reviewed diagnostic queue requires single stopped world steps, not automatic play")

    def validate_approved_queue(self):
        q=self.queue.get_all()
        for name,events in q.items():
            if name not in self._names or not isinstance(events,list) or any(
                not isinstance(e,str) or not e.strip() for e in events):
                raise ValueError("Unexpected approved native observation queue")
            if name==self.sim.ledger.player_name and any(_contains_identity(e,a)
                for e in events for a in self.policy["hidden"]):
                raise ValueError("Undisclosed identity in approved native observation queue")
        return q

    def require_reviewed_boundary(self):
        if self._closed or self.sim.is_turn_busy():
            raise ValueError("Expected stopped observation-review boundary")
        with self._lock:
            if self._pending:
                raise ValueError("Review pending observations before another native world step")
            if (self.sim.ledger.player_location_id!=self._player_location
                or set(self.sim.ledger.all_npcs())!=set(self._locations)
                or any(self.sim.ledger.get_npc(n).location_id!=loc for n,loc in self._locations.items())):
                raise ValueError("Encounter placement changed; fresh source review required")
            self.validate_approved_queue()

    def _capture(self,entity_name,event,player_names):
        if not isinstance(entity_name,str) or not isinstance(event,str) or not event.strip():
            raise ValueError("Invalid native observation candidate")
        with self._lock:
            if self._closed:
                raise ValueError("Reviewed observation quarantine closed")
            names=list(player_names) if entity_name.lower().strip()=="all" else [entity_name]
            if any(n not in self._names for n in names):
                raise ValueError("Unreviewed recipient in fixed encounter")
            if len(set(names))!=len(names) or len(self._pending)+len(names)>512 or len(event)>32000:
                raise ValueError("Bounded native observation quarantine exceeded")
            for name in names:
                self._pending.append({"id":self._next,"recipient":name,"text":event})
                self._next+=1

    def snapshot(self):
        with self._lock:
            return {"schema":1,"next":self._next,"pending":copy.deepcopy(self._pending)}

    def restore(self,state):
        if self.sim.is_turn_busy() or self._closed:
            raise ValueError("Stopped native queue required")
        if (not isinstance(state,dict) or set(state)!={"schema","next","pending"}
            or state["schema"]!=1 or type(state["next"]) is not int or state["next"]<1
            or not isinstance(state["pending"],list) or len(state["pending"])>512):
            raise ValueError("Invalid observation quarantine state")
        last=0
        for row in state["pending"]:
            if (not isinstance(row,dict) or set(row)!={"id","recipient","text"}
                or type(row["id"]) is not int or not last<row["id"]<state["next"]
                or row["recipient"] not in self._names or not isinstance(row["text"],str)
                or not row["text"].strip() or len(row["text"])>32000):
                raise ValueError("Invalid saved observation candidate")
            last=row["id"]
        with self._lock:
            self._next=state["next"]
            self._pending=copy.deepcopy(state["pending"])

    def review(self,*,decisions,reviewer):
        """Review the entire exact pending batch; omit or deliver per recipient.

        Evidence is independently assessed by a trusted director, not
        generated by the queue. No raw text is automatically passed through.
        A projection may be shorter or translated, only with actual access.
        """
        if self.sim.is_turn_busy() or self._closed:
            raise ValueError("Review at a stopped boundary only")
        if not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500 or not isinstance(decisions,list):
            raise ValueError("Explicit observation reviewer required")
        with self._lock:
            if len(decisions)!=len(self._pending):
                raise ValueError("Every pending observation needs explicit disposition")
            for d,row in zip(decisions,self._pending):
                if (not isinstance(d,dict) or set(d)!={"id","source_hash","recipient","decision","text","evidence"}
                    or d["id"]!=row["id"] or d["source_hash"]!=digest(row) or d["recipient"]!=row["recipient"]
                    or d["decision"] not in ("deliver","omit")
                    or not isinstance(d["evidence"],str) or not d["evidence"].strip() or len(d["evidence"])>2000):
                    raise ValueError("Changed exact recipient observation review")
                text=d["text"]
                if d["decision"]=="omit":
                    if text is not None:
                        raise ValueError("Omitted observation cannot contain text")
                    continue
                if not isinstance(text,str) or not text.strip() or len(text)>16000:
                    raise ValueError("Explicit reviewed observation text required")
                if row["recipient"]==self.sim.ledger.player_name and any(
                    _contains_identity(text,a) for a in self.policy["hidden"]):
                    raise ValueError("Undisclosed identity in player observation")
            p={"state":digest(self.snapshot()),"policy":digest(self.policy),"decisions":copy.deepcopy(decisions),
                "reviewer":reviewer,"status":"private_reviewed_observation_batch","publication_allowed":False}
            return {"packet":p,"hash":digest(p)}

    def deliver(self,receipt):
        if self.sim.is_turn_busy() or self._closed:
            raise ValueError("Deliver at a stopped boundary only")
        with self._lock:
            p=receipt["packet"]
            if receipt!=self.review(decisions=p["decisions"],reviewer=p["reviewer"]):
                raise ValueError("Stale observation review")
            for d in p["decisions"]:
                if d["decision"]=="deliver":
                    self._native_add(d["recipient"],d["text"],())
            count=len(self._pending)
            self._pending.clear()
            return count

    def close(self):
        with self._lock:
            if not self._closed:
                self.queue.add=self._native_add
                self.queue._edward_review=None
                self.sim.play=self._native_play
                self._closed=True
