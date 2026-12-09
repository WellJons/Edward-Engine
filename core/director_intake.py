"""Director-only autonomy matrix for a verified current scene.

No actor receives this packet as its own knowledge. A proposal is not an
event, and the checkpoint's outstanding player decision remains untouched.
"""
from core.context import ContextError
from core.turns import digest
from core.canon_opportunities import compile_candidate
from core.opportunity_rules import discover, validate_rule


def text(x,minimum=1,maximum=4000):
    return isinstance(x,str) and minimum<=len(x.strip())<=maximum


def matrix(checkpoint,viewer,participants,threads):
    if not isinstance(checkpoint,dict) or checkpoint.get('status')!='await_player' or not text(checkpoint.get('scene_id')) or not text(checkpoint.get('source_hash')) or not text(checkpoint.get('endpoint')) or type(checkpoint.get('revision')) is not int:
        raise ContextError('Verified waiting checkpoint required')
    if not text(viewer) or not isinstance(participants,list) or not participants:
        raise ContextError('Explicit scene participants required')
    actors={}
    for p in participants:
        if not isinstance(p,dict) or set(p)!={'actor','brief','goal','fear','boundary','voice','location'}:
            raise ContextError('Incomplete autonomy matrix row')
        actor=p['actor']
        b=p['brief']
        if not text(actor) or actor==viewer or actor in actors:
            raise ContextError('Player or duplicated NPC in matrix')
        if digest(b['packet'])!=b['hash'] or b['packet']['scope']!='director_only' or b['packet']['actor']!=actor or b['packet']['revision']!=checkpoint['revision']:
            raise ContextError('Stale NPC evidence')
        if not all(text(p[k]) for k in ('goal','fear','boundary','voice','location')):
            raise ContextError('Unresolved NPC characterization')
        actors[actor]=p
    if not isinstance(threads,list):
        raise ContextError('Explicit thread ledger required')
    seen=set()
    for t in threads:
        if not isinstance(t,dict) or set(t)!={'id','hash','debt','trigger','priority'} or not all(text(v) for v in t.values()) or t['id'] in seen:
            raise ContextError('Invalid active thread source')
        seen.add(t['id'])
    packet={'scope':'director_only','checkpoint':checkpoint,'viewer':viewer,
            'participants':[actors[k] for k in sorted(actors)],
            'active_threads':sorted(threads,key=lambda t:t['id']),
            'boundary':'All proposals are future possibilities. Do not speak or decide for the player, advance time, reveal private information, or force a payoff.'}
    return {'packet':packet,'hash':digest(packet)}


def compile_direction_proposals(brief,response,resources):
    """Validate director-generated possibilities against individual sources.

    Each actor and active thread must be considered. A conflict proposal
    binds two actual candidates but does not establish that they conflict.
    No automatic approval, registration or narrative publication occurs.
    """
    p=brief['packet']
    if p.get('scope')!='director_only' or digest(p)!=brief['hash']:
        raise ContextError('Changed autonomy matrix')
    if not isinstance(response,dict) or set(response)!={'matrix_hash','actors','threads','tensions','rules'} or response['matrix_hash']!=brief['hash']:
        raise ContextError('Stale director proposal')
    if any(not isinstance(response[k],list) for k in ('actors','threads','tensions','rules')):
        raise ContextError('Missing director decision lists')
    actors={x['actor']:x for x in p['participants']}
    rules={}
    for r in response['rules']:
        validate_rule(r)
        if r['actor'] not in actors or r['id'] in rules:
            raise ContextError('Unknown actor or duplicate candidate')
        # A model's own rationale cannot be an execution attestation.
        rules[r['id']]=r
    handled=set()
    assigned=set()
    for a in response['actors']:
        if not isinstance(a,dict) or set(a)!={'actor','disposition','reason','rule_ids'}:
            raise ContextError('Invalid actor decision')
        actor=a['actor']
        if actor not in actors or actor in handled or a['disposition'] not in ('propose','defer') or not text(a['reason'],25,2000):
            raise ContextError('Actor disposition missing')
        handled.add(actor)
        ids=a['rule_ids']
        if not isinstance(ids,list) or any(not isinstance(i,str) or i not in rules or rules[i]['actor']!=actor or i in assigned for i in ids) or len(set(ids))!=len(ids):
            raise ContextError('Candidate assigned to wrong actor')
        if bool(ids)!=(a['disposition']=='propose'):
            raise ContextError('Proposal disposition does not match candidates')
        assigned.update(ids)
    if handled!=set(actors) or assigned!=set(rules):
        raise ContextError('Participant or candidate ignored')
    ledger={t['id']:t for t in p['active_threads']}
    seen=set()
    for t in response['threads']:
        if not isinstance(t,dict) or set(t)!={'id','hash','disposition','reason','rule_ids'}:
            raise ContextError('Invalid thread disposition')
        tid=t['id']
        if tid not in ledger or tid in seen or t['hash']!=ledger[tid]['hash'] or t['disposition'] not in ('consider','defer') or not text(t['reason'],25,2000):
            raise ContextError('Stale or unknown thread')
        ids=t['rule_ids']
        if not isinstance(ids,list) or any(not isinstance(i,str) or i not in rules for i in ids) or len(set(ids))!=len(ids) or (t['disposition']=='defer' and ids):
            raise ContextError('Invalid thread candidate references')
        seen.add(tid)
    if seen!=set(ledger):
        raise ContextError('Active thread ignored')
    tensions=[]
    pairs=set()
    for t in response['tensions']:
        if not isinstance(t,dict) or set(t)!={'rules','reason'} or not text(t['reason'],30,2000):
            raise ContextError('Invalid potential tension')
        ids=t['rules']
        if not isinstance(ids,list) or len(ids)!=2 or any(not isinstance(i,str) or i not in rules for i in ids) or rules[ids[0]]['actor']==rules[ids[1]]['actor']:
            raise ContextError('Tension must reference two different NPCs')
        pair=tuple(sorted(ids))
        if pair in pairs:
            raise ContextError('Duplicate potential tension')
        pairs.add(pair)
        tensions.append(t)
    compiled=discover({a:x['brief'] for a,x in actors.items()},list(rules.values()),resources) if rules else None
    if compiled and compiled['plan']['deferred']:
        raise ContextError('Director proposed unsupported opportunity')
    result={'scope':'director_only','matrix_hash':brief['hash'],'response_hash':digest(response),
            'compiled':compiled,'potential_tensions':tensions,'requires_trusted_review':True,
            'independent_review':False,'execution_allowed':False,'canonical_write':False}
    return {'packet':result,'hash':digest(result)}
