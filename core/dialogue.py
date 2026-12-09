"""Validate a proposed dialogue action against an authoritative turn packet.

A local check is not semantic review or a world mutation. The database
still decides whether payment, disclosure, promise, or position is valid.
"""
from __future__ import annotations

from core.context import ContextError
from core.turns import digest

PAIR = {
    'say': {'speech'}, 'ask': {'speech'}, 'close': {'speech'},
    'offer_payment': {'speech','payer','coins'},
    'accept_payment': {'speech'}, 'reject_payment': {'speech'},
    'offer_promise': {'speech','coins','delay_minutes'},
    'accept_promise': {'speech'}, 'reject_promise': {'speech'},
    'disclose_fact': {'fact'},
}
GROUP = {
    'say': {'speech'}, 'ask': {'speech','target'}, 'propose': {'speech'},
    'support': {'speech','proposal_turn'}, 'oppose': {'speech','proposal_turn'},
    'abstain': {'speech','proposal_turn'}, 'pass': {'speech'},
    'leave': {'speech'}, 'disclose_fact': {'fact'},
}


def dialogue_context(packet, actor, mode, confirmed_members):
    if mode not in ('pair','group') or not isinstance(packet,dict):
        raise ContextError('Invalid conversation packet')
    if packet.get('actor')!=actor or type(packet.get('turn')) is not int or type(packet.get('revision')) is not int:
        raise ContextError('Wrong actor or invalid turn')
    if packet['turn']<1 or packet['revision']<0:
        raise ContextError('Invalid conversation revision')
    if mode=='group' and packet.get('status')!='open':
        raise ContextError('NPC may not answer a player turn')
    if not isinstance(confirmed_members,list) or any(not isinstance(x,str) or not x for x in confirmed_members):
        raise ContextError('Explicit confirmed members required')
    if len(set(confirmed_members))!=len(confirmed_members) or actor not in confirmed_members:
        raise ContextError('Invalid confirmed members')
    if mode=='pair':
        participants={actor,packet.get('counterparty',{}).get('id')}
        conv=packet.get('dialogue')
    else:
        raw=packet.get('participants')
        if not isinstance(raw,list) or any(not isinstance(x,dict) or not isinstance(x.get('id'),str) for x in raw):
            raise ContextError('Invalid group participants')
        participants={x['id'] for x in raw}
        conv=packet.get('meeting')
    if participants!=set(confirmed_members) or not isinstance(conv,str) or not conv:
        raise ContextError('Conversation presence not confirmed')
    allowed=packet.get('allowed_actions')
    if not isinstance(allowed,list) or any(not isinstance(x,str) for x in allowed):
        raise ContextError('Missing action contract')
    data={'scope':'private_dialogue','mode':mode,'conversation':conv,
          'actor':actor,'members':sorted(confirmed_members),'turn_packet':packet}
    return {'packet':data,'hash':digest(data)}


def validate_dialogue(response, context):
    if not isinstance(response,dict) or set(response)!={'context_hash','actor','proposal'}:
        raise ContextError('Invalid dialogue envelope')
    data=context['packet']
    if data.get('scope')!='private_dialogue' or digest(data)!=context['hash'] or response['context_hash']!=context['hash']:
        raise ContextError('Stale dialogue context')
    if response['actor']!=data['actor']:
        raise ContextError('Wrong speaker')
    p=response['proposal']
    if not isinstance(p,dict) or not isinstance(p.get('action'),str):
        raise ContextError('Invalid dialogue proposal')
    action=p['action']
    spec=PAIR if data['mode']=='pair' else GROUP
    packet=data['turn_packet']
    if action not in spec or action not in packet['allowed_actions'] or set(p)!=spec[action]|{'action'}:
        raise ContextError('Unsupported action or fields')
    if 'speech' in p and (not isinstance(p['speech'],str) or not p['speech'].strip() or len(p['speech'])>1600):
        raise ContextError('Invalid utterance')
    if 'target' in p and (not isinstance(p['target'],str) or p['target']==data['actor'] or p['target'] not in data['members']):
        raise ContextError('Unconfirmed recipient')
    if 'payer' in p and (not isinstance(p['payer'],str) or p['payer'] not in data['members']):
        raise ContextError('Invalid payer')
    if 'coins' in p and (type(p['coins']) is not int or not 1<=p['coins']<=100000):
        raise ContextError('Invalid amount')
    if 'delay_minutes' in p and (type(p['delay_minutes']) is not int or not 1<=p['delay_minutes']<=43200):
        raise ContextError('Invalid promise deadline')
    if 'fact' in p and (not isinstance(p['fact'],str) or not p['fact'].strip()):
        raise ContextError('Missing fact ID')
    # The DB enforces actual knowledge of fact IDs and the underlying
    # payment/promise state. An utterance is never automatically a fact.
    if 'proposal_turn' in p:
        if type(p['proposal_turn']) is not int or not 1<=p['proposal_turn']<packet['turn']:
            raise ContextError('Invalid proposal turn')
        if not any(x.get('turn')==p['proposal_turn'] and x.get('kind')=='agent_group_propose'
                   for x in packet.get('transcript',[]) if isinstance(x,dict)):
            raise ContextError('Unobserved proposal')
    return {'mode':data['mode'],'conversation':data['conversation'],'actor':data['actor'],
            'turn':packet['turn'],'revision':packet['revision'],'proposal':p.copy()}
