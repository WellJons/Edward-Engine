"""Mount upstream Island emotional components on the native Adventure NPC.

Uses NpcEntity.extra_components and the original RosterManager lifecycle.
Only the pinned AdventureSimulation's NPC builder selection is extended;
no second agent, personality formula, clock, memory bank or action engine.
"""
from __future__ import annotations

EMOTIONAL_KEYS=("RelevantMemories","WorkingMemory","EmotionalExperience",
                "EmotionalExpression","SelfPerception")


def make_emotional_adventure(*, model, player_act_component, bible, scope,
                              embedder=None, player_name="Diagnostic traveler",
                              max_hot_npcs=2,max_warm_npcs=1,physical_context=False):
    """Build a fresh synthetic simulation; use the same factory on restore.

    This pinned Adventure version has extra_components on NpcEntity but
    hardcodes its builder in AdventureSimulation. Override the existing
    seeding hook to configure the original roster before any NPC is built.
    Subsequent frontier spawns and cold rehydration use that same builder.
    """
    if scope!="synthetic" or not str(getattr(bible,"title","")).startswith("NONCANONICAL:"):
        raise ValueError("Only a marked noncanonical diagnostic WorldBible is allowed")
    if type(physical_context) is not bool:
        raise ValueError("Explicit physical context configuration required")
    if not bible.seed_npcs:
        raise ValueError("Diagnostic requires authored NPC seeds")
    from examples.adventure import adventure_prefab
    from concordia.associative_memory.basic_associative_memory import AssociativeMemoryBank
    from concordia.components import agent as components
    from concordia.components.agent import question_of_recent_memories
    from examples.concordia_island.sim import emotion_processing_components as emotions
    from examples.concordia_island.sim.periodic_working_memory import PeriodicWorkingMemory
    embedder=embedder or adventure_prefab.default_embedder
    observation_key=components.observation.DEFAULT_OBSERVATION_COMPONENT_KEY

    class PerceivedCueMemories(components.all_similar_memories.AllSimilarMemories):
        """Use native private associative retrieval on actual recent cues.

        Keep the original AllSimilarMemories type/state contract: Island's
        EmotionalExperience requires it. No extra memory store or model
        generated query summary that may erase a specific sensory detail.
        """
        def _make_pre_act_value(self):
            memory=self.get_entity().get_component(
                self._memory_component_key,type_=components.memory.AssociativeMemory)
            tag=components.observation.OBSERVATION_TAG+" "
            # Recent actual observations, not the global world journal, GM
            # notes or a model's guesses about another character's motives.
            recent=memory.retrieve_recent(limit=24)
            cues=list(dict.fromkeys(m[len(tag):].strip()
                for m in reversed(recent) if m.startswith(tag) and m[len(tag):].strip()))[:3]
            limit=self._num_memories_to_retrieve
            if not cues:
                result=list(memory.retrieve_recent(limit=limit))
            else:
                # The newest cue has priority. Query independently so a
                # meaningful old memory is not drowned in unrelated text.
                groups=[list(memory.retrieve_associative(query=cue[:6000],limit=min(limit,6)))
                        for cue in cues]
                result=[]
                seen=set()
                for i in range(max(map(len,groups),default=0)):
                    for group in groups:
                        if i<len(group) and group[i] not in seen and len(result)<limit:
                            seen.add(group[i])
                            result.append(group[i])
            text="\n".join(result)+"\n"
            self._logging_channel({"Key":self.get_pre_act_label(),"Value":text,
                                   "Query count":len(cues)})
            return text

    class EmotionalAdventure(adventure_prefab.AdventureSimulation):
        def _seed_npcs_from_bible(self, authored):
            def build(record):
                # Existing individual associative memory, not a second ESA bank.
                bank=AssociativeMemoryBank(sentence_embedder=embedder)
                bank.add(f"{record.name}'s goal: {record.goal}")
                if record.wound:
                    bank.add(f"Personal wound: {record.wound}")
                if record.secret:
                    bank.add(f"Own private knowledge: {record.secret}")
                for target,note in record.relationships.items():
                    bank.add(f"My relationship with {target}: {note}")
                extra={
                    "RelevantMemories":PerceivedCueMemories(
                        model=model,components=[observation_key],num_memories_to_retrieve=12),
                    "WorkingMemory":PeriodicWorkingMemory(
                        model=model,components=[observation_key,"RelevantMemories"],
                        num_memories_to_retrieve=20,update_interval_ticks=4),
                    "EmotionalExperience":emotions.EmotionalExperience(
                        model=model,agent_name=record.name,emotion_history_length=8),
                    "EmotionalExpression":emotions.EmotionalExpression(
                        model=model,agent_name=record.name),
                    # DailySelfPerception parses a fixed modern calendar.
                    # Use the original generic SelfPerception instead; the
                    # periodic working-memory narrative is the durable part.
                    "SelfPerception":question_of_recent_memories.SelfPerception(
                        model=model,components=["WorkingMemory"],num_memories_to_retrieve=10),
                }
                if physical_context:
                    from integrations.adventure_physical import PHYSICAL_REPORT_KEY,make_own_physical_component
                    extra[PHYSICAL_REPORT_KEY]=make_own_physical_component(self.ledger,record.name)
                npc=adventure_prefab.NpcEntity(params={
                    "name":record.name,"record":record,"bus":self.ledger.bus,
                    "ledger":self.ledger,"latency_tracker":self.latency_tracker,
                    "enable_async_plan":False,"enable_parallel_subminds":False,
                    "extra_components":extra,
                }).build(model=model,memory_bank=bank)
                # The only initial observation is already grounded in the
                # native record. Rehydration restores actual saved memories.
                npc.observe(f"I am {record.name}, at {record.location_id}.")
                return npc
            self.roster._entity_builder=build
            return super()._seed_npcs_from_bible(authored)

    return EmotionalAdventure(model=model,embedder=embedder,
        player_name=player_name,player_act_component=player_act_component,
        bible=bible,enable_async_npc_plan=False,
        max_hot_npcs=max_hot_npcs,max_warm_npcs=max_warm_npcs,
        enable_parallel_submind_prompts=False)
