"""Deduplication Layer for Retrieved Policy Chunks.

Eliminates redundant or near-duplicate document chunks (>85% text similarity),
retains the highest-priority/newest policy version, and merges clause citations
into unified references (e.g. ([DEPOT_05] thuộc DEMO_POLICY_21, [DEPOT_02] thuộc DEMO_POLICY_02)).
"""
from __future__ import annotations

import logging
import re

from schemas.rag import ScoredChunk

logger = logging.getLogger(__name__)


def compute_text_similarity(text1: str, text2: str) -> float:
    """Calculate text similarity between two passages (0.0 to 1.0).

    Uses length prefiltering and token Jaccard + character 3-gram Jaccard
    for fast O(n+m) text similarity without quadratic SequenceMatcher bottlenecks.
    """
    s1 = text1.strip().casefold()
    s2 = text2.strip().casefold()
    if s1 == s2:
        return 1.0

    len1, len2 = len(s1), len(s2)
    if not len1 or not len2:
        return 0.0

    # Quick prefilter: if length ratio < 0.60, passages cannot have > 85% similarity
    min_len, max_len = (len1, len2) if len1 < len2 else (len2, len1)
    if (min_len / max_len) < 0.60:
        return 0.0

    words1 = set(re.findall(r"\w+", s1))
    words2 = set(re.findall(r"\w+", s2))
    if not words1 or not words2:
        return 0.0

    jaccard = len(words1 & words2) / len(words1 | words2)
    if jaccard >= 0.85:
        return jaccard
    if jaccard < 0.30:
        return jaccard

    # Linear O(n+m) character 3-gram Jaccard for sub-word overlap
    n = 3
    ngrams1 = {s1[i : i + n] for i in range(len(s1) - n + 1)} if len(s1) >= n else {s1}
    ngrams2 = {s2[i : i + n] for i in range(len(s2) - n + 1)} if len(s2) >= n else {s2}
    ngram_jaccard = len(ngrams1 & ngrams2) / len(ngrams1 | ngrams2) if (ngrams1 and ngrams2) else 0.0

    return max(jaccard, ngram_jaccard)


def _get_policy_priority(chunk: ScoredChunk) -> tuple[int, float]:
    """Calculate sorting priority for policy chunks.

    Higher policy index (e.g. DEMO_POLICY_21 > DEMO_POLICY_02) indicates newer policy,
    followed by rerank score.
    """
    policy_id = chunk.chunk.metadata.get("policy_id", "")
    policy_num = 0
    match = re.search(r"\d+", policy_id)
    if match:
        try:
            policy_num = int(match.group(0))
        except ValueError:
            policy_num = 0
    return (policy_num, chunk.score)


def format_merged_citation_tag(merged_clauses: list[tuple[str, str]]) -> str:
    """Format multiple grouped clauses into standard citation syntax.

    Example:
        [('DEPOT_05', 'DEMO_POLICY_21'), ('DEPOT_02', 'DEMO_POLICY_02')]
        -> '([DEPOT_05] thuộc DEMO_POLICY_21, [DEPOT_02] thuộc DEMO_POLICY_02)'
    """
    items = []
    seen = set()
    # Sort clauses so newer policies (higher policy index) appear first
    def _extract_policy_num(item: tuple[str, str]) -> int:
        match = re.search(r"\d+", item[1])
        return int(match.group(0)) if match else 0

    sorted_clauses = sorted(merged_clauses, key=_extract_policy_num, reverse=True)
    for clause_id, policy_id in sorted_clauses:
        key = (clause_id, policy_id)
        if key not in seen:
            seen.add(key)
            items.append(f"[{clause_id}] thuộc {policy_id}")
    return f"({', '.join(items)})"


def deduplicate_chunks(
    scored_chunks: list[ScoredChunk],
    threshold: float = 0.85,
) -> list[ScoredChunk]:
    """Filter out chunks whose text similarity exceeds threshold (>85%).

    Only keeps 1 chunk with highest policy priority or score, and groups
    merged clause references in the surviving chunk's metadata.

    Args:
        scored_chunks: List of reranked ScoredChunk objects.
        threshold: Text similarity threshold (default 0.85).

    Returns:
        Deduplicated list of ScoredChunk objects with merged citations.
    """
    if not scored_chunks:
        return []

    unique_chunks: list[ScoredChunk] = []

    for original in scored_chunks:
        # Chunks come straight from the shared vector-store cache: mutate a copy, never the cached metadata.
        candidate = original.model_copy(
            update={"chunk": original.chunk.model_copy(update={"metadata": dict(original.chunk.metadata)})}
        )
        cand_text = candidate.chunk.text
        cand_clause = candidate.chunk.metadata.get("clause_id", "")
        cand_policy = candidate.chunk.metadata.get("policy_id", "")

        duplicate_index: int | None = None
        for idx, existing in enumerate(unique_chunks):
            sim = compute_text_similarity(cand_text, existing.chunk.text)
            if sim >= threshold:
                duplicate_index = idx
                logger.debug(
                    "Detected duplicate chunks (sim=%.2f): [%s %s] vs [%s %s]",
                    sim,
                    cand_clause,
                    cand_policy,
                    existing.chunk.metadata.get("clause_id"),
                    existing.chunk.metadata.get("policy_id"),
                )
                break

        if duplicate_index is None:
            # First time seeing this text: initialize merged_clauses
            candidate.chunk.metadata.setdefault(
                "merged_clauses", [(cand_clause, cand_policy)]
            )
            candidate.chunk.metadata["citation_tag"] = format_merged_citation_tag(
                candidate.chunk.metadata["merged_clauses"]
            )
            unique_chunks.append(candidate)
        else:
            # Merge with existing duplicate
            existing = unique_chunks[duplicate_index]
            # Compare priorities: determine survivor
            cand_prio = _get_policy_priority(candidate)
            exist_prio = _get_policy_priority(existing)

            survivor = candidate if cand_prio > exist_prio else existing
            merged_info = (cand_clause, cand_policy)
            existing_info = (
                existing.chunk.metadata.get("clause_id", ""),
                existing.chunk.metadata.get("policy_id", ""),
            )

            # Consolidate all merged clauses
            all_clauses = existing.chunk.metadata.get("merged_clauses", [existing_info])
            if merged_info not in all_clauses:
                all_clauses.append(merged_info)

            survivor.chunk.metadata["merged_clauses"] = all_clauses
            survivor.chunk.metadata["citation_tag"] = format_merged_citation_tag(all_clauses)
            unique_chunks[duplicate_index] = survivor

    return unique_chunks


__all__ = ["compute_text_similarity", "deduplicate_chunks", "format_merged_citation_tag"]
