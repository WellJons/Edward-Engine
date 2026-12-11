"""Private local world review BEFORE narrator generation.

Review native journal and authoritative domain deltas, not the narrator's
rendering. A model proposal never approves the whole native checkpoint:
unprojected agent components and first-turn baseline require trusted review.
"""
from core.turns import digest,canonical_json
from integrations.adventure_turn_review import validate_candidate,_native_ledger
from integrations.adventure_talemate_checkpoint import native_journal,validate_session,match_journal_extension
from integrations.adventure_talemate_scene import _entry

RULES={
    "agency":"No unchosen voluntary protagonist action, promise, route, thought or decision.",
    "knowledge":"Information follows actual perception or transmission; proximity alone is not knowledge.",
    "causality":"Effects follow established actions, abilities, limits and prior world state.",
    "physical":"Travel, time, resources, injuries, combat and death respect established mechanics.",
    "identity":"NPCs act from their own purposes, established identity and personal history.",
    "scale":"Consequences and reactions match the established stakes; no arbitrary nerf, worship or escalation.",
    "offscreen":"Remote developments have their own causes and elapsed time; no automatic player awareness.",
    "boundary":"Stop where a real player decision is due; do not resolve it on their behalf.",
}


def _change(before,after,*,has_base):
    if has_base and before==after:return None
    return {"before":before if has_base else None,"after":after,"baseline_known":has_base}


def evidence(candidate,base):
    p=validate_candidate(candidate,base)
    world=p["world"];new,log=native_journal(world)
    old={};old_log=[];prior=[]
    if base is not None:
        saved=validate_session(base)
        old,old_log=native_journal(saved["world"]);prior=saved["turns"]
        added=match_journal_extension(old_log,log)
    else:added=log
    before=_native_ledger(old) if base is not None else {}
    after=_native_ledger(new)
    sections={}
    for key in sorted(set(before)|set(after)):
        if key=="narrative_log":continue
        # The original ledger owns these values. No derived simulation.
        d=_change(before.get(key),after.get(key),has_base=base is not None)
        if d is not None:sections["ledger."+key]=d
    for key in sorted((set(old)|set(new))-{"native_adventure"}):
        d=_change(old.get(key),new.get(key),has_base=base is not None)
        if d is not None:sections["checkpoint."+key]=d
    # Agent internals may be very large and include private memory. Keep
    # their identity hash for the human's full-checkpoint review, not a
    # false claim that a bounded model prompt inspected them.
    packet={"scope":"director_only","candidate_hash":candidate["sha256"],
        "world_hash":world["sha256"],"base":p["base"],"action":p["action"],
        "baseline_known":base is not None,
        "minute_before":old.get("minute"),"minute_after":new["minute"],
        "viewer":new["player"],"journal":[_entry(e) for e in added],
        "selectable":p["entries"],"prior_visible":prior[-3:],
        "prior_visible_truncated":len(prior)>3,"sections":sections,
        "native_adventure_hash":digest(new["native_adventure"]),
        "unprojected":["native agent and GM component internals","older visible history outside last three turns"],
        "requires_full_trusted_review":True}
    return {"packet":packet,"hash":digest(packet)}


def projection(material):
    """Bound the model input without cutting event text or claiming full review.

    The complete evidence remains reproducible locally. Oversized sections
    are explicitly listed with their digests, not summarized by a model.
    The trusted reviewer still needs the entire candidate. A missing field
    cannot be cited as if the model saw its contents.
    """
    p=material["packet"]
    projected={k:v for k,v in p.items() if k!="sections"}
    projected["sections"]={}
    projected["omitted_sections"]={}
    # Reserve space for the rules, full journal, visibility sources and
    # coverage metadata. Never silently truncate those event sources.
    for key,value in sorted(p["sections"].items(),
            key=lambda item:(not item[0].startswith(("ledger.player","checkpoint.physical","checkpoint.resources")),item[0])):
        raw=canonical_json(value)
        if len(raw)<=16000:
            projected["sections"][key]=value
            if len(canonical_json(projected))<=100000:continue
            del projected["sections"][key]
        projected["omitted_sections"][key]={"hash":digest(value),"characters":len(raw)}
    if len(canonical_json(projected))>110000:
        raise ValueError("World journal and coverage exceed local review budget")
    return projected


def validate_report(material,response):
    p=material["packet"]
    if digest(p)!=material["hash"]:raise ValueError("Changed world review material")
    if (not isinstance(response,dict) or set(response)!={"evidence_hash","criteria","visibility"}
        or response["evidence_hash"]!=material["hash"]):
        raise ValueError("World review belongs to another candidate")
    projected=projection(material)
    refs={"journal:"+str(e["id"]) for e in p["journal"]}|set(projected["sections"])|{"action","boundary","coverage"}
    criteria=response["criteria"]
    if not isinstance(criteria,dict) or set(criteria)!=set(RULES):
        raise ValueError("All world criteria require explicit judgment")
    failed=[]
    def judgment(item,verdicts):
        if (not isinstance(item,dict) or set(item)!={"verdict","reason","refs"}
            or item["verdict"] not in verdicts
            or not isinstance(item["reason"],str) or not 15<=len(item["reason"].strip())<=2000
            or not isinstance(item["refs"],list) or not 1<=len(item["refs"])<=12
            or any(not isinstance(r,str) or r not in refs for r in item["refs"])):
            raise ValueError("Invalid evidence-bound world judgment")
    for k,item in criteria.items():
        judgment(item,("pass","fail","uncertain"))
        if item["verdict"]!="pass":failed.append(k)
    selectable={e["entry"]["id"]:e["hash"] for e in p["selectable"]}
    visible=[];seen=set();uncertain=False
    if not isinstance(response["visibility"],list):raise ValueError("Explicit visibility judgments required")
    for item in response["visibility"]:
        if not isinstance(item,dict) or set(item)!={"id","hash","verdict","reason","refs"}:
            raise ValueError("Invalid visibility judgment")
        i=item["id"]
        if type(i) is not int or i not in selectable or i in seen or selectable[i]!=item["hash"]:
            raise ValueError("Unknown or changed selectable source")
        seen.add(i)
        judgment({k:item[k] for k in ("verdict","reason","refs")},("visible","private","uncertain"))
        if "journal:"+str(i) not in item["refs"]:raise ValueError("Visibility must cite its exact source")
        if item["verdict"]=="visible":visible.append({"id":i,"hash":item["hash"]})
        if item["verdict"]=="uncertain":uncertain=True
    if seen!=set(selectable):raise ValueError("Omitted visibility judgment")
    packet={"scope":"synthetic","candidate_hash":p["candidate_hash"],"world_hash":p["world_hash"],
        "base":p["base"],"evidence_hash":material["hash"],"projection_hash":digest(projected),
        "omitted_sections":list(projected["omitted_sections"]),"response":response,
        "visible":sorted(visible,key=lambda x:x["id"]),"failed":sorted(failed),
        "status":"world_pass_proposal" if not failed and not uncertain and visible else "world_rejected",
        "publication_allowed":False,"world_changed":False,"requires_full_trusted_review":True}
    return {"packet":packet,"hash":digest(packet)}


def assess(candidate,base,*,model):
    from local_web.native_planner import model_json
    material=evidence(candidate,base)
    projected=projection(material)
    response=model_json(model,
        "You are a separate LOCAL private reviewer of a speculative fantasy world turn, before narration. "
        "Check each rule against actual native journal and before/after state. NPC knowledge is not global truth. "
        "Do not infer perception from co-location, invent facts, or correct the world. "
        "Report uncertain when evidence is insufficient. Agent internals, older history and explicitly omitted_sections are NOT fully projected. Do not cite omitted section contents. "
        "This is an advisory review of the supplied projection, never full checkpoint approval. "
        "Return exactly evidence_hash, criteria, visibility. Copy evidence_hash. "
        "criteria: each rule key maps to {verdict:pass/fail/uncertain,reason:15+ characters,refs:[exact evidence refs]}. "
        "Refs may be action, boundary, coverage, journal:ID or exact section key. "
        "visibility: one {id,hash,verdict:visible/private/uncertain,reason,refs} per selectable entry. "
        "Include journal:ID in each item's refs. A location match or journal kind does not prove visibility. "
        "No narration, no approval, no tools. ",
        {"evidence_hash":material["hash"],"evidence":projected,"rules":RULES})
    return validate_report(material,response)
