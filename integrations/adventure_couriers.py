"""Physical dispatch and custody using the existing native journey and notice.

A trusted director establishes the sender's knowledge and authorizes one
specific report and reception location. No second travel clock or memory.
All dispatch records are director-only. Contact is place-level, not a proof
of line of sight, consent, or an independently true claim.
"""
from __future__ import annotations

from dataclasses import dataclass,asdict,replace
import json
from integrations.adventure_transport import NoticeBinding,_identity
from integrations.adventure_journeys import JourneyBinding,PREFIX


@dataclass(frozen=True)
class Mission:
    id:str
    sender:str
    author:str
    courier:str
    recipient:str
    target:str
    origin:str
    destination:str
    claim:str
    evidence:str
    started:int
    expires:int
    status:str
    arrived:int|None=None
    receipt:int|None=None
    ended:int|None=None


class CourierBinding:
    """Trusted dispatch; a carrier cannot deliver from transit or elsewhere."""
    def __init__(self,journeys,notices,senders,*,scope):
        if (scope!="synthetic" or not isinstance(journeys,JourneyBinding)
            or not isinstance(notices,NoticeBinding) or notices.world is not journeys.world
            or journeys._closed or notices._closed or journeys.policy is None
            or journeys.couriers is not None):
            raise ValueError("Active native journeys, provisions and notices required")
        self.journeys=journeys
        self.notices=notices
        self.world=journeys.world
        self._closed=False
        self._broken=False
        self._missions={}
        self._handoff_id=None
        self._senders=dict(senders)
        if (not self._senders or any(not _identity(s) or self._npc(a) is None
                                      for s,a in self._senders.items())):
            raise ValueError("Invalid trusted author identities")
        journeys.couriers=self

    def _npc(self,actor):
        if not isinstance(actor,str) or not actor.strip() or actor.strip()!=actor or actor.lower()=="all":
            return None
        rec=self.world.get_npc(actor)
        return rec if rec is not None and rec.name==actor else None

    def _channel(self,sender,recipient):
        c=self.notices._channels.get((sender,recipient))
        return c is not None and c.mode=="contact" and c.minutes==0 and c.drop_rate==0

    def holds(self,actor):
        return any(m.courier==actor and m.status in ("traveling","waiting")
                   for m in self._missions.values())

    def mission(self,id):
        with self.world.lock:
            return self._missions.get(id)


    def _new_dispatch_context(self,sender,courier,recipient,destination):
        if len(self._missions)>=128:
            raise ValueError("Diagnostic dispatch capacity reached")
        author=self._senders.get(sender)
        target=self.notices.recipient_entity(recipient)
        a,b,z=(self._npc(x) for x in (author,courier,target))
        if (a is None or b is None or z is None or len({author,courier,target})!=3
            or any(n.tier.value=="dead" for n in (a,b,z))
            or a.location_id!=b.location_id or a.location_id.startswith(PREFIX)
            or self.holds(courier) or courier in self.journeys.pending()):
            raise ValueError("Distinct NPCs and actual briefing contact required")
        if (not isinstance(destination,str) or
            (b.location_id,destination) not in self.journeys.routes.routes):
            raise ValueError("Agreed reception must use an existing direct route")
        return author,target,b

    def can_start(self,*,id,sender,courier,recipient,destination,claim,evidence,lifetime):
        """Read-only structural preflight for an authored native decision.

        Supply consumption and final travel eligibility remain owned by
        JourneyBinding/TravelPolicy at actual dispatch, not this preview.
        """
        with self.world.lock:
            if (self._closed or self._broken or self.notices._closed or self.journeys._broken
                or not _identity(id) or id in self._missions
                or not self._channel(sender,recipient)
                or type(lifetime) is not int or not 1<=lifetime<=43200):
                return False
            try:
                self.notices.validate_report(claim,evidence)
                _,_,carrier=self._new_dispatch_context(sender,courier,recipient,destination)
            except ValueError:
                return False
            route=self.journeys.routes.routes[(carrier.location_id,destination)]
            return (route.open and carrier.tier.value=="cold"
                    and carrier.location_id!=self.world.player_location_id)

    def dispatch(self,*,id,sender,courier,recipient,destination,claim,evidence,lifetime):
        """Exact replay is harmless. No dispatch if route or supplies fail.

        Only the trusted caller establishes knowledge and agreement to a
        sealed report. The recipient need not be at the agreed reception
        location when the carrier departs.
        """
        with self.world.lock:
            if self._closed or self._broken or self.notices._closed or self.journeys._broken:
                raise ValueError("Courier session unavailable")
            if not _identity(id) or not self._channel(sender,recipient):
                raise ValueError("Physical channel and synthetic dispatch ID required")
            self.notices.validate_report(claim,evidence)
            if type(lifetime) is not int or not 1<=lifetime<=43200:
                raise ValueError("Invalid mission lifetime")
            previous=self._missions.get(id)
            if previous:
                if (previous.sender,previous.courier,previous.recipient,previous.destination,
                    previous.claim,previous.evidence,previous.expires-previous.started)!=(
                    sender,courier,recipient,destination,claim,evidence,lifetime):
                    raise ValueError("Conflicting dispatch replay")
                return previous
            author,target,b=self._new_dispatch_context(sender,courier,recipient,destination)
            now=self.world.clock_minutes
            if not self.journeys._depart(courier,destination):
                return None
            m=Mission(id,sender,author,courier,recipient,target,b.location_id,
                destination,claim,evidence,now,now+lifetime,"traveling")
            self._missions[id]=m
            return m

    def arrived(self,trip):
        """Called only after native ledger arrival, before routine departure."""
        for id,m in self._missions.items():
            if m.courier==trip.actor and m.status=="traveling":
                if (trip.origin,trip.destination,trip.started)!=(m.origin,m.destination,m.started):
                    self._broken=True
                    raise ValueError("Courier arrival does not match entrusted trip")
                self._missions[id]=replace(m,status="waiting",arrived=self.world.clock_minutes)
                return

    def can_handoff(self,m):
        now=self.world.clock_minutes
        if (self._closed or self._broken or self._missions.get(m.id)!=m
            or m.status!="waiting" or m.arrived is None or not m.started<=m.arrived<=now<m.expires
            or not self._channel(m.sender,m.recipient)
            or self.notices.recipient_entity(m.recipient)!=m.target
            or m.courier in self.journeys.pending()):
            return False
        courier,target=self._npc(m.courier),self._npc(m.target)
        return (courier is not None and target is not None
                and courier.tier.value!="dead" and target.tier.value!="dead"
                and courier.location_id==target.location_id==m.destination
                and not m.destination.startswith(PREFIX))

    def tick(self):
        """Existing journey clock boundary: no separate timers or model calls."""
        with self.world.lock:
            if self._closed or self._broken:
                raise ValueError("Courier session unavailable")
            now=self.world.clock_minutes
            try:
                for id,m in sorted(self._missions.items()):
                    if m.status not in ("traveling","waiting"):
                        continue
                    if now>=m.expires:
                        self._missions[id]=replace(m,status="expired",ended=now)
                    elif self.can_handoff(m):
                        self._handoff_id=m.id
                        try:
                            receipt=self.notices._deliver_contact(m,self)
                        finally:
                            self._handoff_id=None
                        # Verify the original recipient digest, not a proposed
                        # delivery or a mere native bus publication.
                        from integrations.adventure_talemate_knowledge import export_received_report
                        packet=export_received_report(self.notices,run_id="integration-test-courier-check",
                            recipient=m.recipient,message_id=receipt,scope="synthetic")["packet"]["report"]
                        if packet["contact"]["dispatch_id"]!=m.id:
                            raise ValueError("Wrong native delivery receipt")
                        self._missions[id]=replace(m,status="delivered",receipt=receipt,ended=now)
            except Exception:
                self._broken=True
                raise

    def cancel(self,id):
        """Trusted loss/withdrawal; no inferred death or replacement courier."""
        with self.world.lock:
            m=self._missions[id]
            if m.status in ("traveling","waiting"):
                self._missions[id]=replace(m,status="canceled",ended=self.world.clock_minutes)
            return self._missions[id]

    def _validate(self,missions):
        now=self.world.clock_minutes
        if len(missions)>128 or len({m.id for m in missions})!=len(missions):
            raise ValueError("Invalid dispatch set")
        active=set()
        receipts=set()
        # The retained native digest is bounded. Validate every still-retained
        # physical receipt against the saved custody record, and reject a
        # pending mission that already has a delivered report.
        retained={}
        for recipient in sorted({m.recipient for m in missions}):
            for line in self.notices.received(recipient).splitlines():
                if not line:
                    continue
                report=json.loads(line.removeprefix("- "))
                contact=report.get("contact")
                if contact is not None:
                    id=contact["dispatch_id"]
                    if id in retained:
                        raise ValueError("Duplicate physical receipt in native digest")
                    retained[id]=(recipient,report)
        for m in missions:
            self.notices.validate_report(m.claim,m.evidence)
            if (not _identity(m.id) or not self._channel(m.sender,m.recipient)
                or self._senders.get(m.sender)!=m.author
                or self.notices.recipient_entity(m.recipient)!=m.target
                or len({m.author,m.courier,m.target})!=3
                or any(self._npc(x) is None for x in (m.author,m.courier,m.target))
                or (m.origin,m.destination) not in self.journeys.routes.routes
                or type(m.started) is not int or type(m.expires) is not int
                or not 0<=m.started<=now or not 1<=m.expires-m.started<=43200
                or m.status not in ("traveling","waiting","delivered","expired","canceled")
                or (m.arrived is not None and (type(m.arrived) is not int or not m.started<=m.arrived<=now))):
                raise ValueError("Invalid saved dispatch")
            if m.status in ("traveling","waiting"):
                if (m.courier in active or m.receipt is not None or m.ended is not None or now>=m.expires):
                    raise ValueError("Invalid active dispatch")
                active.add(m.courier)
                trip=self.journeys.pending().get(m.courier)
                if m.status=="traveling":
                    if m.arrived is not None or trip is None or (trip.origin,trip.destination,trip.started)!=(m.origin,m.destination,m.started):
                        raise ValueError("Missing physical courier trip")
                elif (trip is not None or m.arrived is None or self._npc(m.courier).location_id!=m.destination):
                    raise ValueError("Invalid waiting courier location")
            else:
                if type(m.ended) is not int or not m.started<=m.ended<=now:
                    raise ValueError("Invalid terminal dispatch time")
                if m.status=="delivered":
                    if (type(m.receipt) is not int or m.receipt<1 or m.receipt in receipts
                        or m.arrived is None or not m.arrived<=m.ended<m.expires):
                        raise ValueError("Invalid delivery receipt")
                    receipts.add(m.receipt)
                elif m.receipt is not None:
                    raise ValueError("Undelivered dispatch has receipt")
            if m.id in retained:
                recipient,report=retained.pop(m.id)
                if (m.status!="delivered" or recipient!=m.recipient
                    or report["message_id"]!=m.receipt or report["from"]!=m.sender
                    or report["claim"]!=m.claim or report["evidence"]!=m.evidence
                    or report["contact"]!={"dispatch_id":m.id,"author":m.author,
                        "courier":m.courier,"place":m.destination,
                        "entrusted_minute":m.started,"received_minute":m.ended}):
                    raise ValueError("Native physical receipt and custody disagree")
        if retained:
            raise ValueError("Physical receipt has no saved dispatch")

    def snapshot(self):
        with self.world.lock:
            if self._closed or self._broken or self.journeys._broken:
                raise ValueError("Courier session requires restore")
            self._validate(list(self._missions.values()))
            return {"schema":1,"scope":"synthetic","minute":self.world.clock_minutes,
                "senders":dict(self._senders),"missions":[asdict(m) for _,m in sorted(self._missions.items())]}

    @classmethod
    def restore(cls,journeys,notices,packet,*,scope):
        if (scope!="synthetic" or packet.get("schema")!=1 or packet.get("scope")!=scope
            or packet.get("minute")!=notices.world.clock_minutes):
            raise ValueError("Invalid courier checkpoint")
        bound=cls(journeys,notices,packet["senders"],scope=scope)
        try:
            missions=[Mission(**m) for m in packet["missions"]]
            bound._validate(missions)
            bound._missions={m.id:m for m in missions}
            return bound
        except Exception:
            bound.close()
            raise

    def close(self):
        with self.world.lock:
            self._closed=True
            if self.journeys.couriers is self:
                self.journeys.couriers=None
