"""Bounded NPC decision rehearsal with explicit world resolution.

Invented test village, no access to the actual chronicle. The model picks
one eligible option and explains its intention. The resolver, not the
model, owns resource transfers, observations and consequences.
"""
from core.agents import decision_context, validate_proposal
from core.context import ContextError
from core.turns import digest

ACTORS=('quartermaster','courier')
VIEWER='traveller'


def initial_state():
    return {'revision':0,'stock':3,'clinic_reserved':0,'clinic_delivered':0,'clinic_in_transit':0,
            'events':[],'decisions':[]}


def options(state,actor):
    if actor=='quartermaster':
        return [
            {'id':'allocate','action':'prepare','memory_keys':['duty'],
             'intent':'Reserve one sealed medicine parcel for the clinic.',
             'blocked':None if state['stock']>0 else 'No stock'},
            {'id':'reserve','action':'prepare','memory_keys':['shortage'],
             'intent':'Keep the stock in reserve for the next storm.',
             'blocked':None},
            {'id':'wait','action':'observe','memory_keys':['duty'],
             'intent':'Wait without moving supplies.','blocked':None}]
    if actor=='courier':
        return [
            {'id':'deliver','action':'prepare','memory_keys':['promise'],
             'intent':'Depart for the adjacent clinic with the reserved parcel.',
             'blocked':None if state['clinic_reserved']>0 else 'No parcel allocated'},
            {'id':'ask','action':'communicate','memory_keys':['promise'],
             'intent':'Ask the quartermaster for an update.',
             'target':'quartermaster','channel':'spoken','blocked':None},
            {'id':'wait','action':'observe','memory_keys':['fatigue'],
             'intent':'Rest without moving supplies.','blocked':None}]
    raise ContextError('Unknown rehearsal actor')


def visible_events(state,actor):
    return [{'id':e['id'],'actor':e['actor'],'report':e['observations'][actor]}
            for e in state['events'] if actor in e['observations']]


def actor_packet(state,actor):
    if actor not in ACTORS or len(state['decisions'])>=len(ACTORS) or ACTORS[len(state['decisions'])]!=actor:
        raise ContextError('Wrong actor turn')
    if actor=='quartermaster':
        own={'goal':'Help the clinic without exhausting the reserve',
             'fear':'A second storm leaves the village without medicine',
             'memory':{'duty':'You promised to consider clinic requests.',
                       'shortage':'You remember a shortage during the previous storm.'},
             'voice':'Practical, cautious, brief'}
        observations=[{'observer':actor,'text':'Three sealed parcels in stock; the clinic requested one.'}]
        contacts=['courier']
    else:
        own={'goal':'Fulfil a promise to the clinic before resting',
             'fear':'Failing to deliver help when it is needed',
             'memory':{'promise':'You promised the clinic to ask about available medicine.',
                       'fatigue':'You have been working all morning.'},
             'voice':'Direct, impatient when a task is unfinished'}
        observations=[{'observer':actor,'text':'The clinic is adjacent to the store; you may carry one parcel if allocated.'}]
        observations += [{'observer':actor,'text':e['report'],'event_id':e['id']} for e in visible_events(state,actor)]
        contacts=['quartermaster']
    own.update(actor=actor,revision=state['revision'],allowed_intents=['prepare','observe','communicate'],
               speech_mode='spoken',known_claims=[])
    context=decision_context(actor,own,observations,contacts)
    available=options(state,actor)
    packet={'context':context,'options':available,'state_hash':digest(state)}
    return {'packet':packet,'hash':digest(packet)}


def resolve_choice(state,actor,response):
    brief=actor_packet(state,actor)
    if not isinstance(response,dict) or set(response)!={'actor','brief_hash','option','reason'}:
        raise ContextError('Invalid choice envelope')
    if response['actor']!=actor or response['brief_hash']!=brief['hash']:
        raise ContextError('Stale or wrong actor choice')
    reason=response['reason']
    if not isinstance(reason,str) or not 10<=len(reason.strip())<=1000:
        raise ContextError('Explain the choice')
    choice=next((x for x in brief['packet']['options'] if x['id']==response['option']),None)
    if choice is None or choice['blocked'] is not None:
        raise ContextError('Ineligible choice')
    ctx=brief['packet']['context']
    proposal={k:choice[k] for k in ('action','intent','memory_keys','target','channel') if k in choice}
    proposal.update(reason=reason,claim_ids=[])
    validated=validate_proposal({'actor':actor,'context_hash':ctx['hash'],'proposal':proposal},ctx)
    # Copy, do not mutate a caller's checkpoint or execute free-text reasons.
    next_state={**state,'events':list(state['events']),'decisions':list(state['decisions'])}
    option=choice['id']
    observations={}
    if actor=='quartermaster':
        if option=='allocate':
            next_state['stock']-=1
            next_state['clinic_reserved']+=1
            public='Заведующий складом отложил одну запечатанную посылку с лекарствами для лечебницы.'
            observations={'courier':'Для лечебницы выделена одна посылка. Её можно забрать.','traveller':public}
        elif option=='reserve':
            observations={'quartermaster':'Запас оставлен на складе.'}
        else:
            observations={'quartermaster':'Заведующий пока не перемещает запас.'}
    elif option=='deliver':
        next_state['clinic_reserved']-=1
        next_state['clinic_in_transit']+=1
        # Departure is resolved; travel and arrival require a later tick.
        # Do not silently teleport resources or assign a completed delivery.
        observations={'courier':'Вы забрали посылку и отправились к лечебнице; доставка ещё не завершена.',
                      'traveller':'Курьер забрал выделенную посылку и направился к лечебнице.'}
    elif option=='ask':
        observations={'courier':'Курьер спросил заведующего о выделении лекарства.',
                      'quartermaster':'Курьер спросил о выделении лекарства.',
                      'traveller':'Курьер обратился к заведующему с вопросом о лекарстве.'}
    else:
        observations={'courier':'Курьер решил отдохнуть.'}
    next_state['events'].append({'id':len(state['events'])+1,'actor':actor,
                                 'observations':observations,'option':option})
    next_state['decisions'].append({'actor':actor,'choice':option,
                                   'proposal_hash':digest(validated),'brief_hash':brief['hash']})
    next_state['revision']+=1
    if min(next_state[k] for k in ('stock','clinic_reserved','clinic_in_transit','clinic_delivered'))<0 or sum(next_state[k] for k in ('stock','clinic_reserved','clinic_in_transit','clinic_delivered'))!=3:
        raise ContextError('Resource conservation violated')
    return next_state
