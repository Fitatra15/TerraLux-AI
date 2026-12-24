"""Axis 3 — Scientific evidence agent.

Searches persisted scientific metadata (publications/datasets) with honest status
labels. It never quotes full text; results carry title, year, licence/access status
and a link for the user to open the publisher record.
"""
from __future__ import annotations

from app.agents.base import AgentContext, AgentResult, BaseAgent


class ScienceAgent(BaseAgent):
    name = "science_agent"
    role = "Scientific literature and dataset evidence (metadata/abstracts only)"
    intents = ["research"]
    allowed_tools = {"science_search", "rag_retrieval"}

    def run(self, context: AgentContext) -> AgentResult:
        from app.science.retrieval import search_science

        results = []
        sources_status = []
        provenance = []
        status = "UNAVAILABLE"
        if context.db is None:
            summary = "Database session unavailable; scientific evidence layer not queried."
        else:
            out = search_science(context.query, db=context.db, top_k=4, allow_live=False)
            results = out.get("results", [])
            sources_status = out.get("sources_status", [])
            provenance = out.get("provenance", [])
            status = out.get("data_status", "UNAVAILABLE")
            if results:
                lines = [
                    f"{(r.get('title') or 'Untitled')} ({r.get('year') or 'n.d.'}) — "
                    f"{r.get('provider') or r.get('source_id')} [{r.get('data_status')}]"
                    for r in results[:4]
                ]
                summary = "Scientific records found (metadata/abstracts only):\n" + "\n".join(lines)
            else:
                summary = (
                    "No indexed scientific record matched. Populate the science layer with "
                    "POST /api/science/ingest; no evidence was invented."
                )

        facts = [
            {
                "text": (r.get("abstract") or r.get("title") or "")[:600],
                "chunk_id": f"science:{r.get('id') or r.get('fingerprint')}",
                "status": r.get("data_status", "UNAVAILABLE"),
                "doi": r.get("doi"),
                "url": r.get("url") or r.get("landing_url"),
                "license": (r.get("license") or {}).get("spdx") or (r.get("license") or {}).get("access_status"),
            }
            for r in results
        ]
        return AgentResult(
            agent=self.name,
            intent=self.intents[0],
            status=status,
            summary=summary,
            payload={"results": results, "sources_status": sources_status},
            facts=facts,
            tools_used=["science_search"],
            provenance=provenance,
        )
