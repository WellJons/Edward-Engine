"""Native Concordia + Ollama (no separate paid API required).

One fresh upstream model client per actor. The endpoint must be trusted;
this is not a proof of model-server isolation and is synthetic-only.
"""
from __future__ import annotations

import os
from urllib.parse import urlparse


def factories(model_name, embedding_model):
    if not model_name.strip() or not embedding_model.strip():
        raise ValueError("Both preinstalled Ollama model names are required")
    endpoint = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
    if "://" not in endpoint:
        endpoint = "http://" + endpoint
    parsed = urlparse(endpoint)
    if parsed.scheme not in ("http", "https") or parsed.hostname not in ("localhost", "127.0.0.1", "::1") or parsed.username or parsed.password:
        raise ValueError("For the first integration only a local Ollama endpoint is allowed")
    from concordia.contrib.language_models.ollama.ollama_model import OllamaLanguageModel
    import numpy as np
    import ollama

    def model_factory(actor):
        return OllamaLanguageModel(model_name)

    def embedder_factory(actor):
        client = ollama.Client(host=endpoint, timeout=60)
        def embed(text):
            result = client.embed(model=embedding_model, input=text)
            return np.asarray(result["embeddings"][0], dtype=float)
        return embed

    return model_factory, embedder_factory
