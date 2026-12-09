"""Discover bounded work candidates from director-reviewed, source-pinned rules.

Rules are private data supplied by the director, not a generator of new facts.
A match is a possible task, not a decision, conflict, or executed event.
"""
import re
from core.canon_opportunities import compile_candidate
from core.context import ContextError
from core.turns import digest

ID=re.compile(r'[A-Za-z0-9_-]{1,60}\Z')
FIELDS={'id','actor','kind','title','anchors','benefits','burden','risk','boundary','work','review_rationale'}


def ident(v):
    return isinstance(v,str) and ID.fullmatch(v) is not None


def integer(v,lo,hi):
    return type(v) is int and lo<=v<=hi


def string(v,lo=1,hi=200):
    return isinstance(v,str) and lo<=len(v.strip())<=hi


def vector(v):
    return isinstance(v,dict) and all(string(k,1,80) and integer(n,0,100) for k,n in v.items())


def validate_rule(rule):
    if not isinstance(rule,dict) or set(rule)!=FIELDS or not ident(rule['id']) or not string(rule['actor'],1,160):
        raise ContextError('Invalid opportunity rule identity')
    if rule['kind'] not in ('prepare','observe') or not string(rule['title'],5) or not string(rule['boundary'],20,1200):
        raise ContextError('Invalid opportunity rule task')
    if not string(rule['review_rationale'],30,2000) or not integer(rule['risk'],0,100):
        raise ContextError('Director review rationale and risk required')
    if not vector(rule['benefits']) or not vector(rule['burden']) or not any(rule['benefits'].values()) and not any(rule['burden'].values()):
        raise ContextError('Invalid motive vector')
    anchors=rule['anchors']
    if not isinstance(anchors,list) or not 1<=len(anchors)<=8:
        raise ContextError('Rule needs source pins')
    for a in anchors:
        if not isinstance(a,dict) or set(a)!={'type','key','excerpt','source_id','source_hash'} or a['type'] not in ('memory','concern','claim') or not all(string(a[k],12 if k=='excerpt' else 1,4000) for k in ('key','excerpt','source_id','source_hash')):
            raise ContextError('Invalid source pin')
    work=rule['work']
    if not isinstance(work,dict) or set(work)!={'duration','output','resource','followup'} or not integer(work['duration'],1,1440) or not string(work['output'],5):
        raise ContextError('Invalid bounded work specification')
    r=work['resource']
    if r is not None and (not isinstance(r,dict) or set(r)!={'id','units','wait_cost','max_wait'} or not ident(r['id']) or not integer(r['units'],1,100000) or not integer(r['wait_cost'],0,10000) or not integer(r['max_wait'],1,1440)):
        raise ContextError('Invalid resource requirement')
    f=work['followup']
    if f is not None and (not isinstance(f,dict) or set(f)!={'id','title','benefits','burden','duration','output'} or not ident(f['id']) or not string(f['title'],5) or not vector(f['benefits']) or not vector(f['burden']) or not any(f['benefits'].values()) and not any(f['burden'].values()) or not integer(f['duration'],1,1440) or not string(f['output'],5)):
        raise ContextError('Invalid follow-up specification')
    return rule


def discover(briefs,rules,resources):
    """Match exact actor evidence; never infer access from co-location."""
    if not isinstance(briefs,dict) or not isinstance(rules,list) or not 1<=len(rules)<=64 or not isinstance(resources,dict):
        raise ContextError('Invalid discovery inputs')
    for key,r in resources.items():
        if not ident(key) or not isinstance(r,dict) or not integer(r.get('capacity'),1,100000):
            raise ContextError('Invalid resource capacity')
    seen=set()
    semantic_keys=set()
    revisions=set()
    matches=[]
    deferred=[]
    for rule in rules:
        validate_rule(rule)
        rid=rule['id']
        if rid in seen:
            raise ContextError('Duplicate rule')
        seen.add(rid)
        b=briefs.get(rule['actor'])
        if b is None:
            deferred.append({'rule':rid,'reason':'actor_not_grounded_or_present'})
            continue
        p=b['packet']
        if p['actor']!=rule['actor'] or digest(p)!=b['hash']:
            raise ContextError('Invalid actor brief')
        revisions.add(p['revision'])
        spec={k:rule[k] for k in ('actor','kind','title','benefits','burden','risk','boundary')}
        spec['brief_hash']=b['hash']
        spec['anchors']=[{k:a[k] for k in ('type','key','excerpt')} for a in rule['anchors']]
        try:
            candidate=compile_candidate(b,spec)
        except ContextError:
            deferred.append({'rule':rid,'reason':'personal_evidence_or_calibration_changed'})
            continue
        if any((e['source_id'],e['source_hash'])!=(a['source_id'],a['source_hash'])
               for e,a in zip(candidate['candidate']['evidence'],rule['anchors'])):
            deferred.append({'rule':rid,'reason':'source_pin_changed'})
            continue
        f=rule['work']['followup']
        if f is not None and not (set(f['benefits'])|set(f['burden'])) <= set(p['motives']):
            deferred.append({'rule':rid,'reason':'followup_motives_uncalibrated'})
            continue
        need=rule['work']['resource']
        if need is not None and (need['id'] not in resources or need['units']>resources[need['id']]['capacity']):
            deferred.append({'rule':rid,'reason':'resource_unavailable'})
            continue
        semantic_key=digest({k:v for k,v in spec.items() if k!='brief_hash'})
        if semantic_key in semantic_keys:
            raise ContextError('Duplicate task proposal')
        semantic_keys.add(semantic_key)
        matches.append({'rule':rid,'rule_hash':digest(rule),'candidate':candidate,'work':rule['work'],
                        'requires_semantic_review':True})
    if len(revisions)>1:
        raise ContextError('Mixed world revisions')
    # One actor's alternative tasks are not concurrent demands.
    demand={}
    for m in matches:
        need=m['work']['resource']
        if need is not None:
            actor=m['candidate']['candidate']['spec']['actor']
            by_actor=demand.setdefault(need['id'],{})
            by_actor[actor]=max(by_actor.get(actor,0),need['units'])
    conflicts=[{'resource':r,'actors':sorted(a),'demand':sum(a.values()),'capacity':resources[r]['capacity']}
               for r,a in sorted(demand.items()) if len(a)>1 and sum(a.values())>resources[r]['capacity']]
    plan={'scope':'director_only','revision':next(iter(revisions),None),'matches':matches,'deferred':deferred,
          'potential_contention':conflicts,'executed':False}
    return {'plan':plan,'hash':digest(plan)}


def rebind_after_own_registration(old_brief,new_brief,candidate):
    """Only allow revision changes caused by this transaction's prior inserts.

    Caller must serialize the world and verify the revision delta. This
    helper checks that all actor evidence and calibration remained identical.
    """
    for b in (old_brief,new_brief):
        if digest(b['packet'])!=b['hash']:
            raise ContextError('Changed brief')
    old,new=old_brief['packet'],new_brief['packet']
    if {k:v for k,v in old.items() if k!='revision'}!={k:v for k,v in new.items() if k!='revision'} or new['revision']<old['revision']:
        raise ContextError('Actor evidence changed')
    if compile_candidate(old_brief,candidate['candidate']['spec'])!=candidate:
        raise ContextError('Candidate does not match old brief')
    spec=candidate['candidate']['spec']|{'brief_hash':new_brief['hash']}
    return compile_candidate(new_brief,spec)
