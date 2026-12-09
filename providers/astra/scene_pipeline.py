"""A complete, bounded synthetic rehearsal with actual model reading.

The existing TurnRuntime handles narration, semantic review, bounded repair
and local commit. The actor intention is resolved by the synthetic world,
not by the narrator. Real/private canonical input remains disabled.
"""
from pathlib import Path
import re
from core.context import compile_director_context,ContextError
from core.direction import director_brief
from core.threads import thread_brief
from core.continuity import continuity_brief
from core.scene_contract import assemble_scene,verify_performance
from core.synthetic import SyntheticWorld,SyntheticArchive
from core.runtime import TurnRuntime
from core.turns import TurnStore,digest
from providers.astra.reading import fixture_bundle,reading_rehearsal
from providers.astra.narrative import AstraSceneProvider,AstraSceneReviewer
from providers.astra.client import ProviderPending


def build_fixture_contract(context,evidence):
    source=fixture_bundle()['packet']
    payloads=source['sources']
    manifest={'status':'ready','manifest_hash':source['manifest_hash'],
              'sources':[{'id':s['id'],'hash':s['hash'],'rank':s['rank']} for s in payloads]}
    b=context['brief']['packet']
    # The scene identity and revision come from the already prepared world.
    # No extra events are invented in the reading/reduction stages.
    scene={'id':b['scene_id'],'revision':context['revision'],
           'source_manifest':manifest,'events':context['events']}
    bundle=compile_director_context(scene,payloads,source['player_input'])
    h=next(s['hash'] for s in payloads if s['id']=='history')
    threads=thread_brief(manifest['manifest_hash'],manifest['sources'],[
        {'id':'history','hash':h,'title':'Обещание смотрителя','status':'Активна',
         'priority':'Критический','trigger_context':'Прибытие путника к мосту',
         'dramatic_debt':'Предупредить об опасности','emotional_meaning':'Ответственность за обещание',
         'cost_of_ignoring':'Предупреждение потеряет причинный смысл','directly_related':True}],['history'])
    decisions=[{'id':'history','disposition':'payoff_candidate',
        'reason':'Смотритель предупреждает путника, как обещал ранее; решение героя открыто.',
        'event_ids':[1]}]
    continuity=continuity_brief(scene['id'],scene['revision'],b['viewer'],
        scene['events'],[],None,[])
    return assemble_scene(bundle,evidence,context['brief'],context['direction'],threads,decisions,continuity)


class ReadingWorld(SyntheticWorld):
    def __init__(self,path,evidence):
        super().__init__(path)
        self.evidence=evidence
    def prepare(self,t):
        context=super().prepare(t)
        context['scene_contract']=build_fixture_contract(context,self.evidence)
        return context


def check_fixture_contract(context):
    """Reconstruct the synthetic contract before any use or model transmission."""
    contract=context.get('scene_contract')
    if not isinstance(contract,dict):
        raise ContextError('Missing prepared reading contract')
    expected=build_fixture_contract(context,contract['packet']['source_compiler'])
    if contract!=expected:
        raise ContextError('Invalid or changed synthetic scene contract')
    return expected


def fixture_performance(context,draft):
    contract=check_fixture_contract(context)
    b=contract['packet']['continuity']
    # This fixture has no extraordinary witness memory or earned motif.
    # Real performances with such memories require actual model evidence.
    plan={'brief_hash':b['hash'],'entry_pressure':'low','exit_pressure':'rising',
          'presence_beats':[],'motif_beats':[],
          'hook':{'mode':'travel','event_ids':[1],
                  'stake':'Безопасность путника при переходе.',
                  'open_question':'Как путник ответит на предупреждение?',
                  'next_pressure':'Выбор остаётся за самим путником.'}}
    return verify_performance(contract,draft,plan)


class ReadingReviewer(AstraSceneReviewer):
    def review(self,context,draft):
        review=super().review(context,draft)
        if review.get('accepted') is True:
            review['scene_performance']=fixture_performance(context,draft)
        return review


def scene_pipeline(client,root,request,timeout=45):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,60}',request):
        raise ValueError('Invalid pipeline request ID')
    base=Path(root)/'scene-pipeline'
    store=TurnStore(base/'turns.sqlite3')
    ident='pipeline-'+request
    # Reading requests are already durable in the bridge queue. Replay
    # their identical IDs without spending credits again.
    reading=reading_rehearsal(client,'pipeline-'+request,timeout)
    if reading.get('pending'):
        return {'phase':'reading','pending':True,'accepted':False,
                'reading':reading,'canonical_write':False}
    world=ReadingWorld(base/'world.sqlite3',reading['compiler'])
    runtime=TurnRuntime(store,world,AstraSceneProvider(client,timeout),
                        ReadingReviewer(client,timeout),SyntheticArchive(base/'archive.sqlite3'))
    try:
        store.get(ident)
    except KeyError:
        runtime.begin('synthetic-demo',world.revision(),'I approach the bridge',ident)
    result=runtime.run(ident)
    turn=store.get(ident)
    history={h['phase']:h['payload'] for h in turn['history']}
    prepared=history.get('prepared',{}).get('context')
    report={'phase':result['phase'],'pending':result.get('pending',False),
            'accepted':result['phase']=='published','canonical_write':False,
            'independent_review':False,'model_actor_decision':False,
            'source_count':reading['source_count'],'reading_batches':reading['batch_count'],
            'draft_attempts':sum(h['phase']=='draft_received' for h in turn['history']),
            'synthetic_revision':world.revision()}
    if prepared:
        contract=check_fixture_contract(prepared)
        report['contract_hash']=contract['hash']
        report['actor_proposal_validated']=True
        report['thread_decisions']=len(contract['packet']['thread_decisions'])
    if result['phase']=='published':
        report['performance_verified']=True
        report['published_text']=runtime.visible(ident)
    elif result['phase'] in ('failed','rejected'):
        report['failure']=history[result['phase']]
    return report
