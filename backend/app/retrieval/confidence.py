"""
Dynamic confidence: how good a match must be depends on how much was uploaded.

The more text an AI has, the easier it is for an unrelated chunk to look
similar by chance, so the cut-off rises with the number of chunks. A small AI
accepts matches that would be too weak in a large one.

The numbers were measured with BAAI/bge-small-en-v1.5 on real articles and
questions. Measure them again if the embedding model changes.
"""

import math

BASE = 0.58
GROWTH = 0.01

# Chunks slightly below the cut-off still often hold part of the answer.
MARGIN = 0.05


def confidence_cutoff(chunk_count: int) -> float:
    return BASE + GROWTH * math.log(max(chunk_count, 1))


def assess(chunks: list[dict], chunk_count: int) -> dict:
    """
    Rate the best match. A low level does not block the question, because
    questions like "What is this about?" never match any single chunk well.
    """
    cutoff = confidence_cutoff(chunk_count)
    score = max((chunk["retrieval_score"] for chunk in chunks), default=0.0)

    return {
        "level": "high" if score >= cutoff else "low",
        "score": round(score, 3),
        "cutoff": round(cutoff, 3)
    }


def drop_weak_chunks(chunks: list[dict], chunk_count: int) -> list[dict]:
    """Remove weak chunks, but only when there is a good match to rely on."""
    if assess(chunks, chunk_count)["level"] == "low":
        return chunks

    minimum = confidence_cutoff(chunk_count) - MARGIN

    return [
        chunk for chunk in chunks
        if chunk["retrieval_score"] >= minimum
    ]
