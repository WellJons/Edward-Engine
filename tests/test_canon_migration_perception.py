"""Fixed source encounter policy and exact local projection contracts."""
import copy
import unittest
from core.turns import digest
from test_canon_migration_mapping import fixture,pack
from integrations.canon_migration_mapping import prepare_mapping
from integrations.canon_migration_perception import candidates,review_encounter,bind_encounter
from integrations.adventure_migration_perception import review_visible_local,narrator_input
from integrations.adventure_checkpoint import _digest
from integrations.adventure_talemate_scene import _entry

def inputs(*,mode="ancient_language"):
    data=fixture()
    data["actors"][1]["condition"]={"name_disclosed_to_ed":False,"location_detail":"window"}
    data["canon_agent_grounding"][0]["speech_mode"]=mode
    data["canon_agent_grounding"][1]["speech_mode"]="spoken"
    c=pack(data)
    i=prepare_mapping(c,identities={"human":"Traveler","n1":"Sailor","n2":"Clerk"},reviewer="fixture")
    source=candidates(c,i)
    plan={"packet":{"capture":c["hash"],"identities":i["hash"],"boundary":c["packet"]["boundary"],
        "player":"Traveler","player_location":"harbor","canonical_activation_allowed":False,
        "seeds":[{"actor":"n1","native_name":"Sailor","location":"harbor"},
                 {"actor":"n2","native_name":"Clerk","location":"harbor"}]}}
    plan["hash"]=digest(plan["packet"])
    d=[]
    for a in source["packet"]["candidates"]:
        if a["controller"]=="player": continue
        first=a["actor"]=="n1"
        d.append({"actor":a["actor"],"candidate_hash":digest(a),
            "public_label":"Older stranger" if first else "Clerk","name_known":not first,
            "access":"adjacent_visible" if first and mode=="nonverbal" else "same_room",
            "comprehension":("nonverbal" if mode=="nonverbal" else "translation_required") if first else "direct",
            "evidence":"Fixture explicitly reviewed access",
            "translation_sources":["n1"] if not first and mode!="nonverbal" else []})
    review=review_encounter(c,i,source,decisions=d,reviewer="fixture")
    bound=bind_encounter(c,i,plan,source,review,scope="synthetic")
    return c,i,plan,source,bound,d

def checkpoint(plan,log,minute):
    w={"player_name":"Traveler","clock_minutes":minute,"player_location_id":"harbor",
        "npcs":{"Sailor":{"location_id":"harbor"},"Clerk":{"location_id":"harbor"}},"narrative_log":log}
    p={"schema":1,"scope":"synthetic","status":"private_local_rehearsal","canonical_activation_allowed":False,
        "plan":plan["hash"],"resume":"fixture","minute":minute,"player":"Traveler",
        "native_adventure":{"game_masters":{"GM":{"components":{"context_components":{"__world_ledger__":w}}}}}}
    return {"packet":p,"hash":_digest(p)}

def entry(n,actor,text):
    return {"id":n,"kind":"npc_resolution","actor":actor,"location_id":"harbor","clock":"00:01","tick":1,"text":text}

def decision(e,channel,text,translated_from=None):
    return {"id":e["id"],"hash":digest(_entry(e)),"channel":channel,"text":text,
        "evidence":"Fixture independent perception review","translated_from":translated_from}

class PerceptionMigrationTests(unittest.TestCase):
    def test_fixed_source_hidden_name_and_language(self):
        c,i,p,s,b,d=inputs()
        for bad in (d[0]|{"name_known":True},d[0]|{"public_label":"Sailor"},
                    d[0]|{"comprehension":"direct"}):
            with self.assertRaises(ValueError):
                review_encounter(c,i,s,decisions=[bad,d[1]],reviewer="fixture")
        r=review_encounter(c,i,s,decisions=d[:1],reviewer="fixture")
        with self.assertRaises(ValueError):
            bind_encounter(c,i,p,s,r,scope="synthetic")
    def test_only_reviewed_translation_reaches_draft(self):
        c,i,p,s,b,_=inputs()
        raw=[entry(1,"Sailor","Sailor says PRIVATE_UNTRANSLATED."),entry(2,"Clerk","I translate the request.")]
        base=checkpoint(p,[],0)
        candidate=checkpoint(p,raw,1)
        decisions=[decision(raw[0],"untranslated","The older stranger speaks unfamiliar words."),
                   decision(raw[1],"translation","The interpreter relays a request.",1)]
        args=(base,candidate,c,i,p,s,b)
        r=review_visible_local(*args,decisions=decisions,reviewer="fixture",scope="synthetic")
        public=narrator_input(*args,r,scope="synthetic")
        self.assertEqual(public["passages"],[x["text"] for x in decisions])
        self.assertNotIn("Sailor",str(public))
        self.assertNotIn("PRIVATE_UNTRANSLATED",str(public))
        for bad in ([decisions[0]|{"channel":"direct"},decisions[1]],
                    [decisions[0]|{"text":"Sailor speaks."},decisions[1]],
                    [decisions[0],decisions[1]|{"translated_from":None}],decisions[:1]):
            with self.assertRaises(ValueError):
                review_visible_local(*args,decisions=bad,reviewer="fixture",scope="synthetic")
    def test_nonverbal_adjacent_and_changed_location(self):
        c,i,p,s,b,_=inputs(mode="nonverbal")
        raw=[entry(1,"Sailor","The creature moves at the window.")]
        base=checkpoint(p,[],0)
        candidate=checkpoint(p,raw,1)
        args=(base,candidate,c,i,p,s,b)
        d=decision(raw[0],"nonverbal","The figure at the window shifts.")
        r=review_visible_local(*args,decisions=[d],reviewer="fixture",scope="synthetic")
        self.assertEqual(r["packet"]["visible"],[d["text"]])
        with self.assertRaises(ValueError):
            review_visible_local(*args,decisions=[d|{"channel":"direct"}],reviewer="fixture",scope="synthetic")
        changed=copy.deepcopy(candidate)
        changed["packet"]["native_adventure"]["game_masters"]["GM"]["components"]["context_components"]["__world_ledger__"]["npcs"]["Sailor"]["location_id"]="hill"
        changed["hash"]=_digest(changed["packet"])
        with self.assertRaises(ValueError):
            review_visible_local(base,changed,c,i,p,s,b,decisions=[d],reviewer="fixture",scope="synthetic")


    def test_exact_source_draft_and_translation_authorization(self):
        from integrations.canon_migration_perception import bind_source_draft
        c,i,p,s,b,d=inputs()
        keys=("actor","grounding_source_id","grounding_source_hash","source_location","location_detail",
              "speech_mode","name_disclosed")
        by_id={a["actor"]:a for a in s["packet"]["candidates"]}
        rows=[{k:by_id[r["actor"]][k] for k in keys}|{k:v for k,v in r.items() if k!="candidate_hash"} for r in d]
        draft={"boundary":s["packet"]["boundary"],"actors":rows}
        self.assertEqual(bind_source_draft(c,i,draft,reviewer="fixture"),(s,b["packet"]["review"]))
        changed=copy.deepcopy(draft)
        changed["actors"][0]["grounding_source_hash"]="wrong"
        with self.assertRaises(ValueError):
            bind_source_draft(c,i,changed,reviewer="fixture")
        r=review_encounter(c,i,s,decisions=[d[0],d[1]|{"translation_sources":[]}],reviewer="fixture")
        bound=bind_encounter(c,i,p,s,r,scope="synthetic")
        raw=[entry(1,"Sailor","Private words."),entry(2,"Clerk","The reply.")]
        with self.assertRaises(ValueError):
            review_visible_local(checkpoint(p,[],0),checkpoint(p,raw,1),c,i,p,s,bound,
                decisions=[decision(raw[0],"untranslated","Unknown words."),
                           decision(raw[1],"translation","A reply.",1)],reviewer="fixture",scope="synthetic")
