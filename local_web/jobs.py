"""Durable private orchestration for native rehearsal requests only.

The worker never approves its own results. Only the trusted local reviewer
can advance the approval gate. Browser sees stage names, not private material.
"""
import json
import time
from local_web.store import Conflict,now

NEXT={"proposing":{"world_review","failed"},"world_review":{"approved"},
      "approved":{"drafting","failed"},"drafting":{"narrative_review","failed"},
      "failed":set(),"narrative_review":set()}
def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
def sealed(value):
    raw=encode(value)
    if len(raw.encode("utf-8"))>64*1024*1024:raise ValueError("Private job artifact too large")
    return raw
def public_job(c):
    row=c.execute("SELECT j.stage,j.updated_at,j.error_code,j.policy FROM native_jobs j JOIN turns t ON t.request_id=j.request_id WHERE t.channel='chronicles' AND t.status='queued'").fetchone()
    if not row:return None
    result=dict(row)
    config=json.loads(result.pop("policy"))
    if config.get("astra_story_play"):result["story_play"]=True
    return result

def public_worker(c):
    row=c.execute("SELECT value FROM settings WHERE key='native_worker_heartbeat'").fetchone()
    if row:
        try:
            record=json.loads(row["value"]);age=time.time()-record["time"]
            if 0<=age<=8 and record["state"]!="offline":
                return {"online":True,"state":record["state"]}
        except (ValueError,TypeError,KeyError):pass
    return {"online":False,"state":"offline"}

class Jobs:
    def __init__(self,store):self.store=store
    def current(self):
        with self.store.db() as c:
            if not self.store._native_enabled(c):raise Conflict("Native rehearsal not enabled")
            r=c.execute("SELECT t.request_id,t.user_text,j.stage,j.policy,j.candidate,j.approval,j.draft,j.error_code,j.updated_at FROM turns t JOIN native_requests n ON n.request_id=t.request_id LEFT JOIN native_jobs j ON j.request_id=t.request_id WHERE t.channel='chronicles' AND t.status='queued'").fetchone()
            if not r:return None
            row=dict(r)
            command=self.store._world_command(c,row["request_id"])
            if command is not None:row["command"]=command
            for k in ("policy","candidate","approval","draft"):
                if row[k] is not None:row[k]=json.loads(row[k])
            return row
    def begin(self,request,policy):
        raw=sealed(policy)
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if not self.store._native_enabled(c) or not c.execute("SELECT 1 FROM native_requests n JOIN turns t ON t.request_id=n.request_id WHERE t.request_id=? AND t.status='queued'",(request,)).fetchone():
                raise Conflict("No exact pending native request")
            old=c.execute("SELECT policy FROM native_jobs WHERE request_id=?",(request,)).fetchone()
            if old:
                if old["policy"]!=raw:raise Conflict("Worker configuration changed for pending request")
                return False
            c.execute("INSERT INTO native_jobs(request_id,stage,policy,updated_at) VALUES(?,'proposing',?,?)",(request,raw,now()))
            return True
    def move(self,request,expected,next_stage,*,artifact=None,error_code=None):
        if next_stage not in NEXT.get(expected,set()):raise ValueError("Invalid job transition")
        field={"world_review":"candidate","approved":"approval","narrative_review":"draft"}.get(next_stage)
        if bool(field)!=(artifact is not None):raise ValueError("Expected exact transition artifact")
        if next_stage=="failed":
            if error_code not in ("proposal_failed","proposal_interrupted","draft_failed","worker_configuration","specialist_review_required","player_decision_required"):
                raise ValueError("Invalid public failure code")
        elif error_code is not None:raise ValueError("Unexpected error")
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if next_stage=="approved":
                # Preserve fixture/manual legacy transitions when the opt-in
                # world gate is absent, but never bypass an existing review.
                required=c.execute("SELECT 1 FROM settings WHERE key='world_review_required' AND value='1'").fetchone()
                has_review=c.execute("SELECT 1 FROM native_world_reviews WHERE request_id=?",(request,)).fetchone()
                if required or has_review:
                    from local_web.world_review_queue import require_approval
                    old=c.execute("SELECT candidate FROM native_jobs WHERE request_id=? AND stage='world_review'",(request,)).fetchone()
                    if not old:raise Conflict("Exact world review required")
                    require_approval(c,request,json.loads(old["candidate"]),artifact)
            if next_stage=="drafting":
                from local_web.source_direction import ready
                old=c.execute("SELECT approval FROM native_jobs WHERE request_id=? AND stage='approved'",(request,)).fetchone()
                if not old:raise Conflict("Approved native source required")
                ready(c,request,json.loads(old["approval"]))
            if next_stage=="world_review" and isinstance(artifact,dict):
                from local_web.native_preparation import require_candidate
                require_candidate(c,request,artifact)
                command=self.store._world_command(c,request)
                packet=artifact.get("packet",{})
                if command=="continue_world" and ("action" not in packet or packet["action"] is not None):raise Conflict("Expected world-only candidate")
                if command is None and "action" in packet and packet["action"] is None:raise Conflict("Human request cannot accept a world-only candidate")
                archived=c.execute("SELECT 1 FROM native_world_retries WHERE request_id=? AND candidate_hash=?",
                    (request,artifact.get("sha256"))).fetchone()
                if archived:
                    # An identical rejected branch never gets another review.
                    next_stage="failed";error_code="world_repeat";field=None
            sql="UPDATE native_jobs SET stage=?,updated_at=?,error_code=?";args=[next_stage,now(),error_code]
            if field:sql+=","+field+"=?";args.append(sealed(artifact))
            cur=c.execute(sql+" WHERE request_id=? AND stage=? AND EXISTS(SELECT 1 FROM turns WHERE request_id=? AND status='queued')",[*args,request,expected,request])
            if cur.rowcount!=1:raise Conflict("Native job no longer at expected stage")
            return next_stage
    def approve(self,request,approval):
        from integrations.adventure_turn_review import validate_approval
        row=self.current()
        if not row or row["request_id"]!=request or row["stage"]!="world_review":raise Conflict("No exact candidate awaiting review")
        validate_approval(row["candidate"],approval,self.store.native_base())
        self.move(request,"world_review","approved",artifact=approval)
    def retry_proposal(self,request):
        """Explicit local retry, never automatically repeat an interrupted proposal."""
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            cur=c.execute("UPDATE native_jobs SET stage='retry_proposal',error_code=NULL,updated_at=? WHERE request_id=? AND stage='failed' AND error_code IN ('proposal_failed','proposal_interrupted') AND EXISTS(SELECT 1 FROM turns WHERE request_id=? AND status='queued')",(now(),request,request))
            if cur.rowcount!=1:raise Conflict("Only failed local proposal can be retried")
            # Worker consumes this explicit retry marker once.
    def consume_retry(self,request):
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            cur=c.execute("UPDATE native_jobs SET stage='proposing',updated_at=? WHERE request_id=? AND stage='retry_proposal' AND EXISTS(SELECT 1 FROM turns WHERE request_id=? AND status='queued')",(now(),request,request))
            return cur.rowcount==1

    def heartbeat(self,state):
        if state not in ("starting","working","idle","world_review","narrative_review","drafting","failed","configuration_mismatch","offline","changed","approved","retry_proposal"):
            raise ValueError("Invalid worker health")
        value=encode({"time":time.time(),"state":state})
        with self.store.db() as c:
            c.execute("INSERT INTO settings(key,value) VALUES('native_worker_heartbeat',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(value,))
