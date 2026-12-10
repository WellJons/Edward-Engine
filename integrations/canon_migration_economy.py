"""Preserve normalized legacy political models separately from actual stocks.

Deep Time has its own population, recipe, geography and time units. The
legacy seven counters do not determine those inputs. A rehearsal can use
explicit dimensionless test parameters, never an implicit conversion.
"""
import math
import re
from core.turns import digest
from integrations.canon_migration_mapping import _seal
from integrations.canon_migration_geography import prepare_geography

MODEL_SCOPE="provisional_normalized_simulation_resources_not_census_treasury_or_army_headcount"
FIELDS=("food","treasury","military","legitimacy","production","upkeep","next_due")

def prepare_economy(capture,geography,*,reviewer):
    if geography!=prepare_geography(capture,reviewer=geography["packet"]["reviewer"]):
        raise ValueError("Exact source geography required")
    if not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500:
        raise ValueError("Explicit economy reviewer required")
    records=[]
    for p in geography["packet"]["polities"]:
        m=p["legacy_runtime_model"]
        r=p["legacy_runtime_row"]
        if m is None or m["scope"]!=MODEL_SCOPE:
            raise ValueError("Missing or unsupported normalized model scope")
        if set(m["model"])!=set(FIELDS) or any(type(m["model"][k]) is not int or m["model"][k]<0
            or type(r[k]) is not int or r[k]<0 for k in FIELDS):
            raise ValueError("Invalid source normalized political counters")
        # These are distinct: a seed model may differ from evolved runtime.
        records.append({"id":p["id"],"name":p["name"],"source_hash":digest(p),
            "initial_model":m["model"],"current_model":{k:r[k] for k in FIELDS},
            "source_scope":MODEL_SCOPE,"actual_stock_known":False,"actual_population_known":False})
    return _seal({"capture":capture["hash"],"geography":geography["hash"],"records":records,
        "reviewer":reviewer,"status":"private_normalized_political_source",
        "canonical_activation_allowed":False})

def validate_specs(specs):
    """Native Deep Time scenario inputs, explicitly synthetic normalized units."""
    if not isinstance(specs,list) or not 1<=len(specs)<=32:
        raise ValueError("Explicit nonempty diagnostic polity specs required")
    keys=set()
    names={"gaia","grasslands","forests","chronicler","deep time"}
    for s in specs:
        if (not isinstance(s,dict) or set(s)!={"key","name","home","population","allocation","endowment","stocks"}
            or not isinstance(s["key"],str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}",s["key"])
            or s["key"] in keys or not isinstance(s["name"],str) or not s["name"].strip()
            or s["name"]!=s["name"].strip() or len(s["name"])>200 or s["name"].casefold() in names
            or s["home"]!="auto" or not _number(s["population"],positive=True)):
            raise ValueError("Invalid diagnostic polity identity or population")
        keys.add(s["key"])
        names.add(s["name"].casefold())
        for field in ("allocation","endowment","stocks"):
            v=s[field]
            if (not isinstance(v,dict) or any(not isinstance(k,str) or not k.strip() or k!=k.strip()
                    or len(k)>100 or not _number(n,positive=True) for k,n in v.items())):
                raise ValueError("Invalid diagnostic "+field)
        if not s["allocation"] or not math.isclose(sum(s["allocation"].values()),1.0,abs_tol=1e-9):
            raise ValueError("Explicit normalized labor allocation required")
    return specs

def _number(v,*,positive):
    return type(v) in (int,float) and math.isfinite(v) and (v>0 if positive else v>=0) and v<=1e9

def review_macro_profile(capture,geography,economy,*,decisions,reviewer):
    if economy!=prepare_economy(capture,geography,reviewer=economy["packet"]["reviewer"]):
        raise ValueError("Changed political model source")
    if not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500 or not isinstance(decisions,list):
        raise ValueError("Explicit diagnostic economic review required")
    records={p["id"]:p for p in economy["packet"]["records"]}
    seen=set()
    specs=[]
    for r in decisions:
        if (not isinstance(r,dict) or set(r)!={"id","source_hash","spec","evidence"}
            or r["id"] not in records or r["id"] in seen or r["source_hash"]!=digest(records[r["id"]])
            or not isinstance(r["evidence"],str) or not r["evidence"].strip() or len(r["evidence"])>2000):
            raise ValueError("Exact diagnostic polity disposition required")
        seen.add(r["id"])
        # None retains a deferred polity; it is not silently discarded.
        if r["spec"] is not None:
            if not isinstance(r["spec"],dict) or r["spec"].get("name")!=records[r["id"]]["name"]:
                raise ValueError("Native diagnostic identity differs from source")
            specs.append(r["spec"])
    if seen!=set(records):
        raise ValueError("Every source polity requires a disposition")
    validate_specs(specs)
    return _seal({"capture":capture["hash"],"geography":geography["hash"],"economy":economy["hash"],
        "decisions":decisions,"reviewer":reviewer,"polity_specs":specs,
        "status":"private_diagnostic_macro_profile","units":"native_synthetic_not_canonical",
        "canonical_activation_allowed":False})
