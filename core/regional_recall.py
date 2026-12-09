"""Reconstruct off-camera starting points without inventing current presence.

A regional recall is historical evidence for a director's later gap
reconstruction. Sharing a region is not proof of a meeting, a party, or
a communication channel. No actor is moved or scheduled here.
"""
from core.context import ContextError
from core.turns import digest

FIELDS={'actor','card_id','card_hash','card_location','card_date',
        'runtime_location','region','activation_hash','profile_card_hash','profile_location',
        'scene_id','scene_hash','verified_scene_hash','goal','boundary','concern'}


def build_recall(revision,rows):
    if type(revision) is not int or revision<0 or not isinstance(rows,list):
        raise ContextError('Invalid regional recall checkpoint')
    actors={}
    for row in rows:
        if not isinstance(row,dict) or set(row)!=FIELDS:
            raise ContextError('Incomplete regional source row')
        for k in ('actor','card_id','card_hash','card_location','card_date','runtime_location',
                  'goal','boundary','concern'):
            if not isinstance(row[k],str) or not row[k].strip():
                raise ContextError('Missing regional recall field: '+k)
        if 'unconfirmed' not in row['runtime_location'] or row['actor'] in actors:
            raise ContextError('Duplicate or already located actor')
        prof=row['profile_card_hash']
        if row['activation_hash'] is not None and row['activation_hash']!=prof:
            raise ContextError('Missing or changed activated regional profile')
        if prof is not None:
            if prof!=row['activation_hash'] or prof!=row['card_hash'] or row['profile_location']!=row['card_location'] or not isinstance(row['region'],str) or not row['region'].strip():
                raise ContextError('Regional profile changed')
        elif any(row[k] is not None for k in ('profile_location','region','scene_id','scene_hash','verified_scene_hash')):
            raise ContextError('Unbound regional profile fields')
        if row['scene_id'] is not None:
            if not isinstance(row['scene_id'],str) or not row['scene_id'] or not row['scene_hash'] or row['scene_hash']!=row['verified_scene_hash']:
                raise ContextError('Historical scene snapshot missing or changed')
        elif row['scene_hash'] is not None or row['verified_scene_hash'] is not None:
            raise ContextError('Unbound scene hash')
        actors[row['actor']]={'actor':row['actor'],
            'card':{'id':row['card_id'],'hash':row['card_hash'],'last_location':row['card_location'],'last_date':row['card_date']},
            'region_anchor':row['region'],
            'historical_scene':{'id':row['scene_id'],'hash':row['scene_hash']} if row['scene_id'] else None,
            'goal':row['goal'],'boundary':row['boundary'],'concern':row['concern'],
            'current_presence_confirmed':False,'runtime_location':row['runtime_location']}
    groups={}
    for actor,p in sorted(actors.items()):
        if p['region_anchor'] is not None:
            groups.setdefault(p['region_anchor'],[]).append(actor)
    packet={'scope':'director_only','revision':revision,'actors':[actors[k] for k in sorted(actors)],
            'historical_regions':[{'region':k,'actors':v,'co_presence_proven':False} for k,v in sorted(groups.items())],
            'boundary':'Historical anchors are not current locations. Reconstruct gaps through reviewed causal actions, elapsed time and explicit movement. Do not expose private goals as player knowledge.',
            'execution_allowed':False,'canonical_write':False}
    return {'packet':packet,'hash':digest(packet)}


def summarize_recall(bundle):
    p=bundle['packet']
    if digest(p)!=bundle['hash'] or p.get('scope')!='director_only':
        raise ContextError('Changed regional recall')
    rows=p['actors']
    return {'unlocated_npcs':len(rows),'card_anchors':len(rows),
            'region_anchors':sum(a['region_anchor'] is not None for a in rows),
            'historical_scene_links':sum(a['historical_scene'] is not None for a in rows),
            'card_only':sum(a['region_anchor'] is None for a in rows),
            'historical_region_groups':len(p['historical_regions']),
            'recall_hash':bundle['hash'],'current_presence_inferred':False,
            'canonical_write':False}
