from app.compiler.concept_models import (
    ConceptNode,
    ConceptRelation
)


class GraphReasoner:

    # =====================================================
    # GRAPH REASONER
    #
    # Provides deterministic reasoning over the compiled
    # concept graph.
    #
    # Current capabilities:
    #
    # 1. Direct relation lookup
    # 2. One-hop reasoning
    # 3. Multi-hop path discovery
    # 4. Direction-aware traversal
    # 5. Maximum depth protection
    # 6. Duplicate path prevention
    #
    # No LLM / embeddings are used here.
    # =====================================================

    def __init__(
        self,
        concepts: list[ConceptNode],
        relations: list[ConceptRelation]
    ):

        self.concepts = concepts

        self.relations = relations

        # -------------------------------------------------
        # Fast concept lookup
        # -------------------------------------------------

        self.concept_by_id = {

            concept.id: concept

            for concept in concepts

        }

        # -------------------------------------------------
        # Build outgoing graph
        #
        # Direction is preserved.
        #
        # A --uses--> B
        #
        # is stored as:
        #
        # A -> (uses, B)
        # -------------------------------------------------

        self.outgoing = {}

        for relation in relations:

            self.outgoing.setdefault(
                relation.source,
                []
            ).append(
                relation
            )

    # =====================================================
    # FIND CONCEPT
    # =====================================================

    def get_concept(
        self,
        concept_id: str
    ):

        return self.concept_by_id.get(
            concept_id
        )

    # =====================================================
    # FIND DIRECT RELATIONS
    #
    # Example:
    #
    # Gradient Descent
    #       |
    #       | used_to_train
    #       ↓
    # machine learning
    #
    # find_relation(
    #     "C1",
    #     "used_to_train"
    # )
    #
    # returns the relation(s).
    # =====================================================

    def find_relation(
        self,
        source_id: str,
        relation: str,
        target_id: str | None = None
    ):

        results = []

        for edge in self.outgoing.get(
            source_id,
            []
        ):

            if edge.relation != relation:
                continue

            if (
                target_id is not None
                and
                edge.target != target_id
            ):
                continue

            results.append(
                edge
            )

        return results

    # =====================================================
    # FIND ALL OUTGOING RELATIONS
    # =====================================================

    def get_outgoing(
        self,
        source_id: str
    ):

        return list(
            self.outgoing.get(
                source_id,
                []
            )
        )

    # =====================================================
    # FIND PATHS
    #
    # Finds directed paths:
    #
    # A → B → C
    #
    # Example:
    #
    # find_paths("C1", "C3")
    #
    # returns:
    #
    # [
    #     [
    #         relation(C1 -> C2),
    #         relation(C2 -> C3)
    #     ]
    # ]
    #
    # =====================================================

    def find_paths(
        self,
        source_id: str,
        target_id: str,
        max_depth: int = 3
    ):

        if source_id not in self.concept_by_id:
            return []

        if target_id not in self.concept_by_id:
            return []

        if source_id == target_id:
            return []

        paths = []

        # -------------------------------------------------
        # Depth-first search
        # -------------------------------------------------

        def dfs(
            current_id,
            current_path,
            visited
        ):

            if len(current_path) >= max_depth:

                return

            for relation in self.outgoing.get(
                current_id,
                []
            ):

                next_id = relation.target

                # -----------------------------------------
                # Prevent cycles
                # -----------------------------------------

                if next_id in visited:
                    continue

                next_path = (
                    current_path
                    +
                    [relation]
                )

                # -----------------------------------------
                # Target reached
                # -----------------------------------------

                if next_id == target_id:

                    paths.append(
                        next_path
                    )

                    continue

                # -----------------------------------------
                # Continue traversal
                # -----------------------------------------

                dfs(
                    next_id,
                    next_path,
                    visited | {next_id}
                )

        dfs(
            source_id,
            [],
            {source_id}
        )

        return paths

    # =====================================================
    # REASON
    #
    # High-level reasoning interface.
    #
    # Cases:
    #
    # 1. source + relation
    #
    #    "What does Gradient Descent train?"
    #
    # 2. source + target
    #
    #    "How are A and B connected?"
    #
    # 3. source only
    #
    #    Return its outgoing knowledge.
    #
    # =====================================================

    def reason(
        self,
        source_id: str,
        target_id: str | None = None,
        relation: str | None = None,
        max_depth: int = 3
    ):

        # -------------------------------------------------
        # Validate source
        # -------------------------------------------------

        if source_id not in self.concept_by_id:

            return {
                "found": False,
                "type": "not_found",
                "paths": []
            }

        # -------------------------------------------------
        # Direct relation query
        # -------------------------------------------------

        if relation is not None:

            direct = self.find_relation(
                source_id=source_id,
                relation=relation,
                target_id=target_id
            )

            return {

                "found": bool(direct),

                "type": "direct_relation",

                "paths": [
                    [edge]
                    for edge in direct
                ]

            }

        # -------------------------------------------------
        # Source → target query
        # -------------------------------------------------

        if target_id is not None:

            paths = self.find_paths(
                source_id=source_id,
                target_id=target_id,
                max_depth=max_depth
            )

            return {

                "found": bool(paths),

                "type": "path",

                "paths": paths

            }

        # -------------------------------------------------
        # Source-only query
        # -------------------------------------------------

        outgoing = self.get_outgoing(
            source_id
        )

        return {

            "found": bool(outgoing),

            "type": "outgoing",

            "paths": [
                [edge]
                for edge in outgoing
            ]

        }