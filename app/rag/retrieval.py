"""Hybrid retrieval: custom BM25 + sparse TF-IDF cosine over English corpus chunks.

No external embedding dependency is required; the index runs locally. A real embedding
backend can replace ``tfidf_vector`` without changing the retrieval contract.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Tuple

from app.rag.corpus import get_chunks

_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are",
    "what", "which", "how", "my", "your", "with", "this", "that", "it", "be", "can",
    "i", "you", "me", "please", "about", "does", "do", "should", "will", "give",
    "from", "at", "by", "as", "it", "its", "my", "your", "our", "their",
    # Generic temporal / commercial filler with no agronomic discriminative value
    "next", "month", "months", "day", "days", "year", "years", "week", "weeks",
    "cheapest", "best", "ticket", "flight", "hotel", "booking", "today", "tomorrow",
}

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


def tokenize(text: str) -> List[str]:
    tokens = _TOKEN_RE.findall((text or "").lower())
    return [t for t in tokens if t not in _STOPWORDS]


class HybridIndex:
    def __init__(self, chunks: List[Dict[str, Any]]):
        self.chunks = chunks
        self.doc_tokens: List[List[str]] = [tokenize(c["text"]) for c in chunks]
        self.doc_len = [len(t) for t in self.doc_tokens]
        self.avgdl = (sum(self.doc_len) / len(self.doc_len)) if self.doc_len else 1.0
        self.df: Dict[str, int] = defaultdict(int)
        self.tf: List[Counter] = []
        for tokens in self.doc_tokens:
            counts = Counter(tokens)
            self.tf.append(counts)
            for term in counts:
                self.df[term] += 1
        self.n = len(chunks)

    def bm25(self, query_tokens: List[str], k1: float = 1.5, b: float = 0.75) -> List[Tuple[int, float]]:
        scores: Dict[int, float] = defaultdict(float)
        for term in query_tokens:
            df = self.df.get(term, 0)
            if not df:
                continue
            idf = math.log(1.0 + (self.n - df + 0.5) / (df + 0.5))
            for idx, counts in enumerate(self.tf):
                tf = counts.get(term, 0)
                if not tf:
                    continue
                denom = tf + k1 * (1.0 - b + b * self.doc_len[idx] / max(1.0, self.avgdl))
                scores[idx] += idf * (tf * (k1 + 1.0)) / denom
        return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)

    def tfidf_cosine(self, query_tokens: List[str]) -> List[Tuple[int, float]]:
        q_counts = Counter(query_tokens)
        scores: Dict[int, float] = defaultdict(float)
        q_norm = 0.0
        for term, qtf in q_counts.items():
            df = self.df.get(term, 0)
            if not df:
                continue
            idf = math.log((1.0 + self.n) / (1.0 + df)) + 1.0
            qw = (1.0 + math.log(qtf)) * idf
            q_norm += qw * qw
            for idx, counts in enumerate(self.tf):
                dtf = counts.get(term, 0)
                if not dtf:
                    continue
                dw = (1.0 + math.log(dtf)) * idf
                scores[idx] += qw * dw
        q_norm = math.sqrt(q_norm) or 1.0
        ranked: List[Tuple[int, float]] = []
        for idx, dot in scores.items():
            doc_norm = math.sqrt(sum((1.0 + math.log(tf)) ** 2 for tf in self.tf[idx].values())) or 1.0
            ranked.append((idx, dot / (q_norm * doc_norm)))
        return sorted(ranked, key=lambda kv: kv[1], reverse=True)

    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        q_tokens = tokenize(query)
        if not q_tokens:
            return []
        q_set = set(q_tokens)
        # Lexical-overlap gate: no chunk may be ranked unless it shares at least one
        # content token with the query; prevents stopword-like weak matches (e.g. "month").
        eligible = [
            idx for idx, tokens in enumerate(self.doc_tokens) if q_set.intersection(tokens)
        ]
        bm = dict((i, s) for i, s in self.bm25(q_tokens) if i in eligible)
        tf = dict((i, s) for i, s in self.tfidf_cosine(q_tokens) if i in eligible)
        max_bm = max(bm.values()) if bm else 1.0
        merged: List[Tuple[int, float]] = []
        for idx in set(bm) | set(tf):
            bm_norm = bm.get(idx, 0.0) / max_bm
            cos = tf.get(idx, 0.0)
            merged.append((idx, 0.6 * bm_norm + 0.4 * cos))
        merged.sort(key=lambda kv: kv[1], reverse=True)
        results = []
        for idx, score in merged[:top_k]:
            chunk = dict(self.chunks[idx])
            chunk["score"] = round(score, 5)
            results.append(chunk)
        return results


_INDEX_CACHE: Dict[int, HybridIndex] = {}


def get_index() -> HybridIndex:
    chunks = get_chunks()
    key = len(chunks)
    if _INDEX_CACHE.get("key") != key:
        _INDEX_CACHE.clear()
        _INDEX_CACHE["index"] = HybridIndex(chunks)
        _INDEX_CACHE["key"] = key
    return _INDEX_CACHE["index"]


def retrieve(query: str, top_k: int = 5) -> List[Dict[str, Any]]:
    return get_index().search(query, top_k=top_k)
