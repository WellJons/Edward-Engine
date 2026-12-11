"""Only explicit localhost Ollama sandbox, no world access."""
import json
import urllib.request
SYSTEM="Ты помощник в тестовой песочнице Хроник Эдварда. Это не канон. Не выдавай выдуманное за историю проекта. Отвечай по-русски."
def generate(model,messages):
    data=json.dumps({"model":model,"messages":[{"role":"system","content":SYSTEM},*messages],
                     "stream":False,"options":{"num_predict":2048}},ensure_ascii=False).encode()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req=urllib.request.Request("http://127.0.0.1:11434/api/chat",data=data,headers={"Content-Type":"application/json"})
    with opener.open(req,timeout=180) as resp: raw=resp.read(2000001)
    if len(raw)>2000000: raise ValueError("Oversized response")
    reply=json.loads(raw).get("message",{}).get("content")
    if not isinstance(reply,str) or not reply.strip(): raise ValueError("Empty response")
    return reply.strip()[:16000]
