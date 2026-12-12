"""Private encounter constraints from the actual source actor records.

A city is not a room; a true name is not necessarily a known name.
This is a fixed-boundary reviewed policy, not a universal language model.
No name disclosure or language acquisition is inferred from generated text.
"""
import re
import unicodedata
from core.turns import digest
from integrations.canon_migration_mapping import _seal,prepare_mapping
from integrations.postgres_migration_source import validate_capture

CHANNELS={"spoken","ancient_language","nonverbal"}

def candidates(capture,identities):
    p=validate_capture(capture)
    i=identities["packet"]
    if identities!=prepare_mapping(capture,identities=i["identities"],reviewer=i["reviewer"]):
        raise ValueError("Exact source actor mapping required")
    t={s["table"]:s["rows"] for s in p["sections"]}
    w=p["boundary"]["world"]
    grounds={r["actor"]:r for r in t["canon_agent_grounding"] if r["world"]==w}
    rows=[]
    for a in sorted((r for r in t["actors"] if r["world"]==w),key=lambda r:r["id"]):
        g=grounds.get(a["id"])
        c=a.get("condition") or {}
        flag=c.get("name_disclosed_to_ed")
        if flag is not None and type(flag) is not bool:
            raise ValueError("Invalid source name disclosure flag")
        mode=g.get("speech_mode") if g else None
        rows.append({"actor":a["id"],"native_name":i["identities"][a["id"]],
            "source_name":a["name"],"actor_hash":digest(a),"grounding_hash":digest(g) if g else None,
            "grounding_source_id":g["source_id"] if g else None,"grounding_source_hash":g["source_hash"] if g else None,
            "controller":a["controller"],"alive":a["alive"],"source_location":a["location"],
            "location_detail":c.get("location_detail"),"name_disclosed":flag,"speech_mode":mode})
    return _seal({"capture":capture["hash"],"identities":identities["hash"],"boundary":p["boundary"],
        "candidates":rows,"status":"private_perception_source","canonical_activation_allowed":False})

def review_encounter(capture,identities,source,*,decisions,reviewer):
    if source!=candidates(capture,identities):
        raise ValueError("Changed encounter source")
    if not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500 or not isinstance(decisions,list):
        raise ValueError("Explicit encounter review required")
    by_id={a["actor"]:a for a in source["packet"]["candidates"]}
    reviewed={}
    labels=set()
    for d in decisions:
        if not isinstance(d,dict) or set(d)!={"actor","candidate_hash","public_label","name_known",
                "access","comprehension","evidence","translation_sources"}:
            raise ValueError("Exact reviewed encounter disposition required")
        a=by_id.get(d["actor"])
        label=d["public_label"]
        if (a is None or a["actor"] in reviewed or a["controller"]!="world" or not a["alive"]
            or d["candidate_hash"]!=digest(a) or a["speech_mode"] not in CHANNELS
            or type(d["name_known"]) is not bool
            or (a["name_disclosed"] is False and d["name_known"])
            or not isinstance(label,str) or not label.strip() or label!=label.strip() or len(label)>200
            or label.casefold() in labels
            or d["access"] not in ("same_room","adjacent_visible","offscreen","unresolved")
            or d["comprehension"] not in ("direct","translation_required","nonverbal","unknown")
            or not isinstance(d["evidence"],str) or not d["evidence"].strip() or len(d["evidence"])>2000):
            raise ValueError("Invalid encounter disposition")
        if (a["speech_mode"]=="nonverbal")!=(d["comprehension"]=="nonverbal"):
            raise ValueError("Nonverbal source must remain nonverbal")
        if a["speech_mode"]=="ancient_language" and d["comprehension"]=="direct":
            raise ValueError("Ancient language requires separate confirmed comprehension")
        ts=d["translation_sources"]
        if (not isinstance(ts,list) or any(not isinstance(k,str) or k not in by_id or k==a["actor"] for k in ts)
            or len(set(ts))!=len(ts) or (ts and (d["access"]!="same_room" or d["comprehension"]!="direct"))):
            raise ValueError("Invalid reviewed translation bridge")
        if not d["name_known"] and _contains_identity(label,a):
            raise ValueError("Hidden identity in player-facing label")
        reviewed[a["actor"]]=a|d
        labels.add(label.casefold())
    for a in reviewed.values():
        if any(k not in reviewed or reviewed[k]["access"]!="same_room"
               or reviewed[k]["comprehension"] not in ("translation_required","unknown") for k in a["translation_sources"]):
            raise ValueError("Translation bridge must target a reviewed local utterance source")
    return _seal({"capture":capture["hash"],"source":source["hash"],"identities":identities["hash"],
        "boundary":source["packet"]["boundary"],"decisions":decisions,"reviewer":reviewer,
        "actors":[reviewed[k] for k in sorted(reviewed)],"status":"private_reviewed_encounter",
        "canonical_activation_allowed":False})

def _normalized(text):
    return unicodedata.normalize("NFKC",text).casefold().replace("ё","е")

def _contains_identity(text,actor):
    # Conservative literal token guard, not a semantic privacy proof.
    # Check individual name tokens as well as the full internal identity.
    text=_normalized(text)
    for name in (actor["native_name"],actor["source_name"]):
        for token in re.findall(r"[^\W_]+",_normalized(name)):
            if len(token)>=2 and re.search(r"(?<!\w)"+re.escape(token)+r"\w*",text):
                return True
    return False

def checked_public_text(policy,text):
    if not isinstance(text,str) or not text.strip() or len(text)>16000:
        raise ValueError("Explicit reviewed player-facing prose required")
    for a in policy["packet"]["actors"]:
        if not a["name_known"] and _contains_identity(text,a):
            raise ValueError("Undisclosed identity in public projection")
    return text


def bind_encounter(capture,identities,plan,source,review,*,scope):
    """Tie complete placed roster review to an exact stopped plan."""
    if scope!="synthetic":
        raise ValueError("Canonical encounter not activated")
    p=plan["packet"]
    if (digest(p)!=plan["hash"] or p["capture"]!=capture["hash"] or p["identities"]!=identities["hash"]
        or p["boundary"]!=source["packet"]["boundary"] or p["canonical_activation_allowed"] is not False):
        raise ValueError("Encounter belongs to another source plan")
    q=review["packet"]
    if review!=review_encounter(capture,identities,source,decisions=q["decisions"],reviewer=q["reviewer"]):
        raise ValueError("Changed encounter review")
    actors={a["actor"]:a for a in q["actors"]}
    placed={a["actor"]:a for a in p["seeds"]}
    if not set(placed)<=set(actors):
        raise ValueError("Every placed NPC requires an explicit encounter disposition")
    for a in placed.values():
        reviewed=actors[a["actor"]]
        if (reviewed["native_name"]!=a["native_name"]
            or (reviewed["access"] in ("same_room","adjacent_visible") and a["location"]!=p["player_location"])):
            raise ValueError("Native placement differs from reviewed encounter")
    # An absent actor is not automatically unknown: old companions may
    # be mentioned in a local conversation. Explicitly hidden names remain
    # protected even when the actor is not seeded.
    hidden=[a for a in source["packet"]["candidates"] if a["controller"]=="world"
        and (a["name_disclosed"] is False or (a["actor"] in actors and not actors[a["actor"]]["name_known"]))]
    return _seal({"scope":scope,"capture":capture["hash"],"plan":plan["hash"],
        "source":source["hash"],"review":review,"hidden":hidden,
        "status":"private_fixed_encounter_policy","canonical_activation_allowed":False})

def verify_bound_encounter(capture,identities,plan,source,binding,*,scope):
    if binding!=bind_encounter(capture,identities,plan,source,binding["packet"]["review"],scope=scope):
        raise ValueError("Changed encounter binding")
    return binding["packet"]


def bind_source_draft(capture,identities,draft,*,reviewer):
    """Match independently reviewed real boundary draft to exact captured rows.

    The draft stores source evidence and decisions, not fabricated hashes of
    rows not yet exported. A changed card, actor position or source revision
    requires a new review. Unlisted actors remain unreviewed/private.
    """
    s=candidates(capture,identities)
    if (not isinstance(draft,dict) or set(draft)!={"boundary","actors"}
        or draft["boundary"]!=s["packet"]["boundary"] or not isinstance(draft["actors"],list)):
        raise ValueError("Reviewed encounter draft belongs to another source boundary")
    by_id={a["actor"]:a for a in s["packet"]["candidates"]}
    decisions=[]
    source_keys={"actor","grounding_source_id","grounding_source_hash","source_location","location_detail",
        "speech_mode","name_disclosed"}
    decision_keys={"public_label","name_known","access","comprehension","evidence","translation_sources"}
    for row in draft["actors"]:
        if not isinstance(row,dict) or set(row)!=source_keys|decision_keys:
            raise ValueError("Exact source-bound encounter draft required")
        a=by_id.get(row["actor"])
        if a is None or any(row[k]!=a[k] for k in source_keys):
            raise ValueError("Reviewed encounter source changed")
        decisions.append({k:row[k] for k in decision_keys|{"actor"}}|{"candidate_hash":digest(a)})
    return s,review_encounter(capture,identities,s,decisions=decisions,reviewer=reviewer)


def local_known_name_policy(policy,revealed=()):
    """Apply discoveries made during local play, without rewriting source canon."""
    import copy
    result=copy.deepcopy(policy)
    if not revealed:return result
    actors=result["review"]["packet"]["actors"]
    allowed={a["actor"] for a in actors if not a["name_known"] and a["access"]=="same_room"}
    if not isinstance(revealed,(list,tuple)) or any(not isinstance(k,str) or k not in allowed for k in revealed):
        raise ValueError("Invalid local name discovery")
    known=set(revealed)
    for a in actors:
        if a["actor"] in known:
            a["name_known"]=True
            a["public_label"]=a["source_name"]
    result["hidden"]=[a for a in result["hidden"] if a["actor"] not in known]
    return result


def discover_local_names(policy,events,decisions,previous=()):
    """Recognize explicit self-introduction in an actually understood event.

    No inference from the native actor prefix or a name merely appearing in
    narration. A translated introduction requires the original utterance and
    an established translator. Other kinds of introductions remain optional
    future extensions; the source itself is never changed.
    """
    known=set(previous)
    actors={a["native_name"]:a for a in policy["review"]["packet"]["actors"] if "name_known" in a}
    by_id={e["id"]:e for e in events}
    chosen={}
    for d in decisions:
        e=by_id.get(d.get("id"))
        text=d.get("text")
        if not e or not isinstance(text,str) or e["kind"]!="npc_resolution":
            continue
        actor=actors.get(e["actor"])
        channel=d.get("channel")
        origin=e
        if channel=="translation":
            prior=chosen.get(d.get("translated_from"))
            origin=by_id.get(d.get("translated_from"))
            if not prior or prior.get("channel")!="untranslated" or not origin or actor is None:
                continue
            speaker=actors.get(origin["actor"])
            if not speaker or speaker["actor"] not in actor["translation_sources"] or actor["comprehension"]!="direct" or actor["access"]!="same_room":
                continue
        elif channel=="direct" and actor and actor["comprehension"]=="direct":
            speaker=actor
        else:
            chosen[d["id"]]=d
            continue
        if not speaker["name_known"] and speaker["access"]=="same_room":
            name=_normalized(speaker["source_name"])
            # Require the canonical full name as spoken, not a guessed alias.
            # The first-person introduction must appear in the actual event.
            pattern=r"(?:меня\s+зовут|мое\s+имя|я\s*[-—–:])\s*"+re.escape(name)+r"(?!\w)"
            if re.search(pattern,_normalized(origin["text"])) and re.search(r"(?<!\w)"+re.escape(name)+r"(?!\w)",_normalized(text)):
                known.add(speaker["actor"])
        chosen[d["id"]]=d
    return sorted(known)
