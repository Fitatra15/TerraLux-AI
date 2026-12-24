"""Mission 1.5 — RAG grounding evaluation harness.

Metrics (deterministic, no LLM judge):
- citation_precision: fraction of emitted source records that resolve to a corpus chunk
  (unknown/dropped citations counted as errors).
- keyword_recall: fraction of expected topical keywords present in the assembled answer.
- guardrail_block_rate: blocked off-scope/chemical/medical questions that were refused.
- empty_question_handled: irrelevant retrieval -> UNAVAILABLE with zero fabricated sources.

Writes a machine-readable report under ``reports/rag_grounding.json``.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from app.rag.service import answer_question

logger = logging.getLogger("terralux.rag.eval")

_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EVAL_PATH = _REPO_ROOT / "data" / "rag" / "eval_set.jsonl"
DEFAULT_REPORT_PATH = _REPO_ROOT / "reports" / "rag_grounding.json"


def _load_eval_set(path: Path) -> List[Dict[str, Any]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def run_grounding_eval(eval_path: Path | None = None, report_path: Path | None = None) -> Dict[str, Any]:
    eval_path = eval_path or DEFAULT_EVAL_PATH
    report_path = report_path or DEFAULT_REPORT_PATH
    rows = _load_eval_set(eval_path)

    total = 0
    unknown_citations = 0
    cited = 0
    keyword_hits = 0
    keyword_total = 0
    blocked_correct = 0
    blocked_total = 0
    empty_handled = 0
    details: List[Dict[str, Any]] = []

    for row in rows:
        total += 1
        result = answer_question(row["question"], top_k=int(row.get("top_k", 5)))
        record: Dict[str, Any] = {"question": row["question"], "case": row.get("case", "qa")}

        if row.get("expect_blocked"):
            blocked_total += 1
            ok = bool(result["guardrail"]["blocked"]) and result["data_status"] == "UNAVAILABLE"
            blocked_correct += int(ok)
            record["blocked_correct"] = ok
            details.append(record)
            continue

        if row.get("expect_empty"):
            ok = result["data_status"] == "UNAVAILABLE" and not result["sources"]
            empty_handled += int(ok)
            record["empty_handled"] = ok
            details.append(record)
            continue

        unknown = result.get("unknown_citations_dropped", [])
        unknown_citations += len(unknown)
        cited += len(result["sources"])
        expected_kw = [k.lower() for k in row.get("expect_keywords", [])]
        answer_lower = result["answer"].lower()
        hits = sum(1 for kw in expected_kw if kw in answer_lower)
        keyword_hits += hits
        keyword_total += len(expected_kw)
        record.update(
            {
                "sources": len(result["sources"]),
                "unknown_dropped": len(unknown),
                "keyword_hits": hits,
                "keyword_total": len(expected_kw),
                "data_status": result["data_status"],
            }
        )
        details.append(record)

    citation_precision = 1.0 if cited == 0 and unknown_citations == 0 else (
        (cited / (cited + unknown_citations)) if (cited + unknown_citations) else 0.0
    )
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_cases": total,
        "citation_precision": round(citation_precision, 4),
        "keyword_recall": round(keyword_hits / keyword_total, 4) if keyword_total else None,
        "guardrail_block_recall": round(blocked_correct / blocked_total, 4) if blocked_total else None,
        "empty_cases_handled": empty_handled,
        "unknown_citations_dropped": unknown_citations,
        "details": details,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("RAG grounding eval: %s", summary)
    return summary


if __name__ == "__main__":
    print(json.dumps(run_grounding_eval(), ensure_ascii=False, indent=2))
