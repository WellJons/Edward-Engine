"""Private continuation rehearsal from an actual local web publication.

A director command is NOT a player action. Reuse the native agenda and
autonomous candidate/approval contracts, never call native_turn.propose.
This is a detached, bounded fork; ordinary pair/publication schemas still
require a human action. No chat, world reference or canonical writes.
"""
from core.turns import digest
from local_web.store import Conflict
from local_web.archive_storage import unpack
from integrations.adventure_talemate_checkpoint import validate_session
from integrations.adventure_turn_review import stage_autonomous,approve_autonomous,model_profile
from integrations.adventure_agenda import discover,stage

MAX_STEPS=8
MAX_MINUTES=60


def seal(p):
    return {"packet":p,"hash":digest(p)}


def checked(value):
    if (not isinstance(value,dict) or set(value)!={"packet","hash"}
        or digest(value["packet"])!=value["hash"]):
        raise ValueError("Changed continuation package")
    return value["packet"]


def head(store):
    """Read the exact stopped head and ensure no pending human turn."""
    with store.db() as c:
        c.execute("BEGIN")
        if not store._native_enabled(c):raise Conflict("Native rehearsal required")
        if c.execute("SELECT 1 FROM turns WHERE channel='chronicles' AND status IN ('queued','running')").fetchone():
            raise Conflict("Resolve the pending human action before continuation")
        row=c.execute("SELECT revision,pair_digest,bundle_digest,private_json FROM native_publications ORDER BY revision DESC LIMIT 1").fetchone()
        if row is None:raise Conflict("An approved native publication is required")
        bundle=unpack(c,row["private_json"],row["bundle_digest"])
        pair=bundle["pair"];p=validate_session(pair)
        if pair["sha256"]!=row["pair_digest"] or len(p["turns"])!=row["revision"]:
            raise ValueError("Published head identity differs")
        if model_profile(p["world"]["packet"])!={"mode":"fixture"}:
            raise ValueError("Autonomous agenda is currently qualified only for fixture worlds")
        return {"revision":row["revision"],"pair":pair["sha256"],
                "bundle":row["bundle_digest"],"world":p["world"]}


def unchanged(store,base):
    if head(store)!=base:raise Conflict("Published head or pending human action changed")


def _identity(base):
    return {k:base[k] for k in ("revision","pair","bundle")}|{"world":base["world"]["sha256"]}


def _context(base,chain):
    """Revalidate every prior reviewed autonomous step from the exact head."""
    if not isinstance(chain,list) or len(chain)>MAX_STEPS:
        raise ValueError("Invalid bounded continuation chain")
    current=base["world"];boundary="continue_world"
    for record in chain:
        if boundary!="continue_world" or set(record)!={"candidate","approval"}:
            raise ValueError("Continuation crossed a reviewed control boundary")
        candidate=record["candidate"];a=record["approval"]["packet"]
        expected=approve_autonomous(candidate,base=current,world_hash=a["world"],
            reviewed_hashes={e["id"]:digest(e) for e in a["visible"]},
            boundary=a["boundary"],evidence=a["evidence"],scope="synthetic")
        if expected!=record["approval"]:raise ValueError("Changed autonomous approval")
        current=candidate["packet"]["world"];boundary=a["boundary"]
        if current["packet"]["minute"]-base["world"]["packet"]["minute"]>MAX_MINUTES:
            raise ValueError("Continuation exceeded its simulated time budget")
    return current,boundary


def start(store,*,boundary,reviewer):
    """The trusted director, not this function, recognizes the current choice."""
    if boundary!="continue_world":raise ValueError("Explicit world-only boundary required")
    if not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>256:
        raise ValueError("Trusted director identity required")
    base=head(store)
    return seal({"schema":1,"scope":"synthetic","command":"continue_world",
        "human_action":None,"head":_identity(base),"reviewer":reviewer,
        "chain":[],"boundary":boundary,"canonical":False,"publication_allowed":False})


def _read(store,session):
    p=checked(session);base=head(store)
    if (set(p)!={"schema","scope","command","human_action","head","reviewer","chain","boundary","canonical","publication_allowed"}
        or p["schema"]!=1 or p["scope"]!="synthetic" or p["command"]!="continue_world"
        or p["human_action"] is not None or p["canonical"] is not False
        or p["publication_allowed"] is not False or p["head"]!=_identity(base)
        or not isinstance(p["reviewer"],str) or not p["reviewer"].strip() or len(p["reviewer"])>256):
        raise Conflict("Continuation does not belong to this exact published head")
    current,boundary=_context(base,p["chain"])
    if p["boundary"]!=boundary:raise ValueError("Changed reviewed control boundary")
    return base,p,current


def options(store,session,*,factory=None):
    base,p,current=_read(store,session)
    if p["boundary"]!="continue_world":raise Conflict("A player decision or successor choice is due")
    if len(p["chain"])>=MAX_STEPS or current["packet"]["minute"]-base["world"]["packet"]["minute"]>=MAX_MINUTES:
        raise Conflict("Bounded rehearsal budget reached")
    agenda=discover(current,boundary=p["boundary"],scope="synthetic",factory=factory)
    unchanged(store,base)
    return seal({"session":session["hash"],"agenda":agenda,"canonical":False,
        "publication_allowed":False})


def propose(store,session,offered,*,choice,factory=None):
    base,p,current=_read(store,session)
    if offered!=options(store,session,factory=factory):
        raise Conflict("Changed or stale native agenda")
    a=offered["packet"]["agenda"]
    # Reuse every native option, but only local/commander initiative has
    # the autonomous approval shape understood by the next step below.
    result=stage(current,a,choice=choice,reviewer=p["reviewer"],scope="synthetic",factory=factory)
    kind=result["packet"]["kind"]
    payload=result["packet"]["result"]
    candidate=None
    if kind=="local_initiative":candidate=payload["candidate"]
    elif kind=="commander_initiative":candidate=payload["packet"]["candidate"]
    if candidate is not None:
        w=candidate["packet"]["world"]
        if candidate!=stage_autonomous(w,base=current,scope="synthetic"):
            raise ValueError("Native candidate changed")
        if w["packet"]["minute"]-base["world"]["packet"]["minute"]>MAX_MINUTES:
            raise Conflict("Candidate exceeds bounded rehearsal time")
    unchanged(store,base)
    return seal({"session":session["hash"],"offered":offered,"choice":choice,
        "result":result,"candidate":candidate,"status":"needs_review" if candidate else "specialized_review_required",
        "canonical":False,"publication_allowed":False})


def review(store,session,proposal,*,attest,world_hash,selected,boundary,evidence):
    """No model rerun, no new human action, no publication of private work."""
    if attest is not True or not isinstance(evidence,str) or not 15<=len(evidence.strip())<=2000:
        raise ValueError("Explicit independent review of the entire candidate required")
    base,p,current=_read(store,session)
    if p["boundary"]!="continue_world" or len(p["chain"])>=MAX_STEPS:
        raise Conflict("Continuation boundary or budget reached")
    q=checked(proposal)
    if (q["session"]!=session["hash"] or q["status"]!="needs_review"
        or q["canonical"] is not False or q["publication_allowed"] is not False):
        raise ValueError("Expected an exact autonomous candidate")
    offer=checked(q["offered"])
    if offer["session"]!=session["hash"] or offer["canonical"] is not False or offer["publication_allowed"] is not False:
        raise ValueError("Changed continuation offer")
    a=checked(offer["agenda"]);r=checked(q["result"])
    matches=[o for o in a["options"] if o["id"]==q["choice"]]
    if (a["base"]!=current["sha256"] or a["boundary"]!="continue_world" or a["status"]!="ready"
        or len(matches)!=1 or r["base"]!=current["sha256"] or r["agenda_hash"]!=offer["agenda"]["hash"]
        or r["choice"]!=q["choice"] or r["kind"]!=matches[0]["kind"]):
        raise ValueError("Changed native agenda identity")
    kind=r["kind"]
    if kind=="local_initiative":candidate=r["result"]["candidate"]
    elif kind=="commander_initiative":candidate=r["result"]["packet"]["candidate"]
    else:raise ValueError("Specialized native review required")
    if candidate!=q["candidate"]:raise ValueError("Changed candidate")
    approval=approve_autonomous(candidate,base=current,world_hash=world_hash,
        reviewed_hashes=selected,boundary=boundary,evidence=evidence,scope="synthetic")
    chain=[*p["chain"],{"candidate":candidate,"approval":approval}]
    _context(base,chain)
    unchanged(store,base)
    return seal(p|{"chain":chain,"boundary":boundary})


def summary(session):
    p=checked(session)
    return {"status":p["boundary"],"steps":len(p["chain"]),"human_action":None,
        "canonical":False,"publication_allowed":False}
