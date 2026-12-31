class HybridRanker:
    """
    Ranks chunks by how similar they are to the question, with a small bonus
    for chunks that the concept graph links to it.
    """

    # Large enough to decide between close matches, too small to lift an
    # unrelated chunk above a good one.
    CONCEPT_BONUS = 0.06

    def calculate_score(self, item: dict) -> float:
        return min(
            1.0,
            (item.get("vector_score") or 0)
            + self.CONCEPT_BONUS * (item.get("concept_score") or 0)
        )

    def rank(self, results: list[dict]) -> list[dict]:
        for item in results:
            item["retrieval_score"] = self.calculate_score(item)

        # Equal scores are ordered by position in the documents, so the same
        # question always gives the same order.
        results.sort(
            key=lambda item: (
                -item["retrieval_score"],
                item.get("source") or "",
                item.get("chunk") or 0,
                item.get("text") or ""
            )
        )

        return results
