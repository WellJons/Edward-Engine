# Upstream research

Retrieved and inspected actual source files, not only README descriptions.

- [Concordia](https://github.com/google-deepmind/concordia), Apache-2.0. Reviewed `concordia/components/agent/observation.py` (blob b910a170ac3977e87ede66e9dd39427d0478c1df), `plan.py` (f06b9933a001e5c19ff6ad7ae7611e8af71e612a), `concordia/environment/engine.py` (e19cd883ce779956526c07990f8bdb69db179820), `concordia/associative_memory/basic_associative_memory.py` (cbacc3c1aa40befaea830be517677af9661559f4). Adopt the architectural distinction between observation, intention and authoritative resolution, separately persisted memory and planning state. Do not copy model/API dependencies into the Windows installation.
- [Talemate](https://github.com/vegu-ai/talemate), AGPL-3.0. Reviewed README and license; layered memories, character perspective and role-specialized agents are useful design references. No Talemate implementation code copied or linked. Review licensing before future integration.
- Edward-specific implementations are original; no vendored upstream files or external inference dependencies at this stage. No claim of semantic/vector retrieval: current retrieval uses lexical relevance and exact source coordinates.

Reference: Vezhnevets et al., [Generative agent-based modeling with actions grounded in physical, social, or digital space using Concordia](https://arxiv.org/abs/2312.03664).
