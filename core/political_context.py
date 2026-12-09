"""Political director context from canonical institutions, not generic kingdoms."""
from core.context import ContextError
from core.turns import digest

MODELS={'hereditary_monarchy','monarchy','kingdom_unspecified','temple_secular',
        'fortress_confederation','clan_confederation','city_league'}
SCOPE='provisional_normalized_simulation_resources_not_census_treasury_or_army_headcount'
ECON={'food','treasury','production','upkeep','military','legitimacy','next_due'}
COUNTS={'monarchies','constituents','councils','governance','depots','livelihoods','affiliations'}
THREAD_FIELDS={'id','hash','title','status','priority','trigger','debt','meaning','escalation','cost','body'}


def political_context(revision,states,threads,expected_thread_ids):
    if type(revision) is not int or revision<0 or not isinstance(states,list) or not states:
        raise ContextError('Invalid political checkpoint')
    if not isinstance(threads,list) or not isinstance(expected_thread_ids,list) or len(set(expected_thread_ids))!=len(expected_thread_ids):
        raise ContextError('Invalid political thread ledger')
    polities={}
    for s in states:
        if not isinstance(s,dict) or set(s)!={'id','name','model','binding_hash','rule','scope','economy','institutions','ruler'}:
            raise ContextError('Incomplete state binding')
        ident=s['id']
        r=s['rule']
        if not isinstance(ident,str) or not ident or ident in polities or not isinstance(r,dict):
            raise ContextError('Duplicate or invalid state')
        if (s['model'] not in MODELS or r.get('source_hash')!=s['binding_hash'] or
            not r.get('source_id') or not r.get('evidence') or
            r.get('value',{}).get('type')!=s['model'] or
            r['value'].get('name')!=s['name']):
            raise ContextError('Stale or incompatible political source')
        if s['scope']!=SCOPE:
            raise ContextError('Economic numbers must be explicitly provisional')
        e=s['economy']; i=s['institutions']
        if not isinstance(e,dict) or set(e)!=ECON or any(type(v) is not int or v<0 for v in e.values()) or e['legitimacy']>100:
            raise ContextError('Invalid economic state')
        if not isinstance(i,dict) or set(i)!=COUNTS or any(type(v) is not int or v<0 for v in i.values()):
            raise ContextError('Invalid institution counts')
        if s['model'] in ('temple_secular','fortress_confederation','clan_confederation','city_league') and (i['monarchies'] or s['ruler'] is not None):
            raise ContextError('Generic crown incompatible with polity')
        # The base SQL faction_tick formula, not a forecast of an uprising.
        pressure={'net_food_per_accounting_tick':e['production']-e['upkeep'],
                  'shortage_if_next_tick_unchanged':max(0,e['upkeep']-e['food']-e['production']),
                  'scope':'conditional_normalized_accounting_not_future_fact'}
        if s['model'] in ('monarchy','hereditary_monarchy','kingdom_unspecified'):
            route='verified_crown_and_local_authority'
        elif s['model']=='temple_secular':
            route='verified_secular_and_temple_authorities'
        else:
            route='verified_constituent_and_local_authority'
        polities[ident]=s|{'conditional_pressure':pressure,'institution_route':route,
            'political_outcome_inferred':False}
    ledger={}
    for t in threads:
        if not isinstance(t,dict) or set(t)!=THREAD_FIELDS or any(not isinstance(v,str) or not v.strip() for v in t.values()):
            raise ContextError('Missing political source body or metadata')
        if t['id'] in ledger or t['status'] not in ('Активна','Спящая','Разрешена'):
            raise ContextError('Invalid political thread state')
        ledger[t['id']]=t
    if set(ledger)!=set(expected_thread_ids):
        raise ContextError('Political thread source coverage incomplete')
    p={'scope':'director_only','revision':revision,'polities':[polities[k] for k in sorted(polities)],
       'threads':[ledger[k] for k in sorted(ledger)],
       'boundary':'Accounting pressure is not a witnessed grievance. Active threads are obligations, sleeping threads are possibilities. Require actual local authority, personal knowledge and causal events before political action.',
       'execution_allowed':False,'canonical_write':False}
    return {'packet':p,'hash':digest(p)}


def summarize_politics(bundle):
    p=bundle['packet']
    if digest(p)!=bundle['hash'] or p.get('scope')!='director_only':
        raise ContextError('Changed political context')
    states=p['polities']; threads=p['threads']
    return {'polities':len(states),'political_models':len({s['model'] for s in states}),
        'crown_holders_resolved':sum(s['ruler'] is not None for s in states),
        'polities_with_constituents':sum(s['institutions']['constituents']>0 for s in states),
        'governance_clocks':sum(s['institutions']['governance'] for s in states),
        'polities_with_civilian_livelihoods':sum(s['institutions']['livelihoods']>0 for s in states),
        'political_thread_sources':len(threads),
        'active_political_threads':sum(t['status']=='Активна' for t in threads),
        'sleeping_political_threads':sum(t['status']=='Спящая' for t in threads),
        'conditional_food_shortfall':sum(s['conditional_pressure']['shortage_if_next_tick_unchanged']>0 for s in states),
        'context_hash':bundle['hash'],'political_outcomes_generated':False,'canonical_write':False}
