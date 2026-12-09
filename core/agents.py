"""NPC decision contract aligned with canon_agent_submit_intent.

The model proposes a bounded intention. Only the authoritative world engine
can resolve consequences. No actor is given another actor's private packet.
"""
from __future__ import annotations

from core.context import ContextError, compile_actor_context
from core.turns import digest

ACTIONS = {'observe', 'prepare', 'gesture', 'communicate'}


def decision_context(actor, own_packet, observations, confirmed_contacts):
    # SQL also returns a director-only interpretation ledger. It must not be
    # treated as the character's own factual knowledge or fed to its agent.
    if not isinstance(own_packet, dict):
        raise ContextError('Invalid private actor packet')
    own_packet = {k:v for k,v in own_packet.items() if k != 'presence_memory'}
    base = compile_actor_context(actor, own_packet, observations)['packet']
    if not isinstance(confirmed_contacts, list) or any(
        not isinstance(x, str) or not x or x == actor for x in confirmed_contacts
    ):
        raise ContextError('Invalid confirmed contact list')
    if len(set(confirmed_contacts)) != len(confirmed_contacts):
        raise ContextError('Duplicate contact')
    if type(own_packet.get('revision')) is not int:
        raise ContextError('Missing world revision')
    memory = own_packet.get('memory')
    claims = own_packet.get('known_claims')
    if not isinstance(memory, dict) or not isinstance(claims, list):
        raise ContextError('Missing personal memory or claims')
    if any(not isinstance(c, dict) or not isinstance(c.get('id'), str) for c in claims):
        raise ContextError('Invalid known claim')
    base['confirmed_contacts'] = sorted(confirmed_contacts)
    return {'packet': base, 'hash': digest(base)}


def validate_proposal(response, context):
    if not isinstance(response, dict) or set(response) != {'actor', 'context_hash', 'proposal'}:
        raise ContextError('Invalid decision envelope')
    packet = context['packet']
    if packet.get('scope') != 'private_actor' or digest(packet) != context['hash']:
        raise ContextError('Context has been changed')
    if response['actor'] != packet['actor'] or response['context_hash'] != context['hash']:
        raise ContextError('Wrong actor or stale context')
    own = packet['own_state']
    p = response['proposal']
    required = {'action','intent','reason','memory_keys','claim_ids'}
    if not isinstance(p, dict) or not required <= set(p) or set(p) - required - {'target','channel'}:
        raise ContextError('Unexpected proposal fields')
    action = p['action']
    if not isinstance(action, str) or action not in ACTIONS or action not in own['allowed_intents']:
        raise ContextError('Unsupported action')
    for key in ('intent','reason'):
        if not isinstance(p[key], str) or not p[key].strip() or len(p[key]) > 1200:
            raise ContextError('Invalid intention or reason')
    for key in ('memory_keys','claim_ids'):
        if not isinstance(p[key], list) or any(not isinstance(x,str) or not x for x in p[key]):
            raise ContextError('Invalid evidence list')
        if len(set(p[key])) != len(p[key]):
            raise ContextError('Duplicate evidence')
    if not p['memory_keys'] and not p['claim_ids']:
        raise ContextError('Evidence required')
    if set(p['memory_keys']) - set(own['memory']):
        raise ContextError('Unknown memory')
    if set(p['claim_ids']) - {c['id'] for c in own['known_claims']}:
        raise ContextError('Unlearned claim')
    target = p.get('target')
    if 'target' in p and (not isinstance(target, str) or target not in packet['confirmed_contacts']):
        raise ContextError('Unconfirmed contact')
    if action == 'communicate':
        if not target or own.get('speech_mode') == 'nonverbal' or p.get('channel') != own.get('speech_mode'):
            raise ContextError('Invalid communication channel')
    elif 'channel' in p:
        raise ContextError('Unexpected communication channel')
    return {'actor': packet['actor'], 'revision': own['revision'], 'proposal': p}


def observation_rehearsal(context):
    """Technical proposal only. Never use as an NPC's actual creative choice."""
    packet = context['packet']
    own = packet['own_state']
    keys = sorted(own['memory'])
    claims = [c['id'] for c in own['known_claims']]
    return {'actor':packet['actor'], 'context_hash':context['hash'], 'proposal':{
        'action':'observe', 'intent':'Technical observation rehearsal, no performed action.',
        'reason':'Validate the engine evidence contract without executing an action.',
        'memory_keys':keys[:1], 'claim_ids':[] if keys else claims[:1]}}
