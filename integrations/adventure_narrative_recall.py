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
    from talemate.knowledge.memory import audience_documents,audience_where
    from talemate.context import ActiveScene
    from talemate.util import count_tokens
    from integrations.adventure_talemate_scene import checked_turn,action_text
    p=checked_turn(turn)
    viewer=p["viewer"]
    if scene.knowledge_eligibility!="perception" or set(scene.character_data)!={viewer}:
        raise ValueError("Expected viewer-only approved history")
    if type(max_tokens) is not int or not 1<=max_tokens<=1024:
        raise ValueError("Invalid recall budget")
    if not scene.history:
        return []
    # Exact current reviewed cues; not a model's guesses or private world.
    queries=list(dict.fromkeys([(action_text(p) or "")[:6000],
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
                # A bounded immutable history can use exact cosine ranking
                # of the original audience-indexed Chroma vectors. ANN search
                # repeatedly missed a known best match in the native harness.
                # Preserve native audience reconciliation and date formatting.
                import numpy as np
                from talemate.agents.memory import MemoryDocument
                async def collect(collection):
                    where={"$and":[*audience_where(viewer),{"typ":"history"}]}
                    rows=await memory._to_thread(collection.get,where=where,
                        include=["documents","metadatas","embeddings"])
                    ids=rows["ids"]
                    if len(ids)>8448 or len(set(ids))!=len(ids):
                        raise ValueError("Invalid bounded recall index")
                    expected={k for k,d in allowed.items() if d["meta"].get("typ")=="history"
                        and viewer in d["meta"].get("knowledge_audience",[])}
                    if set(ids)!=expected:
                        raise ValueError("Native audience index does not match approved sources")
                    if not ids:
                        return []
                    vectors=np.asarray(rows["embeddings"],dtype=np.float64)
                    q=np.asarray(await memory._to_thread(embedding_function,queries),dtype=np.float64)
                    if (vectors.ndim!=2 or q.ndim!=2 or vectors.shape[0]!=len(ids)
                        or q.shape!=(len(queries),vectors.shape[1])
                        or not np.isfinite(vectors).all() or not np.isfinite(q).all()):
                        raise ValueError("Invalid native recall vectors")
                    norms=np.linalg.norm(vectors,axis=1)
                    qnorms=np.linalg.norm(q,axis=1)
                    if np.any(norms==0) or np.any(qnorms==0):
                        raise ValueError("Zero native recall vector")
                    distances=1-np.clip((q@vectors.T)/(qnorms[:,None]*norms[None,:]),-1,1)
                    groups=[]
                    for row in distances:
                        candidates=[]
                        for i,identity in enumerate(ids):
                            raw,meta=rows["documents"][i],rows["metadatas"][i]
                            dated=memory._dated_document(raw,meta,identity)
                            doc=MemoryDocument(str(dated),meta,identity,raw,distance=float(row[i]))
                            if eligible(doc):
                                candidates.append(doc)
                        candidates.sort(key=lambda doc:(float(doc.distance),
                            (messages[str(allowed[doc.id]["group"][1])].meta or {})
                                ["edward_source"]["entry_id"]))
                        groups.append(candidates[:8])
                    return [group[i] for i in range(max(map(len,groups),default=0))
                            for group in groups if i<len(group)]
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
