"""Read-only, explicitly reviewed player-facing world atlas.

Not a canonical save or a source of simulation truth. Accept ONLY a small
public projection from a trusted local operator, never a raw NPC checkpoint.
Unknown values are absent or null; no generated map positions or secrets.
"""
import json
import re
from hashlib import sha256

MOODS={"neutral","court","wilds","night","sanctuary","danger"}
ID=re.compile(r"[a-zA-Z0-9_-]{1,80}\Z")

def obj(v,keys):
    if not isinstance(v,dict) or set(v)!=set(keys): raise ValueError("Invalid public projection fields")
    return v
def txt(v,n=2000,optional=False):
    if optional and v is None:return v
    if not isinstance(v,str) or not v.strip() or len(v)>n:raise ValueError("Invalid public text")
    return v
def ident(v):
    if not isinstance(v,str) or not ID.fullmatch(v):raise ValueError("Invalid public identifier")
    return v
def seq(v,n):
    if not isinstance(v,list) or len(v)>n:raise ValueError("Invalid public collection")
    return v
def integer(v):
    if type(v) is not int or v<0:raise ValueError("Invalid revision")
    return v
def unique(rows):
    if len({r["id"] for r in rows})!=len(rows):raise ValueError("Duplicate public ID")

def validate_world(p):
    obj(p,("schema","scope","revision","reviewer","source","scene","hero","people","places","routes","chronology"))
    if p["schema"]!=1 or p["scope"] not in ("reviewed_reference","fixture"):raise ValueError("Not a reviewed public reference")
    integer(p["revision"]);txt(p["reviewer"],200);txt(p["source"],300)
    s=obj(p["scene"],("title","date","place","description","mood","present"))
    for k in ("title","date","place"):txt(s[k],200,True)
    txt(s["description"],4000,True)
    if s["mood"] not in MOODS:raise ValueError("Unknown atmosphere")
    hero=obj(p["hero"],("name","condition","inventory","abilities"))
    txt(hero["name"],100);txt(hero["condition"],3000,True)
    for k in ("inventory","abilities"):
        if hero[k] is not None:
            for v in seq(hero[k],100):txt(v,500)
    for r in seq(p["people"],250):
        obj(r,("id","name","description","last_seen"))
        ident(r["id"]);txt(r["name"],200);txt(r["description"],3000,True);txt(r["last_seen"],300,True)
    unique(p["people"])
    people={r["id"] for r in p["people"]}
    present=seq(s["present"],50)
    if any(ident(v) not in people for v in present) or len(set(present))!=len(present):raise ValueError("Unreviewed scene participant")
    for r in seq(p["places"],250):
        obj(r,("id","name","description","kind"))
        ident(r["id"]);txt(r["name"],200);txt(r["description"],3000,True)
        if r["kind"] not in ("city","region","landmark","camp","other"):raise ValueError("Unknown public place kind")
    unique(p["places"]);places={r["id"] for r in p["places"]}
    edges=set()
    for r in seq(p["routes"],500):
        obj(r,("from","to","label"))
        a,b=ident(r["from"]),ident(r["to"])
        if a==b or a not in places or b not in places or (a,b) in edges:raise ValueError("Unreviewed or duplicate route")
        edges.add((a,b));txt(r["label"],300,True)
    for r in seq(p["chronology"],500):
        obj(r,("id","title","date","description"))
        ident(r["id"]);txt(r["title"],200);txt(r["date"],200,True);txt(r["description"],3000,True)
    unique(p["chronology"])
    encoded=json.dumps(p,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if len(encoded)>1_500_000:raise ValueError("Public reference too large")
    return sha256(encoded).hexdigest()

def packet(p):
    return {"digest":validate_world(p),"reference":p,"canonical":False,
        "simulation_connected":False}
