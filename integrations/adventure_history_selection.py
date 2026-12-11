"""Native Talemate perspective selector over exact reviewed source history.

Selection is a private, source-bound projection, not a summary or a new
grant of knowledge. The persistent native audience index stays disabled.
"""
from core.turns import digest
from integrations.adventure_narrative_context import checked_context,populate_history

MAX_TOKENS=2048
MAX_CHARS=12000

def entries(context):
    p=checked_context(context)
    return {e["id"]:e for t in p["prior"] for e in
            [t["packet"]["action"],*t["packet"]["consequences"]]}

def validate(context,receipt):
    prior=entries(context)
    if not isinstance(receipt,dict) or set(receipt)!={"packet","hash"} or digest(receipt["packet"])!=receipt["hash"]:
        raise ValueError("Changed native history selection")
    p=receipt["packet"]
    layered=p.get("method") in ("talemate-layered-v1","talemate-layered-recall-v1")
    keys={"context_hash","method","budget","recent","recalled","total_sources","scope"}
    if (set(p)!=(keys|{"summary_catalog","summaries"} if layered else keys)
        or p["context_hash"]!=context["hash"] or p["scope"]!="synthetic"
        or p["method"] not in ("talemate-perspective-v1","talemate-perspective-recall-v1","talemate-layered-v1","talemate-layered-recall-v1")
        or type(p["budget"]) is not int or not 1<=p["budget"]<=MAX_TOKENS
        or p["total_sources"]!=len(prior)
        or not isinstance(p["recent"],list) or not isinstance(p["recalled"],list)
        or len(p["recalled"])>8 or (p["method"] in ("talemate-perspective-v1","talemate-layered-v1") and p["recalled"])):
        raise ValueError("Invalid native history selection")
    used=set();size=0
    for group in (p["recent"],p["recalled"]):
        ids=[]
        for r in group:
            if (not isinstance(r,dict) or set(r)!={"id","hash"} or type(r["id"]) is not int
                or r["id"] in used or r["id"] not in prior or digest(prior[r["id"]])!=r["hash"]):
                raise ValueError("Selected source not in exact approved prior history")
            used.add(r["id"]);ids.append(r["id"]);size+=len(prior[r["id"]]["text"])
        if ids!=sorted(ids):raise ValueError("Selected history out of order")
    if layered:
        from integrations.adventure_reviewed_summaries import validate as validate_summaries
        records=validate_summaries(context,p["summary_catalog"])
        chosen=p["summaries"]
        if not isinstance(chosen,list) or len(chosen)>len(records) or len(set(chosen))!=len(chosen):
            raise ValueError("Invalid selected summaries")
        revision_by_id={e["id"]:t["packet"]["revision"] for t in checked_context(context)["prior"]
                        for e in [t["packet"]["action"],*t["packet"]["consequences"]]}
        last=0
        for h in chosen:
            if h not in records:raise ValueError("Selected unreviewed summary")
            row=records[h]
            if row["first"]<=last:raise ValueError("Overlapping selected summary spans")
            last=row["last"];size+=len(row["text"])
            # Semantic recall may intentionally restore exact detail within
            # an already summarized period; ordinary recent context may not.
            if any(row["first"]<=revision_by_id[r["id"]]<=row["last"] for r in p["recent"]):
                raise ValueError("Recent source duplicates selected summary")
    if size>MAX_CHARS:raise ValueError("Selected history exceeds character budget")
    return p

def material(context,receipt):
    p=validate(context,receipt);prior=entries(context)
    def rows(group):
        return [{"id":r["id"],"kind":prior[r["id"]]["kind"],"text":prior[r["id"]]["text"]}
                for r in p[group]]
    result={"recent":rows("recent"),"recalled":rows("recalled"),
        "total_sources":p["total_sources"],"selected_sources":len(p["recent"])+len(p["recalled"])}
    if "summaries" in p:
        catalog={r["hash"]:r["packet"] for r in p["summary_catalog"]}
        result["summaries"]=[{k:catalog[h][k] for k in ("first","last","text","level")} for h in p["summaries"]]
        represented={r["id"] for key in ("recent","recalled") for r in p[key]}
        for t in checked_context(context)["prior"]:
            if any(s["first"]<=t["packet"]["revision"]<=s["last"] for s in result["summaries"]):
                represented.update(e["id"] for e in [t["packet"]["action"],*t["packet"]["consequences"]])
        result["represented_sources"]=len(represented)
    return result

async def select(context,*,scene,workspace,embedding_function=None,budget=MAX_TOKENS,summaries=None):
    from talemate.character import Character
    from talemate.knowledge.history_selection import HistorySelectionPolicy,select_character_history
    from talemate.util import count_tokens
    p=checked_context(context);viewer=p["turn"]["packet"]["viewer"]
    prior=entries(context)
    if type(budget) is not int or not 1<=budget<=MAX_TOKENS:raise ValueError("Invalid token budget")
    if (scene.history or scene.archived_history or scene.layered_history or scene.character_data
        or scene.shared_context or scene.agent_settings_link):
        raise ValueError("Expected new detached history scene")
    scene.knowledge_eligibility="perception"
    scene.character_data={viewer:Character(name=viewer,is_player=True)}
    scene._agent_settings_opted_out=True
    populate_history(scene,p["prior"])
    by_message={m.id:m for m in scene.history}
    recall_budget=min(768,budget//3) if embedding_function is not None else 0
    recall_items=[]
    if recall_budget and prior:
        # Keep the existing native disposable index exact-source-only.
        # Reviewed summaries are selected by native history, not indexed
        # as if they were another original event.
        from integrations.adventure_narrative_recall import recall
        recall_items=await recall(scene,p["turn"],workspace=workspace,
            embedding_function=embedding_function,max_tokens=recall_budget)
    mounted={}
    if summaries is not None:
        from integrations.adventure_reviewed_summaries import mount
        mounted=mount(context,scene,summaries)
    native_summary_ids={r["identity"]:h for h,r in mounted.items()}
    # Original native selector; no minimum floor (which can overflow),
    # no generated summaries or unrelated author/director context.
    policy=HistorySelectionPolicy(best_fit=True,min_dialogue=0,max_dialogue=250,
        dialogue_ratio=100,summary_detail_ratio=0,enforce_boundary=False,
        layered_history_available=bool(mounted),assured_dialogue_num=0,
        summary_boundary=max((r["end"] for r in scene.archived_history),default=0))
    result=select_character_history(scene,viewer,budget=budget-recall_budget,policy=policy)
    if result.overflow_tokens or result.total_tokens>budget-recall_budget:
        raise ValueError("Native selector exceeded exact history budget")
    def reference(identity):
        m=by_message[identity];mark=(m.meta or {}).get("edward_source")
        if not mark:return None  # native elapsed time, not a source event
        i=mark["entry_id"]
        if i not in prior or mark["source_hash"]!=digest(prior[i]) or m.message!=prior[i]["text"]:
            raise ValueError("Native selected message differs from approved source")
        return {"id":i,"hash":mark["source_hash"]}
    recent=[];selected_summaries=[]
    for e in result.entries:
        if e.type in ("archived","layer") and e.id in native_summary_ids:
            h=native_summary_ids[e.id]
            if e.covered_message_ids!=mounted[h]["covered"]:
                raise ValueError("Native selected summary coverage differs")
            selected_summaries.append(h)
            continue
        if e.type!="dialogue" or e.message_id not in by_message:
            raise ValueError("Unexpected non-source history entry")
        r=reference(e.message_id)
        if r is not None:recent.append(r)
    recalled=[]
    if recall_items:
        used={r["id"] for r in recent}
        for item in recall_items:
            r=reference(item["message_id"])
            if r is None or r["id"]!=item["entry_id"] or r["hash"]!=item["source_hash"]:
                raise ValueError("Native recall source identity differs")
            if r["id"] not in used:
                recalled.append(r);used.add(r["id"])
    # Actual source text and explicitly reviewed summaries, not native formatting,
    # are later sent to the narrator.
    # Preserve budget even if the native formatting and source text differ.
    recent.sort(key=lambda r:r["id"]);recalled.sort(key=lambda r:r["id"])
    catalog={r["hash"]:r["packet"] for r in summaries or []}
    selected_summaries.sort(key=lambda h:catalog[h]["first"])
    def text(rs):return [prior[r["id"]]["text"] for r in rs]
    while recent or recalled or selected_summaries:
        texts=text(recent)+text(recalled)+[catalog[h]["text"] for h in selected_summaries]
        if sum(map(len,texts))<=MAX_CHARS and count_tokens(texts)<=budget:break
        if recalled:recalled.pop(0)
        elif selected_summaries:selected_summaries.pop(0)
        else:recent.pop(0)
    packet={"scope":"synthetic","context_hash":context["hash"],
        "method":"talemate-perspective-recall-v1" if embedding_function is not None else "talemate-perspective-v1",
        "budget":budget,"recent":recent,"recalled":recalled,"total_sources":len(prior)}
    if summaries is not None:
        packet.update(method="talemate-layered-recall-v1" if embedding_function is not None else "talemate-layered-v1",
                      summary_catalog=summaries,summaries=selected_summaries)
    receipt={"packet":packet,"hash":digest(packet)}
    validate(context,receipt)
    return receipt
