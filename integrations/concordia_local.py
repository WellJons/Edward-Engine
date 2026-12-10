"""Native Concordia + Ollama (no separate paid API required).

One fresh upstream model client per actor. The endpoint must be trusted;
this is not a proof of model-server isolation and is synthetic-only.
"""
from __future__ import annotations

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


def factories(model_name, embedding_model):
    model_name,embedding_model=_tag(model_name),_tag(embedding_model)
    endpoint=local_endpoint()
    from concordia.contrib.language_models.ollama.ollama_model import OllamaLanguageModel
    import numpy as np
    import ollama

    def model_factory(actor):
        model=OllamaLanguageModel(model_name)
        # The pinned native wrapper defaults to ollama.Client() and ignores
        # per-call timeout. Bind both clients to the same validated endpoint.
        model._client=ollama.Client(host=endpoint,timeout=120)
        return model

    def embedder_factory(actor):
        client = ollama.Client(host=endpoint, timeout=60)
        def embed(text):
            result = client.embed(model=embedding_model, input=text)
            return np.asarray(result["embeddings"][0], dtype=float)
        return embed

    return model_factory, embedder_factory
