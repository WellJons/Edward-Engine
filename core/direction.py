"""Evidence-bound dramatic direction.

This is a planning contract, not an author of new facts. The director can
reorder emphasis among existing observable events, not invent consequences.
"""
from __future__ import annotations

from core.context import ContextError
from core.turns import digest

MODES = {'relationship','investigation','politics','daily_life','culture',
         'travel','conflict','aftermath','discovery','quiet',
         'dialogue','battle','revelation','transition'}
STOPS = {'player_decision','natural_pause','encounter_boundary'}


def director_brief(scene, recent_modes, viewer):
    if not isinstance(scene, dict) or not isinstance(scene.get('events'),list) or not scene['events']:
        raise ContextError('No scene evidence')
    ids = [e.get('id') for e in scene['events'] if isinstance(e,dict)]
    if len(ids)!=len(scene['events']) or any(type(x) is not int for x in ids) or len(set(ids))!=len(ids):
        raise ContextError('Invalid event IDs')
    if not isinstance(viewer,str) or not viewer:
        raise ContextError('Missing viewer')
    if not isinstance(recent_modes,list) or any(x not in MODES for x in recent_modes):
        raise ContextError('Invalid recent modes')
    data={'viewer':viewer,'scene_id':scene['id'],'revision':scene['revision'],
          'events':scene['events'],'pacing':scene.get('pacing'),
          'earned_anchors':scene.get('earned_anchors'),
          'earned_motifs':scene.get('earned_motifs'),
          'recent_modes':recent_modes[-5:],
          'available_modes':sorted(MODES),
          'stop_reasons':sorted(STOPS)}
    return {'packet':data,'hash':digest(data)}


def validate_direction(plan, brief):
    if not isinstance(plan,dict) or set(plan)!={'brief_hash','mode','beats','stop_reason'}:
        raise ContextError('Invalid direction fields')
    data=brief['packet']
    if digest(data)!=brief['hash'] or plan['brief_hash']!=brief['hash']:
        raise ContextError('Stale direction context')
    if plan['mode'] not in MODES or plan['stop_reason'] not in STOPS:
        raise ContextError('Unknown mode or stop reason')
    beats=plan['beats']
    if not isinstance(beats,list) or not beats or len(beats)>30:
        raise ContextError('Missing or excessive dramatic beats')
    events={e['id'] for e in data['events']}
    covered=set()
    for b in beats:
        if not isinstance(b,dict) or set(b)!={'event_ids','emphasis'}:
            raise ContextError('Unexpected beat fields')
        refs=b['event_ids']
        if not isinstance(refs,list) or not refs or any(type(i) is not int or i not in events for i in refs):
            raise ContextError('Unobserved or invented event')
        if len(set(refs))!=len(refs):
            raise ContextError('Duplicate event in beat')
        if not isinstance(b['emphasis'],str) or not b['emphasis'].strip() or len(b['emphasis'])>1200:
            raise ContextError('Invalid dramatic emphasis')
        covered.update(refs)
    if covered!=events:
        raise ContextError('Prepared evidence omitted')
    # Repetition is a warning, not a reason to force an unrelated plot twist.
    repeated= len(data['recent_modes'])>=2 and data['recent_modes'][-2:]==[plan['mode']]*2
    return {'plan':plan,'hash':digest(plan),'repetition_warning':repeated,
            'requires_semantic_review':True}
