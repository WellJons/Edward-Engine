"""Canon-grounded opportunity preparation; no invented facts or performed action.

Local director proposals are bound to actor-specific evidence and a revision.
A structural pass does not establish semantic relevance or independent review.
"""
from core.context import ContextError
from core.turns import digest

ACCESS={'direct','reported','limited_perception'}
KINDS={'prepare','observe'}


def opportunity_brief(actor,revision,grounding,claims,motives):
    if not isinstance(actor,str) or not actor or type(revision) is not int or revision<0:
        raise ContextError('Invalid opportunity identity')
    if not isinstance(grounding,dict) or set(grounding)!={'source_id','source_hash','concern','memory','speech_mode'}:
        raise ContextError('Missing canonical grounding')
    if any(not isinstance(grounding[k],str) or not grounding[k].strip() for k in ('source_id','source_hash','concern','speech_mode')):
        raise ContextError('Incomplete grounding')
    if not isinstance(grounding['memory'],dict) or any(not isinstance(k,str) or not isinstance(v,str) or not v.strip() for k,v in grounding['memory'].items()):
        raise ContextError('Invalid personal memory')
    if not isinstance(claims,list) or not isinstance(motives,list) or any(not isinstance(m,str) or not m for m in motives):
        raise ContextError('Invalid personal evidence')
    ids=set()
    for c in claims:
        if not isinstance(c,dict) or set(c)!={'id','statement','channel','access','source_id','source_hash'}:
            raise ContextError('Incomplete claim provenance')
        if c['access'] not in ACCESS or any(not isinstance(v,str) or not v.strip() for v in c.values()) or c['id'] in ids:
            raise ContextError('Unverified or duplicate known claim')
        ids.add(c['id'])
    packet={'scope':'director_only','actor':actor,'revision':revision,'grounding':grounding,
            'claims':sorted(claims,key=lambda c:c['id']),'motives':sorted(set(motives))}
    return {'packet':packet,'hash':digest(packet)}


def compile_candidate(brief,spec):
    p=brief['packet']
    if p.get('scope')!='director_only' or digest(p)!=brief['hash']:
        raise ContextError('Changed opportunity context')
    required={'actor','brief_hash','kind','title','anchors','benefits','burden','risk','boundary'}
    if not isinstance(spec,dict) or set(spec)!=required or spec['actor']!=p['actor'] or spec['brief_hash']!=brief['hash']:
        raise ContextError('Stale or wrong opportunity proposal')
    if spec['kind'] not in KINDS:
        raise ContextError('Only preparation or observation is supported')
    for key,lo,hi in [('title',5,200),('boundary',20,1200)]:
        if not isinstance(spec[key],str) or not lo<=len(spec[key].strip())<=hi:
            raise ContextError('Invalid '+key)
    g=p['grounding']
    known={c['id']:c for c in p['claims']}
    evidence=[]
    seen=set()
    if not isinstance(spec['anchors'],list) or not 1<=len(spec['anchors'])<=8:
        raise ContextError('Explicit personal evidence required')
    for anchor in spec['anchors']:
        if not isinstance(anchor,dict) or set(anchor)!={'type','key','excerpt'}:
            raise ContextError('Invalid evidence anchor')
        kind,key,q=anchor['type'],anchor['key'],anchor['excerpt']
        if not isinstance(key,str) or not isinstance(q,str) or len(q.strip())<12 or len(q)>4000:
            raise ContextError('Invalid evidence excerpt')
        if not isinstance(kind,str) or (kind,key) in seen:
            raise ContextError('Repeated evidence anchor')
        seen.add((kind,key))
        if kind=='memory' and key in g['memory']:
            source=g['memory'][key]; sid,sh=g['source_id'],g['source_hash']; access='personal_memory'
        elif kind=='concern' and key=='current':
            source=g['concern']; sid,sh=g['source_id'],g['source_hash']; access='personal_concern'
        elif kind=='claim' and key in known:
            c=known[key]; source=c['statement']; sid,sh=c['source_id'],c['source_hash']; access=c['access']
        else:
            raise ContextError('Evidence not available to actor')
        if q not in source:
            raise ContextError('Excerpt not present in actor-specific evidence')
        evidence.append({**anchor,'source_id':sid,'source_hash':sh,'access':access})
    if type(spec['risk']) is not int or not 0<=spec['risk']<=100 or (spec['risk'] and 'safety' not in p['motives']):
        raise ContextError('Invalid risk calibration')
    for key in ('benefits','burden'):
        v=spec[key]
        if not isinstance(v,dict) or any(m not in p['motives'] or type(n) is not int or not 0<=n<=100 for m,n in v.items()):
            raise ContextError('Uncalibrated motive')
    if not any(spec['benefits'].values()) and not any(spec['burden'].values()):
        raise ContextError('No motive effect')
    candidate={'spec':spec,'evidence':evidence,'revision':p['revision'],'scope':'director_only'}
    return {'candidate':candidate,'hash':digest(candidate),'requires_semantic_review':True,
            'executed':False}
