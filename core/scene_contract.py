"""Bind source evidence, world observations, direction and obligations.

The contract is director-only. It is not permission to transmit private
state, establish facts, execute intentions, or close a narrative thread.
"""
from core.context import ContextError
from core.evidence import compile_source_evidence
from core.direction import validate_direction
from core.threads import validate_thread_use
from core.continuity import validate_continuity
from core.turns import digest


def assemble_scene(bundle,evidence,brief,direction,threads,decisions,continuity):
    packet=bundle['packet']
    if digest(packet)!=bundle['hash'] or packet['scope']!='director_only':
        raise ContextError('Invalid director context')
    for candidate in (brief,threads,continuity):
        if digest(candidate['packet'])!=candidate['hash']:
            raise ContextError('Changed scene input')
    b,c=brief['packet'],continuity['packet']
    if (b['scene_id'],b['revision'],b['viewer'])!=(packet['scene'],packet['revision'],c['viewer']):
        raise ContextError('Direction does not belong to scene')
    if (c['scene'],c['revision'])!=(packet['scene'],packet['revision']):
        raise ContextError('Continuity does not belong to scene')
    # Identical ID alone is insufficient: observations must match exactly.
    if b['events']!=packet['visible_events'] or c['events']!=packet['visible_events']:
        raise ContextError('Scene evidence mismatch')
    if threads['packet']['manifest_hash']!=packet['manifest_hash']:
        raise ContextError('Thread manifest mismatch')
    if evidence.get('source_manifest_hash')!=packet['manifest_hash']:
        raise ContextError('Source manifest mismatch')
    verified=compile_source_evidence(bundle,evidence['source_evidence'])
    if verified['compiler']!=evidence:
        raise ContextError('Unexpected compiler fields')
    directed=validate_direction(direction,brief)
    debt=validate_thread_use(threads,evidence['source_evidence'],decisions,packet['visible_events'])
    result={'scope':'director_only','scene':packet['scene'],'revision':packet['revision'],
            'context_hash':bundle['hash'],'source_compiler':verified['compiler'],
            'source_compiler_hash':verified['hash'],'direction':directed['plan'],
            'direction_hash':directed['hash'],'thread_ledger_hash':threads['hash'],
            'thread_decisions':decisions,'thread_decisions_hash':debt['decisions_hash'],
            'continuity':continuity,'event_ids':[e['id'] for e in packet['visible_events']]}
    return {'packet':result,'hash':digest(result)}


def verify_performance(contract,draft,continuity_plan):
    packet=contract['packet']
    if packet.get('scope')!='director_only' or digest(packet)!=contract['hash']:
        raise ContextError('Changed scene contract')
    if not isinstance(draft,dict) or draft.get('event_ids')!=packet['event_ids']:
        raise ContextError('Draft omits or changes scene events')
    performance=validate_continuity(continuity_plan,packet['continuity'],draft['text'])
    return {'contract_hash':contract['hash'],'draft_hash':digest(draft),
            'performance':performance,'requires_semantic_review':True,
            'canonical_write_allowed':False}
