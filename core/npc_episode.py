"""Deterministic continuation of the invented warehouse rehearsal.

Only a confirmed departure can schedule an arrival. Observations are
separate from the full state. The traveller remains at the warehouse.
"""
from core.context import ContextError
from core.turns import digest
from core.npc_rehearsal import ACTORS, initial_state, actor_packet, resolve_choice, visible_events, VIEWER


def verified_fixture(state):
    # Reconstruct the bounded simulation from choices. Free-text reasons
    # never affect the outcome; they are not replayed or shown to the model.
    if not isinstance(state,dict) or not isinstance(state.get('decisions'),list) or len(state['decisions'])!=len(ACTORS):
        raise ContextError('Complete synthetic NPC receipt required')
    expected=initial_state()
    for actor,record in zip(ACTORS,state['decisions']):
        if record.get('actor')!=actor:
            raise ContextError('Invalid receipt actor')
        brief=actor_packet(expected,actor)
        expected=resolve_choice(expected,actor,{'actor':actor,'brief_hash':brief['hash'],
            'option':record.get('choice'),'reason':'Replay of the recorded bounded test choice.'})
    if {k:v for k,v in expected.items() if k!='decisions'}!={k:v for k,v in state.items() if k!='decisions'}:
        raise ContextError('Synthetic state does not match resolved choices')
    return state


def schedule(state):
    verified_fixture(state)
    departures=[e for e in state['events'] if e['actor']=='courier' and e['option']=='deliver']
    if bool(departures)!=bool(state['clinic_in_transit']) or len(departures)>1:
        raise ContextError('Invalid departure evidence')
    tasks=[{'kind':'clinic_arrival','due_minute':5,'cause':departures[0]['id']}] if departures else []
    return {'state':state,'minute':0,'tasks':tasks}


def advance(checkpoint,minutes):
    if type(minutes) is not int or not 0<=minutes<=60:
        raise ContextError('Invalid test duration')
    if not isinstance(checkpoint,dict) or type(checkpoint.get('minute')) is not int:
        raise ContextError('Invalid clock checkpoint')
    before=checkpoint['state']
    state={**before,'events':list(before['events']),'decisions':list(before['decisions'])}
    end=checkpoint['minute']+minutes
    pending=[]
    for task in checkpoint['tasks']:
        if task['due_minute']>end:
            pending.append(task)
            continue
        if task['kind']!='clinic_arrival' or state['clinic_in_transit']!=1:
            raise ContextError('Impossible scheduled arrival')
        cause=next((e for e in state['events'] if e['id']==task['cause']),None)
        if not cause or cause['actor']!='courier' or cause['option']!='deliver':
            raise ContextError('Arrival has no causal departure')
        state['clinic_in_transit']-=1
        state['clinic_delivered']+=1
        state['revision']+=1
        state['events'].append({'id':len(state['events'])+1,'actor':'courier','option':'arrive',
            'cause':cause['id'],'minute':task['due_minute'],
            'observations':{'courier':'Посылка доставлена в лечебницу.',
                            'clinic':'Курьер доставил одну посылку с лекарствами.'}})
    if sum(state[k] for k in ('stock','clinic_reserved','clinic_in_transit','clinic_delivered'))!=3:
        raise ContextError('Resource conservation violated')
    return {'state':state,'minute':end,'tasks':pending}


def player_packet(state):
    verified_fixture(state)
    events=visible_events(state,VIEWER)
    return {'player_action':'Путник находится на складе и наблюдает.',
            'visible_events':events,
            'boundary':'Путник остаётся на складе. Не описывай скрытые решения, прибытие курьера в лечебницу или действия путника, которых нет в данных.',
            'stop_reason':'natural_pause'}
