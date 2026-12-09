"""Creative director rehearsal on an invented scene, never the real canon.

Astra is a single director, not a set of isolated agents. It proposes
source-pinned possibilities; a second prompt evaluates them, not executes.
"""
import re
from core.canon_opportunities import opportunity_brief
from core.director_intake import matrix,compile_direction_proposals
from core.context import ContextError
from core.turns import digest,canonical_json
from providers.astra.client import ProviderPending


def fixture():
    # Entirely invented town and actors; no real user input accepted.
    actors=[
        ('warden','Хочет сохранить безопасный доступ к залу.',
         'Боится давки и потери доверия жителей.',
         'Не объявляет запрет без оснований.',
         'Говорит коротко и предметно.',
         'Зал открыт, но порядок его использования на вечер не согласован.',
         {'duty':'Обещал обсудить порядок доступа, а не закрывать зал.'},
         ['duty','safety']),
        ('singer','Хочет дать людям возможность вспомнить погибших.',
         'Боится, что память о погибших станет пустой церемонией.',
         'Не заставляет людей участвовать в песне.',
         'Выбирает точные слова, не терпит показной скорби.',
         'Обещала предложить поминальную песню, но время выступления не согласовано.',
         {'promise':'Обещала предложить песню, а не выступить без согласования.'},
         ['connection','freedom','duty'])
    ]
    participants=[]
    for a,goal,fear,boundary,voice,concern,memory,motives in actors:
        g={'source_id':'fixture-'+a,'source_hash':digest([a,concern,memory]),
           'concern':concern,'memory':memory,'speech_mode':'spoken'}
        participants.append({'actor':a,'brief':opportunity_brief(a,0,g,[],motives),
            'goal':goal,'fear':fear,'boundary':boundary,'voice':voice,'location':'hall'})
    cp={'scene_id':'fictional-hall','scene_number':1,'revision':0,'minute':0,
        'status':'await_player','endpoint':'Путник слушает разговор у открытого зала; его ответ ещё не прозвучал.',
        'source_hash':digest('fictional-hall-endpoint')}
    threads=[{'id':'memory-debt','hash':digest('fictional-memory-debt'),
        'debt':'Обещанная песня должна получить собственный смысл, если возможность выступить появится.',
        'trigger':'Согласованное выступление и присутствие слушателей; пока не подтверждены.',
        'priority':'active'}]
    return matrix(cp,'traveller',participants,threads),{'hall-slot':{'zone':'hall','capacity':1}}


CHECKS=('knowledge','agency','motives','causality','thread_debt','tension')


def rehearsal(client,request,timeout=45):
    if not isinstance(request,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,60}',request):
        raise ValueError('Invalid director rehearsal ID')
    brief,resources=fixture()
    context={'matrix':brief,'resources':resources}
    prompt=('Отдельный вымышленный тест единого режиссёра. Не вызывай инструменты. '
            'Составь возможные самостоятельные подготовительные действия NPC. Не пиши сцену '
            'и не объявляй их исполненными. Не выбирай за путника. У каждого NPC собственная '
            'перспектива: используй только его память, concern и claims для его предложений. '
            'Не заставляй их конфликтовать, если нет причины. Отметь открытый драматический долг, '
            'не объявляй песню исполненной. Можно отложить действие. '
            'Верни только JSON: matrix_hash (копия), actors (для каждого actor, disposition propose/defer, '
            'reason минимум 25 символов, rule_ids), threads (для каждого id, hash, disposition '
            'consider/defer, reason минимум 25 символов, rule_ids), tensions (rules: два ID '
            'предложений разных NPC, reason минимум 30 символов), rules (массив). '
            'Каждое правило: id (латиница, уникальный), actor, kind prepare/observe, title, '
            'anchors (type memory/concern/claim, key, excerpt точная непрерывная цитата от 12 символов, '
            'source_id и source_hash точные копии из соответствующего пакета), benefits и burden '
            '(объекты только с доступными ключами motives и целыми 0..100), risk (0..100, '
            'ненулевой только при safety), boundary (не менее 20 символов), review_rationale '
            '(предварительное обоснование, не разрешение исполнения, от 30 символов), '
            'work (duration целое 1..1440, output, resource null или объект id,units,wait_cost,max_wait; '
            'followup null или объект id,title,benefits,burden,duration,output). '
            'Не изобретай ресурсы, должности, разрешения, факты, фактическое выступление или новые знания. '
            'Если нужны anchors concern, key всегда current. Если предлагаешь работу, '
            'она должна ограничиваться подготовкой или наблюдением, не гарантировать результат.\n'+canonical_json(context))
    ident='director-'+digest(['director-v1',request,brief['hash']])[:48]
    try:
        client.submit(ident,prompt,scope='synthetic')
        response=client.json_result(ident,timeout=timeout)
        compiled=compile_direction_proposals(brief,response,resources)
        dh=compiled['hash']
        review_prompt=('Проверка вымышленного режиссёрского плана. Не вызывай инструменты. '
            'План является предложением, не фактом и не командой. Попытайся его забраковать. '
            'knowledge: доступность каждого основания именно этому NPC; agency: нет действий за путника; '
            'motives: конкретные собственные мотивы, а не удобство героя; causality: реально возможна '
            'подготовка, не гарантирован результат и не придуманы обстоятельства; thread_debt: '
            'песня не считается прозвучавшей; tension: конфликт интересов причинно обоснован, '
            'не навязан. Ответ только JSON compiled_hash (копия) и checks (объект со всеми '
            'шестью ключами knowledge,agency,motives,causality,thread_debt,tension; '
            'для каждого pass boolean, evidence конкретное обоснование).\n'+canonical_json({
                'context':context,'proposal':response,'compiled_hash':dh}))
        review_id='director-review-'+digest(['director-review-v1',request,dh])[:48]
        client.submit(review_id,review_prompt,scope='synthetic')
        review=client.json_result(review_id,timeout=timeout)
    except ProviderPending:
        return {'request':request,'pending':True,'accepted':False,'canonical_write':False}
    except ContextError as exc:
        return {'request':request,'pending':False,'accepted':False,'reason':str(exc),
                'canonical_write':False,'execution_allowed':False}
    checks=review.get('checks')
    valid=set(review)=={'compiled_hash','checks'} and review.get('compiled_hash')==dh and isinstance(checks,dict) and set(checks)==set(CHECKS)
    if valid:
        valid=all(isinstance(c,dict) and set(c)=={'pass','evidence'} and type(c['pass']) is bool
                  and isinstance(c['evidence'],str) and bool(c['evidence'].strip()) for c in checks.values())
    if not valid:
        return {'request':request,'pending':False,'accepted':False,'reason':'Invalid director review',
                'canonical_write':False,'execution_allowed':False}
    p=compiled['packet']
    count=len(response['rules'])
    accepted=all(c['pass'] for c in checks.values()) and count>0
    return {'request':request,'pending':False,'accepted':accepted,'canonical_write':False,
        'execution_allowed':False,'independent_review':False,'matrix_hash':brief['hash'],
        'compiled_hash':dh,'actor_count':len(response['actors']),'thread_count':len(response['threads']),
        'candidate_count':count,'potential_tensions':len(p['potential_tensions']),
        'resource_conflicts':len(p['compiled']['plan']['potential_contention']) if p['compiled'] else 0,
        'checks':checks,'synthetic_proposals':response}
