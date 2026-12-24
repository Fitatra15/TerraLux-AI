"""RAG specialist: curated knowledge answers with verified citations."""
from __future__ import annotations

from app.agents.base import AgentContext, AgentResult, BaseAgent


class RagAgent(BaseAgent):
    name = "rag_agent"
    role = "Grounding over the verified curated agronomy knowledge corpus"
    intents = ["general"]
    allowed_tools = {"rag_retrieval"}

    def run(self, context: AgentContext) -> AgentResult:
        from app.rag.service import answer_question

        answer = answer_question(context.query, top_k=4)
        return AgentResult(
            agent=self.name,
            intent=self.intents[0],
            status=answer["data_status"],
            summary=answer["answer"][:600],
            payload={"sources": answer["sources"], "interpretation": answer["interpretation"]},
            facts=answer["facts"],
            tools_used=["rag_retrieval"],
            provenance=answer.get("provenance", []),
        )
