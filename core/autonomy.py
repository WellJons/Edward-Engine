"""Read the authoritative agenda ranking; don't manufacture actions or outcomes."""
from core.context import ContextError
from core.turns import digest


def agenda_brief(actor, revision, candidates):
    if not isinstance(actor,str) or not actor.strip() or type(revision) is not int or revision<0:
        raise ContextError('Invalid agenda identity')
    if not isinstance(candidates,list) or not candidates:
        raise ContextError('Missing agenda ranking')
    waits=0
    for c in candidates:
        if not isinstance(c,dict) or not {'opportunity','title','action','score','blocked','source_event'}<=set(c):
            raise ContextError('Incomplete ranked option')
        if type(c['score']) is not int or c['action'] not in ('wait','plan','maintain','abandon','refuse'):
            raise ContextError('Invalid option')
        if c['action']=='wait':
            waits+=1
            if c['opportunity'] is not None or c['source_event'] is not None or c['blocked'] is not None or c['score']!=0:
                raise ContextError('Invalid wait option')
        elif not isinstance(c['opportunity'],str) or not c['opportunity'] or type(c['source_event']) is not int or c['source_event']<1:
            raise ContextError('Missing observed source')
    if waits!=1:
        raise ContextError('Exactly one wait option required')
    packet={'scope':'director_only','actor':actor,'revision':revision,'options':candidates}
    return {'packet':packet,'hash':digest(packet)}


def summarize_agenda(brief):
    """Report what SQL considers possible, not a second decision algorithm."""
    p=brief['packet']
    if p.get('scope')!='director_only' or digest(p)!=brief['hash']:
        raise ContextError('Stale agenda packet')
    options=p['options']
    return {'eligible':sum(c['blocked'] is None and c['action']!='wait' for c in options),
            'blocked':sum(c['blocked'] is not None for c in options),
            'positive_options':sum(c['blocked'] is None and c['score']>0 for c in options),
            'wait_available':True,'executed':False}


def verify_tick(before,after,requested_minutes,tick):
    if type(requested_minutes) is not int or not 0<=requested_minutes<=43200:
        raise ContextError('Invalid in-story duration')
    if any(type(s.get(k)) is not int for s in (before,after) for k in ('minute','revision')):
        raise ContextError('Invalid world state')
    elapsed=after['minute']-before['minute']
    if not 0<=elapsed<=requested_minutes or after['revision']<before['revision']:
        raise ContextError('Unexpected scheduler movement')
    if tick.get('minute')!=after['minute'] or tick.get('revision')!=after['revision']:
        raise ContextError('Scheduler receipt mismatch')
    if elapsed<requested_minutes and not tick.get('stop_reason'):
        raise ContextError('Unexplained scheduler stop')
    return {'elapsed_minutes':elapsed,'stop_reason':tick.get('stop_reason'),
            'revision_delta':after['revision']-before['revision']}


def observed_task(spec, perceived_event, actor, known_motives):
    """Compile a trusted director's proposed task from a personal observation.

    Does not prove semantic relevance, authorize execution, or score motives.
    Risk/benefit calibration comes from the reviewed director, not this helper.
    """
    required={'actor','source_event','excerpt','title','benefits','burden','risk'}
    if not isinstance(spec,dict) or set(spec)!=required or spec['actor']!=actor:
        raise ContextError('Invalid observed task')
    if type(spec['source_event']) is not int or spec['source_event']<1 or perceived_event.get('id')!=spec['source_event']:
        raise ContextError('Task source not observed')
    report=perceived_event.get('payload',{}).get('report')
    excerpt=spec['excerpt']
    if not isinstance(report,str) or not isinstance(excerpt,str) or len(excerpt.strip())<12 or excerpt not in report:
        raise ContextError('Task evidence not found in personal observation')
    title=spec['title']
    if not isinstance(title,str) or not 1<=len(title.strip())<=200:
        raise ContextError('Invalid task title')
    if type(spec['risk']) is not int or not 0<=spec['risk']<=100:
        raise ContextError('Invalid risk calibration')
    if spec['risk'] and 'safety' not in known_motives:
        raise ContextError('Safety motive not calibrated')
    for key in ('benefits','burden'):
        vec=spec[key]
        if not isinstance(vec,dict) or any(k not in known_motives or type(v) is not int or not 0<=v<=100 for k,v in vec.items()):
            raise ContextError('Uncalibrated motive vector')
    if not spec['benefits'] and not spec['burden']:
        raise ContextError('No motive calibration')
    return {'spec':spec,'hash':digest(spec),'requires_semantic_review':True}
