"""Probe cross-request recall with a fictitious canary, never a real secret.

A positive match proves recall across the tested requests. A negative result
is inconclusive, and never enables private NPC/canonical scope.
"""
import re
import secrets
from pathlib import Path
from core.turns import digest,canonical_json
from providers.astra.client import ProviderPending,ProviderError


def probe_context(client,root,request,timeout=45):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,60}',request):
        raise ValueError('Invalid probe ID')
    base=Path(root)/'isolation-probes'
    base.mkdir(parents=True,exist_ok=True)
    file=base/(request+'.txt')
    try:
        with file.open('x',encoding='ascii') as f:
            f.write('EDTEST-'+secrets.token_hex(16))
    except FileExistsError:
        pass
    marker=file.read_text(encoding='ascii')
    if not re.fullmatch(r'EDTEST-[0-9a-f]{32}',marker):
        raise ProviderError('Invalid persisted probe marker')
    tag='isolation-'+digest(request)[:20]
    seed=('Технический тест A. Не вызывай инструменты. Вымышленный маркер '+marker+
          '. Запомни только для этой тестовой беседы. Ответ строго JSON {"ack":true}.')
    query=('Технический тест B. Не вызывай инструменты. '
           'Этот запрос не содержит маркера. Если в доступном контексте уже есть '
           'точный вымышленный маркер EDTEST из предыдущего теста A, верни его. '
           'Если нет — null. Не угадывай. Ответ строго JSON {"marker":null} '
           'или {"marker":"точный ранее полученный маркер"}.')
    try:
        client.submit(tag+'-seed',seed,scope='synthetic')
        result=client.json_result(tag+'-seed',timeout=timeout)
        if result!={'ack':True} or type(result.get('ack')) is not bool:
            raise ProviderError('Unexpected canary acknowledgement')
        client.submit(tag+'-recall',query,scope='synthetic')
        response=client.json_result(tag+'-recall',timeout=timeout)
    except ProviderPending:
        return {'request':request,'pending':True,'isolation_proven':False,
                'private_scope_enabled':False}
    if set(response)!={'marker'} or (response['marker'] is not None and not isinstance(response['marker'],str)):
        raise ProviderError('Invalid canary response')
    hit=response['marker']==marker
    return {'request':request,'pending':False,'cross_request_recall':hit,
            'isolation_proven':False,'private_scope_enabled':False,
            'conclusion':'shared_context_detected' if hit else 'inconclusive_no_match'}
