"""Disposable semantic index over approved viewer-visible source messages.

Reuse native audience reconciliation, filtered query, ranking and token
budget. No independent world memory, author retrieval or model summaries.
"""
from __future__ import annotations

import math
from collections import OrderedDict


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
                if not allowed:
                    return []
                messages={str(m.id):m for m in scene.history}
                def eligible(doc):
                    source=allowed.get(doc.id)
                    if source is None or source["group"][0]!="message":
                        return False
                    msg=messages[str(source["group"][1])]
                    return (bool((msg.meta or {}).get("edward_source"))
                            and doc.distance is not None and doc.distance<0.8
                            and count_tokens(str(doc))<=max_tokens)
                # Native multi_query merges MemoryDocument strings, which
                # can collapse distinct equal-text historical sources. Use
                # its original audience-scoped get and ranking primitives,
                # retaining the document ID through the bounded merge.
                async def collect(_collection):
                    groups=[]
                    for query in queries:
                        candidates=await memory.get(query,viewer=viewer,
                            typ="history",limit=min(128,len(allowed)))
                        candidates=[doc for doc in candidates if eligible(doc)]
                        candidates.sort(key=lambda doc:(float(doc.distance),
                            (messages[str(allowed[doc.id]["group"][1])].meta or {})
                                ["edward_source"]["entry_id"]))
                        groups.append(candidates[:8])
                    merged=[]
                    for i in range(max(map(len,groups),default=0)):
                        for group in groups:
                            if i<len(group):
                                merged.append(group[i])
                    return merged
                docs=await memory.audience_operation(viewer,collect)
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
    """Use only the configured installed local Ollama embedding artifact.

    Cache vectors by exact input text within this disposable index build.
    Distinct source documents and permissions are still native Chroma rows.
    """
    from chromadb.api.types import EmbeddingFunction
    from integrations.concordia_local import local_endpoint,installed_profile
    import ollama
    endpoint=local_endpoint()
    client=ollama.Client(host=endpoint,timeout=60)
    profile=installed_profile(model,model,client=client)
    name=profile["embedding_model"]

    class LocalEmbedding(EmbeddingFunction):
        def __init__(self):
            self.cache=OrderedDict()
            self.dimension=None
        def __call__(self,input):
            if installed_profile(model,model,client=client)!=profile:
                raise ValueError("Installed recall embedding artifact changed")
            texts=list(input)
            if any(not isinstance(t,str) or not t.strip() for t in texts):
                raise ValueError("Expected nonempty embedding text")
            vectors={}
            pending=[]
            for text in dict.fromkeys(texts):
                if text in self.cache:
                    vectors[text]=self.cache[text]
                    self.cache.move_to_end(text)
                else:
                    pending.append(text)
            for start in range(0,len(pending),32):
                batch=pending[start:start+32]
                response=client.embed(model=name,input=batch,truncate=False)["embeddings"]
                if len(response)!=len(batch):
                    raise ValueError("Incomplete recall embedding batch")
                for text,vector in zip(batch,response):
                    vector=tuple(float(v) for v in vector)
                    if (not vector or len(vector)>16384 or not all(math.isfinite(v) for v in vector)
                        or not any(v!=0 for v in vector)
                        or (self.dimension is not None and len(vector)!=self.dimension)):
                        raise ValueError("Invalid recall embedding vector")
                    self.dimension=len(vector)
                    vectors[text]=vector
            if installed_profile(model,model,client=client)!=profile:
                raise ValueError("Installed recall embedding artifact changed")
            for text in pending:
                self.cache[text]=vectors[text]
                if len(self.cache)>512:
                    self.cache.popitem(last=False)
            return [list(vectors[t]) for t in texts]
        @staticmethod
        def name():
            return "edward-local-ollama"
        def get_config(self):
            return {"model":name,"digest":profile["embedding_digest"]}

    return LocalEmbedding()
