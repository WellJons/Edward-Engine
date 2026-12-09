"""Rehearse NPC decisions -> visible scene -> causal off-camera arrival.

This command uses only the invented warehouse fixture, never real canon.
The real bridge is still a shared conversation, not isolated NPC agents.
"""
import json
import re
import sqlite3
from pathlib import Path
from contextlib import closing
from core.context import ContextError
from core.direction import director_brief
from core.npc_episode import verified_fixture,player_packet,schedule,advance
from core.npc_rehearsal import visible_events,VIEWER
from core.runtime import TurnRuntime
from core.synthetic import SyntheticWorld,SyntheticArchive
from core.turns import TurnStore,digest,canonical_json
from providers.astra.narrative import AstraSceneProvider,CRITERIA,draft_structure
from providers.astra.npc_rehearsal import rehearsal
from providers.astra.client import ProviderError


def load_receipt(root,request,expected_hash):
    path=Path(root)/'npc-rehearsal'/'receipts.sqlite3'
    with closing(sqlite3.connect(path)) as db:
        row=db.execute('SELECT hash,state FROM receipts WHERE id=?',(request,)).fetchone()
    if not row:
        raise ContextError('NPC receipt missing')
    state=json.loads(row[1])
    if row[0]!=expected_hash or digest(state)!=row[0]:
        raise ContextError('NPC receipt changed')
    return verified_fixture(state)


class EpisodeWorld(SyntheticWorld):
    def __init__(self,path,state):
        super().__init__(path)
        self.state=verified_fixture(state)
    def prepare(self,t):
        if t['world']!='synthetic-demo' or self.revision()!=t['revision'] or t['player_input']!='Watch the warehouse':
            raise ContextError('Wrong episode checkpoint')
        packet=player_packet(self.state)
        events=packet['visible_events']
        brief=director_brief({'id':t['id'],'revision':t['revision'],'events':events},[],VIEWER)
        plan={'brief_hash':brief['hash'],'mode':'daily_life',
              'beats':[{'event_ids':[e['id']],'emphasis':'Показать наблюдаемое действие без домыслов.'} for e in events],
              'stop_reason':'natural_pause'}
        return {'revision':t['revision'],'player_input':t['player_input'],'events':events,
                'brief':brief,'direction':plan,'npc_state_hash':digest(self.state)}


class EpisodeProvider(AstraSceneProvider):
    def __init__(self,client,state,timeout):
        super().__init__(client,timeout)
        self.state=verified_fixture(state)
    def packet(self,context):
        packet=player_packet(self.state)
        if context['npc_state_hash']!=digest(self.state) or context['events']!=packet['visible_events'] or context['player_input']!='Watch the warehouse':
            raise ProviderError('Episode evidence mismatch')
        return packet
    def submit(self,ident,context):
        p=self.packet(context)
        prompt=('Тест вымышленного склада, не продолжение другой истории. Не вызывай инструменты. '
                'Напиши короткую естественную сцену по наблюдаемым событиям в их порядке. '
                'Не раскрывай мысли, причины решений, чужую память или события вне поля зрения. '
                'Не придумывай реплики с новыми фактами и не принимай решения за путника. '
                'Если курьер ушёл, не утверждай, что он уже прибыл. Ответ только JSON: '
                'text, event_ids (точный список ID наблюдаемых событий), endpoint. \n'+canonical_json(p))
        return self.client.submit(ident,prompt,scope='synthetic')
    def submit_revision(self,ident,context,draft,review):
        p=self.packet(context)
        if review.get('accepted') is not False or review.get('draft_hash')!=digest(draft) or review.get('context_hash')!=digest(context):
            raise ProviderError('Wrong revision evidence')
        prompt=('Исправь вымышленную сцену склада по замечаниям. Не вызывай инструменты. '
                'Не добавляй событий. Ответ только JSON: text, event_ids, endpoint.\n'+
                canonical_json({'fixture':p,'draft':draft,'checks':review['checks']}))
        return self.client.submit(ident,prompt,scope='synthetic')


class EpisodeReviewer:
    synthetic_only=True
    independent=False
    def __init__(self,provider):
        self.provider=provider
    def review(self,context,draft):
        packet=self.provider.packet(context)
        dh,ch=digest(draft),digest(context)
        base={'draft_hash':dh,'context_hash':ch}
        if not draft_structure(context,draft):
            return base|{'accepted':False,'reason':'Invalid scene structure'}
        ident='npc-review-'+digest(['episode-v1',ch,dh])[:48]
        prompt=('Проверь вымышленную сцену склада только по данному пакету. Не вызывай инструменты. '
                'agency: нет решений за путника; knowledge: нет чужих мыслей или скрытых событий; '
                'causality: все события подтверждены, отправка не равна прибытию, не добавлены '
                'новые факты; voice: естественность; continuity: все видимые события в порядке; '
                'endpoint: конец не требует выдуманного действия путника. '
                'Ответ только JSON с draft_hash (копия) и checks (объект с ключами agency, '
                'knowledge, causality, voice, continuity, endpoint, каждый содержит pass (boolean) '
                'и evidence (конкретное обоснование)).\n'+canonical_json({
                    'fixture':packet,'draft':draft,'draft_hash':dh}))
        client=self.provider.client
        client.submit(ident,prompt,scope='synthetic')
        result=client.json_result(ident,timeout=self.provider.timeout)
        checks=result.get('checks')
        if set(result)!={'draft_hash','checks'} or result.get('draft_hash')!=dh or not isinstance(checks,dict) or set(checks)!=set(CRITERIA):
            return base|{'accepted':False,'reason':'Invalid review envelope'}
        if any(not isinstance(c,dict) or set(c)!={'pass','evidence'} or type(c['pass']) is not bool
               or not isinstance(c['evidence'],str) or not c['evidence'].strip() for c in checks.values()):
            return base|{'accepted':False,'reason':'Invalid review evidence'}
        accepted=all(c['pass'] for c in checks.values())
        return base|{'accepted':accepted,'repairable':not accepted,'checks':checks,
                     'reason':'' if accepted else 'Semantic review rejected'}


def episode(client,root,request,timeout=45):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,60}',request):
        raise ValueError('Invalid episode request ID')
    # Stable, separate IDs prevent collision with other acceptance runs.
    npc_id='episode-'+digest(request)[:40]
    report=rehearsal(client,root,npc_id,timeout)
    if not report['accepted']:
        return {'request':request,'phase':'npc_decisions','accepted':False,
                'pending':report['pending'],'npc':report,'canonical_write':False}
    state=load_receipt(root,npc_id,report['state_hash'])
    base=Path(root)/'npc-episodes'/request
    base.mkdir(parents=True,exist_ok=True)
    visible=visible_events(state,VIEWER)
    out={'request':request,'canonical_write':False,'independent_review':False,
         'npc_choices':[d['choice'] for d in state['decisions']],
         'npc_state_hash':digest(state),'visible_events':visible}
    if visible:
        store=TurnStore(base/'turns.sqlite3')
        world=EpisodeWorld(base/'world.sqlite3',state)
        provider=EpisodeProvider(client,state,timeout)
        runtime=TurnRuntime(store,world,provider,EpisodeReviewer(provider),SyntheticArchive(base/'archive.sqlite3'))
        ident='episode-'+digest(request)[:48]
        try:
            store.get(ident)
        except KeyError:
            runtime.begin('synthetic-demo',world.revision(),'Watch the warehouse',ident)
        result=runtime.run(ident)
        out.update(phase=result['phase'],pending=result.get('pending',False),
                   accepted=result['phase']=='published')
        if not out['accepted']:
            if result['phase'] in ('failed','rejected'):
                out['failure']=store.get(ident)['history'][-1]['payload']
            return out
        out['published_text']=runtime.visible(ident)
    else:
        # A lack of visible action is not permission to invent a scene.
        out.update(phase='no_visible_events',pending=False,accepted=True,published_text=None)
    # Explicit technical time advance in the test only, never actual player time.
    before=schedule(state)
    after=advance(before,5)
    receipt={'before_hash':digest(before),'after_hash':digest(after),
             'checkpoint':after,'scene_text_hash':digest(out['published_text'])}
    with closing(sqlite3.connect(base/'episode.sqlite3')) as db,db:
        db.execute('CREATE TABLE IF NOT EXISTS continuation (id INTEGER PRIMARY KEY, receipt TEXT NOT NULL)')
        db.execute('BEGIN IMMEDIATE')
        existing=db.execute('SELECT receipt FROM continuation WHERE id=1').fetchone()
        encoded=canonical_json(receipt)
        if existing and existing[0]!=encoded:
            raise ContextError('Episode continuation conflict')
        if not existing:
            db.execute('INSERT INTO continuation VALUES (1,?)',(encoded,))
    out.update(technical_minutes=5,continuation_hash=receipt['after_hash'],
               clinic_delivered=after['state']['clinic_delivered'],
               hidden_new_events=len(after['state']['events'])-len(state['events']),
               new_player_visible_events=visible_events(after['state'],VIEWER)[len(visible):])
    return out
