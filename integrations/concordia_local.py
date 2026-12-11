"""Native Concordia + Ollama (no separate paid API required).

One fresh upstream model client per actor. The endpoint must be trusted;
this is not a proof of model-server isolation and is synthetic-only.
"""
from __future__ import annotations

import json
import os
import re
from urllib.parse import urlparse


def local_endpoint():
    endpoint = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
    if "://" not in endpoint:
        endpoint = "http://" + endpoint
    parsed = urlparse(endpoint)
    if (parsed.scheme not in ("http", "https") or parsed.hostname not in ("localhost", "127.0.0.1", "::1")
        or parsed.username or parsed.password or parsed.path not in ("","/")
        or parsed.query or parsed.fragment):
        raise ValueError("For the first integration only a local Ollama endpoint is allowed")
    host = "["+parsed.hostname+"]" if ":" in parsed.hostname else parsed.hostname
    return f"{parsed.scheme}://{host}:{parsed.port or 11434}"


def _tag(name):
    if not isinstance(name,str) or not name.strip() or name!=name.strip() or len(name)>200:
        raise ValueError("Both preinstalled Ollama model names are required")
    return name if ":" in name.rsplit("/",1)[-1] else name+":latest"


def installed_profile(model_name,embedding_model,*,client=None):
    """Fingerprint actual installed artifacts, not just mutable model tags.

    Native Ollama list is read-only. No model pull, generation or embed here.
    """
    endpoint=local_endpoint()
    names=(_tag(model_name),_tag(embedding_model))
    if client is None:
        import ollama
        client=ollama.Client(host=endpoint,timeout=15)
    rows=client.list()["models"]
    digests={}
    for row in rows:
        name=row["model"]
        value=row["digest"]
        if name in names:
            if name in digests or not isinstance(value,str) or not re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}",value):
                raise ValueError("Invalid or ambiguous installed model digest")
            digests[name]=value.removeprefix("sha256:")
    if set(digests)!=set(names):
        raise ValueError("Required model not installed locally; no automatic download")
    return {"mode":"local_ollama","endpoint":endpoint,"model":names[0],
            "model_digest":digests[names[0]],"embedding_model":names[1],
            "embedding_digest":digests[names[1]]}


# The pinned original OllamaLanguageModel ignores max_tokens and can retry
# a choice 20 times. Keep native Adventure/NPC components and the upstream
# model interface; bound the transport for interactive local NPC decisions.
NPC_TOKEN_LIMIT = 1024
CHOICE_ATTEMPTS = 3

def _explicit_instruct(model_name):
    return "instruct" in _tag(model_name).rsplit("/",1)[-1].lower().split(":",1)[-1]

def _prompt(model_name,prompt):
    text=prompt
    # Older Qwen3 templates may ignore the API think flag. Also supply the
    # documented soft switch. Actual template behavior still needs a probe.
    if _tag(model_name).rsplit("/",1)[-1].lower().startswith("qwen3:") and not _explicit_instruct(model_name):
        text+="\n/no_think"
    return text

def _timings(row,kind,telemetry):
    """Provider metrics only: no prompt, generated text or embedding vector."""
    if telemetry is None:return
    fields=[]
    for key in ("total_duration","load_duration","prompt_eval_duration","eval_duration",
                "prompt_eval_count","eval_count"):
        value=row.get(key)
        if type(value) is int and value>=0:
            fields.append(f"{key}={value/1e9:.3f}s" if key.endswith("_duration") else f"{key}={value}")
    telemetry(kind+" provider "+" ".join(fields))


def _generate(client,model_name,system,prompt,*,options,format=None,telemetry=None):
    kw={"model":model_name,"messages":[{"role":"system","content":system},
        {"role":"user","content":_prompt(model_name,prompt)}],
        "options":options,"keep_alive":"10m","stream":False}
    # Explicit non-thinking instruct variants do not need a thinking control;
    # some Ollama versions reject it for models without that capability.
    if not _explicit_instruct(model_name):kw["think"]=False
    if format is not None:kw["format"]=format
    row=client.chat(**kw)
    _timings(row,"chat",telemetry)
    # Read only the final message content, never the separate thinking field.
    return {"response":row["message"]["content"]}

def _text(client,model_name,system,prompt,*,max_tokens,terminators,temperature,top_p,top_k,seed,telemetry=None):
    if type(max_tokens) is not int or max_tokens<1:raise ValueError("Positive NPC token budget required")
    options={"num_predict":min(max_tokens,NPC_TOKEN_LIMIT),"stop":list(terminators),
             "temperature":temperature,"top_p":top_p,"top_k":top_k}
    if seed is not None:options["seed"]=seed
    row=_generate(client,model_name,system,prompt,options=options,telemetry=telemetry)
    result=row["response"]
    if not isinstance(result,str) or not result.strip():raise ValueError("Empty native model response")
    # Don't pass an explicit, incomplete reasoning block as NPC speech.
    if "</think>" in result and "<think>" not in result:
        raise ValueError("Unexpected unwrapped model reasoning")
    if "<think>" in result:
        if result.count("<think>")!=1 or result.count("</think>")!=1 or not result.lstrip().startswith("<think>"):
            raise ValueError("Incomplete native model reasoning")
        result=result.split("</think>",1)[1].strip()
        if not result:raise ValueError("No native model answer after reasoning")
    return result

def _choice(client,model_name,system,prompt,responses,*,seed,telemetry=None):
    choices=list(responses)
    if not choices or any(not isinstance(v,str) or not v for v in choices):raise ValueError("Expected native choices")
    schema={"type":"object","properties":{"choice":{"type":"integer","enum":list(range(len(choices)))}},
            "required":["choice"],"additionalProperties":False}
    instruction=prompt+"\nChoose exactly one supplied option. Return JSON with its zero-based integer choice only.\n"+json.dumps(
        [{"choice":i,"option":v} for i,v in enumerate(choices)],ensure_ascii=False)
    for i in range(CHOICE_ATTEMPTS):
        options={"num_predict":64,"temperature":0.0 if i==0 else 0.1,"stop":[]}
        if seed is not None:options["seed"]=seed+i
        row=_generate(client,model_name,system,instruction,options=options,format=schema,telemetry=telemetry)
        try:
            answer=json.loads(row["response"])
        except (ValueError,TypeError):continue
        if isinstance(answer,dict) and set(answer)=={"choice"} and type(answer["choice"]) is int and 0<=answer["choice"]<len(choices):
            index=answer["choice"]
            return index,choices[index],{"attempts":i+1}
    from concordia.language_model.language_model import InvalidResponseError
    raise InvalidResponseError("Native choice failed after bounded attempts; no fallback action chosen")


def factories(model_name, embedding_model, *, cpu_embeddings=False, telemetry=None):
    model_name,embedding_model=_tag(model_name),_tag(embedding_model)
    endpoint=local_endpoint()
    from concordia.contrib.language_models.ollama.ollama_model import OllamaLanguageModel
    import numpy as np
    import ollama

    class InteractiveOllama(OllamaLanguageModel):
        def sample_text(self,prompt,*,max_tokens=5000,terminators=(),temperature=0.5,
                        top_p=0.95,top_k=64,timeout=-1,seed=None):
            # Client-level deadline remains 120 seconds per request.
            result=_text(self._client,self._model_name,self._system_message,prompt,
                max_tokens=max_tokens,terminators=[*self._terminators,*terminators],
                temperature=temperature,top_p=top_p,top_k=top_k,seed=seed,telemetry=telemetry)
            if self._measurements is not None:
                self._measurements.publish_datum(self._channel,{"raw_text_length":len(result)})
            return result
        def sample_choice(self,prompt,responses,*,seed=None):
            result=_choice(self._client,self._model_name,self._system_message,prompt,responses,seed=seed,telemetry=telemetry)
            if self._measurements is not None:
                self._measurements.publish_datum(self._channel,{"choices_calls":result[2]["attempts"]-1})
            return result

    def model_factory(actor):
        model=InteractiveOllama(model_name,system_message=(
            "Perform the requested simulation task using the provided character context. "
            "Follow its exact output format, language, and perspective. "
            "Return only the requested answer, not commentary about the task."))
        model._client=ollama.Client(host=endpoint,timeout=120)
        return model

    def embedder_factory(actor):
        client = ollama.Client(host=endpoint, timeout=60)
        def embed(text):
            options={"num_gpu":0} if cpu_embeddings else {}
            result = client.embed(model=embedding_model,input=text,options=options,keep_alive="10m")
            _timings(result,"embedding",telemetry)
            return np.asarray(result["embeddings"][0], dtype=float)
        return embed

    return model_factory, embedder_factory
