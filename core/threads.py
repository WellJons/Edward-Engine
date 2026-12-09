"""Canon obligations, not scripted future events.

The ledger is director-only. A deferred debt remains active. Resolving a
reference is never equivalent to executing an event or updating canon.
"""
from core.context import ContextError
from core.turns import digest, canonical_json

FIELDS={'id','hash','title','status','priority','trigger_context','dramatic_debt',
        'emotional_meaning','cost_of_ignoring','directly_related'}
STATUSES={'Активна','Спящая','Разрешена'}


def thread_brief(manifest_hash,manifest,rows,required_ids):
    if not isinstance(manifest_hash,str) or not manifest_hash:
        raise ContextError('Missing source manifest hash')
    if not isinstance(manifest,list) or not isinstance(rows,list):
        raise ContextError('Missing thread sources')
    sources={m['id']:m['hash'] for m in manifest}
    if len(sources)!=len(manifest):
        raise ContextError('Duplicate manifest source')
    index={}
    for row in rows:
        if not isinstance(row,dict) or set(row)!=FIELDS:
            raise ContextError('Incomplete canon obligation')
        ident=row['id']
        if not isinstance(ident,str) or not ident or ident in index:
            raise ContextError('Invalid or duplicate thread')
        if row['status'] not in STATUSES or type(row['directly_related']) is not bool:
            raise ContextError('Invalid thread state')
        for k in FIELDS-{'directly_related'}:
            if not isinstance(row[k],str) or not row[k].strip():
                raise ContextError('Missing thread field: '+k)
        if ident in sources:
            if row['hash']!=sources[ident]:
                raise ContextError('Stale thread snapshot')
            index[ident]=row
        elif ident in required_ids:
            raise ContextError('Required thread omitted from manifest')
    if not set(required_ids)<=set(index):
        raise ContextError('Required thread missing from ledger')
    packet={'scope':'director_only','manifest_hash':manifest_hash,
            'threads':sorted(index.values(),key=lambda x:(not x['directly_related'],x['id'])),
            'rule':'Past obligations do not establish future events. Only actual evidence can earn a payoff.'}
    return {'packet':packet,'hash':digest(packet)}


def validate_thread_use(brief,source_evidence,decisions,events):
    """Check considered/deferred/earned choices; semantic review remains necessary.

    Does not mutate thread state. A payoff may only be proposed from an already
    authoritative visible event with an actual causal relation verified elsewhere.
    """
    packet=brief['packet']
    if packet.get('scope')!='director_only' or digest(packet)!=brief['hash']:
        raise ContextError('Stale thread brief')
    if not isinstance(decisions,list) or not isinstance(source_evidence,list):
        raise ContextError('Missing obligation review')
    expected={t['id']:t for t in packet['threads'] if t['status']=='Активна'}
    evidence={e['id']:e for e in source_evidence}
    available={e['id'] for e in events}
    handled=set()
    for d in decisions:
        if not isinstance(d,dict) or set(d)!={'id','disposition','reason','event_ids'}:
            raise ContextError('Invalid thread decision')
        ident=d['id']
        if ident not in expected or ident in handled:
            raise ContextError('Unknown or repeated active obligation')
        handled.add(ident)
        e=evidence.get(ident)
        if not e or e.get('hash')!=expected[ident]['hash']:
            raise ContextError('Missing current source evidence')
        reason=d['reason']
        if not isinstance(reason,str) or not 25<=len(reason.strip())<=2000:
            raise ContextError('Explain the relevance or justified deferral')
        mode=d['disposition']
        if mode not in ('relevant','deferred','payoff_candidate'):
            raise ContextError('Unsupported thread decision')
        refs=d['event_ids']
        if not isinstance(refs,list) or any(type(x) is not int or x not in available for x in refs):
            raise ContextError('Unobserved or invented payoff event')
        if mode=='payoff_candidate' and not refs:
            raise ContextError('Payoff requires an existing event')
    if handled!=set(expected):
        raise ContextError('Active obligations ignored')
    return {'decisions_hash':digest(decisions),'reviewed':len(handled),
            'requires_semantic_review':True,'may_change_canon':False}
