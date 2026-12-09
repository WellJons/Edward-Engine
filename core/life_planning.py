"""Long-term personal projects use existing engine scheduling, not stat boosts.

A proposal binds exact personal evidence to the amount of effort, costs
and the scope of the intended result. It never proves a future outcome.
"""
from core.context import ContextError
from core.canon_opportunities import compile_candidate
from core.turns import digest


def prepare_project(brief,spec):
    if not isinstance(spec,dict) or set(spec)!={'opportunity','kind','priority','effort','cost_per_work'}:
        raise ContextError('Invalid long-term project specification')
    candidate=compile_candidate(brief,spec['opportunity'])
    if spec['opportunity']['kind']!='prepare' or spec['kind'] not in ('study','craft'):
        # Care requires an additional verified beneficiary/relationship.
        raise ContextError('Only individual study or craft preparation supported')
    for key,lo,hi in [('priority',0,100),('effort',1,10000),('cost_per_work',0,10000)]:
        if type(spec[key]) is not int or not lo<=spec[key]<=hi:
            raise ContextError('Invalid project '+key)
    p={'scope':'director_only','candidate':candidate,'kind':spec['kind'],
       'priority':spec['priority'],'effort':spec['effort'],'cost_per_work':spec['cost_per_work'],
       'boundary':'Completion records work, not automatic mastery or discovery.'}
    return {'packet':p,'hash':digest(p),'requires_trusted_review':True,
            'executed':False,'canonical_write_allowed':False}


def approved_project(brief,prepared,review):
    if not isinstance(prepared,dict) or not isinstance(prepared.get('packet'),dict) or digest(prepared['packet'])!=prepared.get('hash'):
        raise ContextError('Changed project')
    p=prepared['packet']
    if not isinstance(review,dict) or set(review)!={'project_hash','accepted','rationale'} or review['project_hash']!=prepared['hash'] or review['accepted'] is not True:
        raise ContextError('Trusted director attestation required')
    if not isinstance(review['rationale'],str) or not 30<=len(review['rationale'].strip())<=2000:
        raise ContextError('Specific review rationale required')
    spec={'opportunity':p['candidate']['candidate']['spec'],
          **{k:p[k] for k in ('kind','priority','effort','cost_per_work')}}
    if prepare_project(brief,spec)!=prepared:
        raise ContextError('Stale project evidence')
    # Stable identity across revisions; repeated identical project must not
    # restart a completed or abandoned project simply because time passed.
    op=spec['opportunity']
    ident=digest({'actor':op['actor'],'kind':spec['kind'],'goal':op['title'],
                  'anchors':p['candidate']['candidate']['evidence']})[:40]
    return {'id':'life-'+ident,'actor':op['actor'],'goal':op['title'],
            'kind':spec['kind'],'priority':spec['priority'],'effort':spec['effort'],
            'cost_per_work':spec['cost_per_work'],'evidence':p['candidate']['candidate']['evidence'],
            'review_hash':digest(review),'boundary':op['boundary']}
