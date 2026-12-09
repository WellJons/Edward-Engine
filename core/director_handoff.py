"""Bind a trusted director's explicit selection to a rollback-only plan.

This is not authentication: the caller providing the attestation is trusted.
A model's own review/rationale is never automatically promoted to approval.
"""
from core.context import ContextError
from core.turns import digest
from core.director_intake import compile_direction_proposals
from core.opportunity_rules import ident,string,integer


def proposal_receipt(brief,response,resources):
    if not isinstance(resources,list) or len(resources)>32:
        raise ContextError('Explicit resource list required')
    resource_map={}
    for r in resources:
        if not isinstance(r,dict) or set(r)!={'id','zone','capacity'} or not ident(r['id']) or not string(r['zone'],1,160) or not integer(r['capacity'],1,100000) or r['id'] in resource_map:
            raise ContextError('Invalid resource declaration')
        resource_map[r['id']]=r
    compiled=compile_direction_proposals(brief,response,resource_map)
    packet={'matrix_hash':brief['hash'],'proposal_hash':digest(response),
            'compiled_hash':compiled['hash'],'resources':sorted(resources,key=lambda r:r['id']),
            'scope':'rollback_only'}
    return {'packet':packet,'hash':digest(packet)}


def approved_config(brief,bundle):
    if not isinstance(bundle,dict) or set(bundle)!={'mode','proposal','resources','approval'} or bundle['mode']!='director_rollback_only':
        raise ContextError('Rollback-only director package required')
    receipt=proposal_receipt(brief,bundle['proposal'],bundle['resources'])
    a=bundle['approval']
    if not isinstance(a,dict) or set(a)!={'receipt_hash','accepted','selected'} or a['receipt_hash']!=receipt['hash'] or a['accepted'] is not True:
        raise ContextError('Trusted director attestation missing or stale')
    rules={r['id']:r for r in bundle['proposal']['rules']}
    if not isinstance(a['selected'],list) or not a['selected']:
        raise ContextError('No approved candidate to execute')
    selected={}
    for item in a['selected']:
        if not isinstance(item,dict) or set(item)!={'id','rationale'} or not isinstance(item['id'],str) or item['id'] not in rules or item['id'] in selected or not string(item['rationale'],30,2000):
            raise ContextError('Invalid approved candidate')
        selected[item['id']]=item['rationale']
    # Preserve proposal order; only the external attestation supplies rationale.
    approved=[r|{'review_rationale':selected[r['id']]} for r in rules.values() if r['id'] in selected]
    used={r['work']['resource']['id'] for r in approved if r['work']['resource'] is not None}
    config={'mode':'rollback_only','rules':approved,
            'resources':[r for r in receipt['packet']['resources'] if r['id'] in used]}
    return {'config':config,'receipt_hash':receipt['hash'],'approval_hash':digest(a),
            'selected_count':len(approved),'unselected_count':len(rules)-len(approved)}
