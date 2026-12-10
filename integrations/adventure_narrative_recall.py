"""Disposable semantic index over approved viewer-visible source messages.

Reuse native audience reconciliation, filtered query, ranking and token
budget. No independent world memory, author retrieval or model summaries.
"""
from __future__ import annotations

from core.turns import digest


async def recall(scene,turn,*,workspace,embedding_function,max_tokens=768):
    import chromadb
    from chromadb.config import Settings
    from talemate.agents.memory import ChromaDBMemoryAgent
    from talemate.knowledge.memory import audience_documents
    from talemate.context import ActiveScene
    from talemate.util import count_tokens
    from integrations.adventure_talemate_scene import checked_turn
    p=checked_turn(turn)
    viewer=p["viewer"]
    if scene.knowledge_eligibility!="perception" or set(scene.character_data)!={viewer}:
        raise ValueError("Expected viewer-only approved history")
    if type(max_tokens) is not int or not 1<=max_tokens<=1024:
        raise ValueError("Invalid recall budget")
    if not scene.history:
        return []
    # Exact current reviewed cues; not a model's guesses or private world.
    queries=list(dict.fromkeys([p["action"]["text"][:6000],
        *[e["text"][:6000] for e in p["consequences"][:3]]]))
    with chromadb.PersistentClient(path=str(workspace/"viewer-recall"),
            settings=Settings(anonymized_telemetry=False)) as db:
        memory=ChromaDBMemoryAgent()
        memory.scene=scene
        memory.actions["retrieval"].config["recency_weight"].value=0.0
        memory.actions["retrieval"].config["rerank"].value=False
        # Similar episodes can have different consequences; only exact
        # duplicate source identities are collapsed at the adapter boundary.
        memory.actions["retrieval"].config["mmr_threshold"].value=1.0
        memory.db=db.create_collection("reviewed-visible-history",
            embedding_function=embedding_function,metadata={"hnsw:space":"cosine"})
        memory._ready_to_add=True
        try:
            with ActiveScene(scene):
                allowed=audience_documents(scene)
                messages={str(m.id):m for m in scene.history}
                def eligible(doc):
                    source=allowed.get(doc.id)
                    if source is None or source["group"][0]!="message":
                        return False
                    msg=messages[str(source["group"][1])]
                    return (bool((msg.meta or {}).get("edward_source"))
                            and doc.distance is not None and doc.distance<0.8
                            and count_tokens(str(doc))<=max_tokens)
                # Filter out time bookkeeping and over-budget documents before
                # native per-query truncation/merge, not after its token cutoff.
                docs=await memory.multi_query(queries,viewer=viewer,typ="history",
                    filter=eligible,iterate=4,limit=24,max_tokens=max_tokens)
                result=[]
                seen=set()
                for doc in docs:
                    source=allowed.get(doc.id)
                    if (source is None or source["group"][0]!="message"
                        or viewer not in source["meta"].get("knowledge_audience",[])
                        or source["text"]!=doc.raw):
                        raise ValueError("Retrieved source outside approved viewer history")
                    if doc.id in seen:
                        continue
                    seen.add(doc.id)
                    msg=messages[str(source["group"][1])]
                    marker=(msg.meta or {}).get("edward_source")
                    if marker is None:
                        continue  # elapsed-time markers are not semantic episodes
                    item={"text":str(doc),"message_id":msg.id,"entry_id":marker["entry_id"],
                          "source_hash":marker["source_hash"]}
                    if count_tokens([x["text"] for x in result]+[item["text"]])>max_tokens:
                        continue
                    result.append(item)
                    if len(result)>=8:
                        break
                return result
        finally:
            memory.refuse_new_memory_work()
            memory.db=None


def local_embedding(model):
    """Use only the configured installed local Ollama embedding artifact."""
    from chromadb.api.types import EmbeddingFunction
    from integrations.concordia_local import local_endpoint,installed_profile
    import ollama
    profile=installed_profile(model,model)
    endpoint=local_endpoint()
    client=ollama.Client(host=endpoint,timeout=60)
    name=profile["embedding_model"]

    class LocalEmbedding(EmbeddingFunction):
        def __init__(self):
            pass
        def __call__(self,input):
            if installed_profile(model,model)!=profile:
                raise ValueError("Installed recall embedding artifact changed")
            vectors=client.embed(model=name,input=list(input))["embeddings"]
            if installed_profile(model,model)!=profile:
                raise ValueError("Installed recall embedding artifact changed")
            return vectors
        @staticmethod
        def name():
            return "edward-local-ollama"
        def get_config(self):
            return {"model":name,"digest":profile["embedding_digest"]}

    return LocalEmbedding()
