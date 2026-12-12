"""Director-only emotional continuity, separate from actor knowledge.

Presence memories are qualitative dramatic obligations, not facts an NPC
knows, mandatory worship, or automatic changes to psychological statistics.
"""
from __future__ import annotations

from core.context import ContextError
from core.turns import digest

PRESSURES={'low','rising','high','peak','echo'}
PRESSURE_RELEASE={'high','peak','echo'}
HOOKS={'relationship','investigation','politics','daily_life','culture',
       'travel','conflict','aftermath','discovery','quiet',
       'dialogue','battle','revelation','transition'}


def text(value,name,minimum=1,maximum=4000):
    if not isinstance(value,str) or not minimum<=len(value.strip())<=maximum:
        raise ContextError('Invalid '+name)
    return value


def continuity_brief(scene_id,revision,viewer,events,witnesses,previous_pressure,motifs):
    text(scene_id,'scene ID')
    text(viewer,'viewer')
    if type(revision) is not int or revision<0:
        raise ContextError('Invalid revision')
    if previous_pressure is not None and previous_pressure not in PRESSURES:
        raise ContextError('Invalid previous pressure')
    if not isinstance(events,list) or not events:
        raise ContextError('No viewer-visible events')
    ids=[e.get('id') for e in events if isinstance(e,dict)]
    if len(ids)!=len(events) or any(type(i) is not int or i<1 for i in ids) or len(set(ids))!=len(ids):
        raise ContextError('Invalid scene events')
    if not isinstance(witnesses,list):
        raise ContextError('Explicit witness list required')
    actors=set()
    for w in witnesses:
        if not isinstance(w,dict) or set(w)!={'actor','known_events','presence_memory','emotional_state','personal_scenes'}:
            raise ContextError('Invalid witness packet')
        actor=text(w['actor'],'witness')
        if actor==viewer or actor in actors:
            raise ContextError('Duplicate witness or player')
        actors.add(actor)
        known=w['known_events']
        if not isinstance(known,list) or not known or any(type(i) is not int or i not in ids for i in known) or len(set(known))!=len(known):
            raise ContextError('Witness has no confirmed scene observation')
        mem=w['presence_memory']
        if not isinstance(mem,list) or any(not isinstance(m,dict) or m.get('actor')!=actor for m in mem):
            raise ContextError('Wrong witness memory')
        for m in mem:
            for field in ('source_id','phenomenon','channel','lasting_change','visible_cue','boundary'):
                text(m.get(field),'presence '+field)
        if not isinstance(w['emotional_state'],dict) or not isinstance(w['personal_scenes'],list):
            raise ContextError('Missing personal continuity')
    if not isinstance(motifs,list):
        raise ContextError('Motif ledger required')
    m_ids=set()
    for m in motifs:
        if not isinstance(m,dict) or m.get('payoff_event') not in ids:
            raise ContextError('UnEarned motif')
        mid=text(m.get('id'),'motif ID')
        if mid in m_ids:
            raise ContextError('Duplicate motif')
        m_ids.add(mid)
    packet={'scope':'director_only','scene':scene_id,'revision':revision,'viewer':viewer,
            'events':events,'witnesses':witnesses,'previous_pressure':previous_pressure,'earned_motifs':motifs}
    return {'packet':packet,'hash':digest(packet)}


def validate_continuity(plan,brief,prose):
    """Validate visible performance evidence and prepare SQL compiler fields.

    A syntactically valid excerpt or reason is not proof of good writing.
    """
    packet=brief['packet']
    if packet.get('scope')!='director_only' or digest(packet)!=brief['hash']:
        raise ContextError('Changed continuity brief')
    required={'brief_hash','entry_pressure','exit_pressure','presence_beats','motif_beats','hook'}
    if not isinstance(plan,dict) or not required<=set(plan) or set(plan)-required-{'earned_release'} or plan['brief_hash']!=brief['hash']:
        raise ContextError('Wrong continuity plan')
    text(prose,'draft',1,120000)
    entry,exit=plan['entry_pressure'],plan['exit_pressure']
    if entry not in PRESSURES or exit not in PRESSURES:
        raise ContextError('Invalid pressure')
    if packet['previous_pressure'] is not None and entry!=packet['previous_pressure']:
        raise ContextError('Previous scene pressure mismatch')
    def excerpt(item):
        q=text(item.get('excerpt'),'draft excerpt',12,1000)
        if q not in prose:
            raise ContextError('Evidence not in actual draft')
        return q
    def indexed(items,name):
        if not isinstance(items,list):
            raise ContextError('Missing '+name)
        out={}
        for x in items:
            if not isinstance(x,dict):
                raise ContextError('Invalid '+name)
            k=text(x.get('id' if name=='motif' else 'actor'),name+' ID')
            if k in out:
                raise ContextError('Duplicate '+name)
            out[k]=x
        return out
    witnesses={w['actor']:w for w in packet['witnesses'] if w['presence_memory']}
    beats=indexed(plan['presence_beats'],'presence')
    if set(beats)!=set(witnesses):
        raise ContextError('Persistent witness memory omitted or invented')
    quotes=set()
    presence=[]
    for actor,b in beats.items():
        if set(b)!={'actor','excerpt','lasting_change','knowledge_boundary','known_events'}:
            raise ContextError('Invalid witness evidence')
        q=excerpt(b)
        if q in quotes:
            raise ContextError('Generic reused witness reaction')
        quotes.add(q)
        text(b['lasting_change'],'lasting change',25)
        text(b['knowledge_boundary'],'knowledge boundary',15)
        known=b['known_events']
        if not isinstance(known,list) or not known or any(type(x) is not int or x not in witnesses[actor]['known_events'] for x in known):
            raise ContextError('Witness reaction uses unavailable events')
        presence.append({k:b[k] for k in ('actor','excerpt','lasting_change','knowledge_boundary')})
    earned={m['id']:m for m in packet['earned_motifs']}
    motif_beats=indexed(plan['motif_beats'],'motif')
    if set(motif_beats)!=set(earned):
        raise ContextError('Earned motif omitted or invented')
    for mid,b in motif_beats.items():
        if set(b)!={'id','excerpt','new_meaning','payoff_event'} or b['payoff_event']!=earned[mid]['payoff_event']:
            raise ContextError('Invalid motif payoff')
        excerpt(b)
        text(b['new_meaning'],'motif meaning',25)
    hook=plan['hook']
    if not isinstance(hook,dict) or set(hook)!={'mode','event_ids','stake','open_question','next_pressure'}:
        raise ContextError('Missing causal hook')
    if hook['mode'] not in HOOKS:
        raise ContextError('Unknown hook mode')
    refs=hook['event_ids']
    ids={e['id'] for e in packet['events']}
    if not isinstance(refs,list) or not refs or any(type(i) is not int or i not in ids for i in refs):
        raise ContextError('Hook not grounded in scene events')
    for k in ('stake','open_question','next_pressure'):
        text(hook[k],k,15)
    out={'entry_pressure':entry,'exit_pressure':exit,'presence_beats':presence}
    release=plan.get('earned_release')
    if entry in PRESSURE_RELEASE and exit in ('low','rising'):
        if not isinstance(release,dict) or set(release)!={'excerpt','cause','remaining_consequence'}:
            raise ContextError('Unearned pressure drop')
        excerpt(release)
        text(release['cause'],'release cause',30)
        text(release['remaining_consequence'],'remaining consequence',25)
        out['earned_release']=release
    elif release is not None:
        raise ContextError('Unexpected release evidence')
    return {'performance_fields':out,'motifs':sorted(earned),
            'draft_hash':digest(prose),'brief_hash':brief['hash'],
            'requires_semantic_review':True}
