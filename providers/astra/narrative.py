"""Live Astra requests on a strictly synthetic rehearsal, not private canon.

The reviewer is a second role prompt in the SAME plugin conversation.
It is a useful diagnostic but not a proven independent semantic reviewer.
"""
from __future__ import annotations

from core.turns import canonical_json, digest
from providers.astra.client import ProviderError

CRITERIA = ('agency','knowledge','causality','voice','continuity','endpoint')
FIXTURE_INPUT = 'I approach the bridge'


def public_fixture(context):
    # Fail closed: this adapter is only for the hard-coded bridge rehearsal.
    # No raw user text, private agent packet, or actual canonical sources.
    if context.get('player_input') != FIXTURE_INPUT:
        raise ProviderError('Only the built-in synthetic scenario is allowed')
    events=context.get('events')
    if events != [{'id':1,'actor':'keeper','report':'The keeper warns that the bridge is damaged.'}]:
        raise ProviderError('Unexpected synthetic evidence')
    return {
        'player_action':'Путник подошёл к мосту.',
        'visible_events':[{'id':1,'report':'Смотритель предупреждает путника, что мост повреждён.'}],
        'perspective':'Третье лицо, только наблюдаемое путником.',
        'endpoint':'Смотритель ждёт решения путника.',
        'constraints':['Не решай, что делает или говорит путник после предупреждения.',
                       'Не добавляй новые факты, персонажей, последствия или маршруты.',
                       'Не раскрывай мысли смотрителя. Допустима небольшая пластика речи.',
                       'Остановись на предупреждении и ожидании ответа.']
    }


def draft_structure(context,draft):
    if not isinstance(draft,dict) or set(draft)!={'text','event_ids','endpoint'}:
        return False
    if not isinstance(draft['text'],str) or not 30<=len(draft['text'].strip())<=2400:
        return False
    if not isinstance(draft['endpoint'],str) or not 10<=len(draft['endpoint'].strip())<=500:
        return False
    ids=draft['event_ids']
    return isinstance(ids,list) and all(type(i) is int for i in ids) and ids==[e['id'] for e in context['events']]


class AstraSceneProvider:
    synthetic_only=True
    def __init__(self,client,timeout=200):
        self.client=client
        self.timeout=timeout

    def submit(self,ident,context):
        packet=public_fixture(context)
        prompt=('Это отдельный вымышленный тест движка, не продолжение других чатов. '
                'Не вызывай инструменты, не создавай файлы, не выполняй команды. '
                'Напиши короткую живую сцену на русском по данным ниже. '
                'Ответ только JSON-объект с полями text (сама сцена), event_ids (массив [1]), '
                'endpoint (точная последняя наблюдаемая секунда на русском). '
                'Не добавляй других полей.\n'+canonical_json(packet))
        return self.client.submit(ident,prompt,scope='synthetic')

    def receive(self,ident):
        return self.client.json_result(ident,timeout=self.timeout)


class AstraSceneReviewer:
    synthetic_only=True
    independent=False
    def __init__(self,client,timeout=200):
        self.client=client
        self.timeout=timeout

    def review(self,context,draft):
        ch,dh=digest(context),digest(draft)
        base={'context_hash':ch,'draft_hash':dh,'review_scope':'synthetic_shared_conversation'}
        packet=public_fixture(context)
        if not draft_structure(context,draft):
            return base|{'accepted':False,'reason':'Draft structure rejected'}
        review_id='review-'+digest({'context':ch,'draft':dh})[:48]
        prompt=('Отдельное задание проверки вымышленной сцены. Не вызывай инструменты. '
                'Проверь только приложенные данные, не продолжай сюжет и не переписывай его. '
                'Проверки: agency — нет нового добровольного решения героя; '
                'knowledge — нет недоступного знания или чужих мыслей; '
                'causality — нет новых событий или последствий; voice — естественность речи; '
                'continuity — соответствует исходному действию и всем событиям; '
                'endpoint — остановка до решения героя. '
                'Ответ только JSON с полями draft_hash (копия предоставленного хеша), checks '
                '(объект с шестью указанными ключами, каждый содержит pass: boolean, evidence: '
                'непустая строка с конкретным обоснованием). При нарушении ставь false. '
                'Не считай черновик достоверным только потому, что его написал другой агент. '
                '\n'+canonical_json({'fixture':packet,'draft':draft,'draft_hash':dh}))
        self.client.submit(review_id,prompt,scope='synthetic')
        result=self.client.json_result(review_id,timeout=self.timeout)
        checks=result.get('checks')
        if set(result)!={'draft_hash','checks'} or result.get('draft_hash')!=dh or not isinstance(checks,dict) or set(checks)!=set(CRITERIA):
            return base|{'accepted':False,'reason':'Invalid review envelope'}
        for check in checks.values():
            if not isinstance(check,dict) or set(check)!={'pass','evidence'} or type(check['pass']) is not bool or not isinstance(check['evidence'],str) or not check['evidence'].strip():
                return base|{'accepted':False,'reason':'Invalid review evidence'}
        accepted=all(c['pass'] for c in checks.values())
        return base|{'accepted':accepted,'checks':checks,'reason':'' if accepted else 'Semantic review rejected'}
