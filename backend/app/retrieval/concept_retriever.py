from app.compiler.concept_store import ConceptStore
from app.compiler.concept_relation_store import ConceptRelationStore


class ConceptRetriever:

    def __init__(self):

        self.concepts = ConceptStore()

        self.relations = ConceptRelationStore()


    # ---------------------------------------------------------
    # Helpers
    # ---------------------------------------------------------

    def _normalize(
        self,
        value
    ):

        if value is None:

            return ""

        return " ".join(

            str(value)
            .lower()
            .strip()
            .split()

        )


    def _tokenize(
        self,
        value
    ):

        normalized = self._normalize(
            value
        )

        if not normalized:

            return set()

        return set(
            normalized.split()
        )


    def _similarity(
        self,
        query,
        candidate
    ):

        query_normalized = self._normalize(
            query
        )

        candidate_normalized = self._normalize(
            candidate
        )


        if not query_normalized or not candidate_normalized:

            return 0


        # Exact match

        if query_normalized == candidate_normalized:

            return 1.0


        # Substring match

        if query_normalized in candidate_normalized:

            return 0.85


        if candidate_normalized in query_normalized:

            return 0.80


        # Token overlap

        query_tokens = self._tokenize(
            query
        )

        candidate_tokens = self._tokenize(
            candidate
        )


        if not query_tokens or not candidate_tokens:

            return 0


        overlap = (
            len(
                query_tokens &
                candidate_tokens
            )
            /
            len(query_tokens)
        )


        if overlap >= 0.75:

            return 0.75


        if overlap >= 0.50:

            return 0.65


        if overlap >= 0.30:

            return 0.55


        return 0


    def _resolve_concept_endpoint(
        self,
        endpoint,
        concept_map,
        concept_id_map
    ):

        if endpoint is None:

            return None


        # Already a concept ID

        if endpoint in concept_id_map:

            return endpoint


        endpoint_normalized = self._normalize(
            endpoint
        )


        if not endpoint_normalized:

            return None


        # Exact concept-name match

        exact = concept_map.get(
            endpoint_normalized
        )


        if exact:

            return exact["id"]


        # Relation endpoints in the HKR can be names such as:
        #
        # "Gradient Descent"
        #
        # while the actual stored concept may be:
        #
        # "Neural Networks are trained using Gradient Descent"
        #
        # Therefore resolve by containment / token overlap.

        best_id = None
        best_score = 0


        for name, concept in concept_map.items():

            score = self._similarity(
                endpoint_normalized,
                name
            )


            if score > best_score:

                best_score = score

                best_id = concept["id"]


        if best_score >= 0.55:

            return best_id


        return None


    # ---------------------------------------------------------
    # Main Retrieval
    # ---------------------------------------------------------

    def retrieve(
        self,
        ai_id: str,
        query_concepts: list[str]
    ):

        concepts = self.concepts.load(
            ai_id
        )

        relations = self.relations.load(
            ai_id
        )


        # -----------------------------------------------------
        # Normalize stored concepts
        # -----------------------------------------------------

        concept_map = {}

        concept_id_map = {}


        for concept in concepts:

            if isinstance(
                concept,
                dict
            ):

                concept_id = concept.get(
                    "id"
                )

                name = concept.get(
                    "name"
                )

                chunk_ids = concept.get(
                    "chunk_ids",
                    []
                )

            else:

                concept_id = concept.id

                name = concept.name

                chunk_ids = concept.chunk_ids


            if not concept_id or not name:

                continue


            normalized = {

                "id": concept_id,

                "name": name,

                "chunk_ids": chunk_ids

            }


            concept_map[
                self._normalize(name)
            ] = normalized


            concept_id_map[
                concept_id
            ] = normalized


        # -----------------------------------------------------
        # Direct concept matching
        # -----------------------------------------------------

        matched_concepts = set()

        matched_scores = {}

        matched_names = {}


        for query in query_concepts:

            if not query:

                continue


            best_concept_id = None

            best_score = 0


            for name, concept in concept_map.items():

                score = self._similarity(
                    query,
                    name
                )


                if score > best_score:

                    best_score = score

                    best_concept_id = concept["id"]


            if (
                best_concept_id
                and
                best_score >= 0.55
            ):

                matched_concepts.add(
                    best_concept_id
                )


                matched_scores[
                    best_concept_id
                ] = max(

                    matched_scores.get(
                        best_concept_id,
                        0
                    ),

                    best_score

                )


                matched_names[
                    best_concept_id
                ] = concept_id_map[
                    best_concept_id
                ]["name"]


        # -----------------------------------------------------
        # Resolve all HKR relation endpoints
        #
        # Important:
        # relation source/target may be either:
        #
        #   concept ID
        #
        # or:
        #
        #   concept name
        #
        # -----------------------------------------------------

        normalized_relations = []


        for relation in relations:

            if isinstance(
                relation,
                dict
            ):

                raw_source = relation.get(
                    "source"
                )

                raw_target = relation.get(
                    "target"
                )

                weight = relation.get(
                    "weight",
                    1.0
                )

                confidence = relation.get(
                    "confidence",
                    1.0
                )

                relation_name = relation.get(
                    "relation"
                )

            else:

                raw_source = relation.source

                raw_target = relation.target

                weight = relation.weight

                confidence = relation.confidence

                relation_name = relation.relation


            source_id = self._resolve_concept_endpoint(

                raw_source,

                concept_map,

                concept_id_map

            )


            target_id = self._resolve_concept_endpoint(

                raw_target,

                concept_map,

                concept_id_map

            )


            normalized_relations.append(

                {

                    "source_id":
                        source_id,

                    "target_id":
                        target_id,

                    "source_raw":
                        raw_source,

                    "target_raw":
                        raw_target,

                    "relation":
                        relation_name,

                    "weight":
                        weight,

                    "confidence":
                        confidence

                }

            )


        # -----------------------------------------------------
        # Relation expansion
        # -----------------------------------------------------

        expanded_concepts = set(
            matched_concepts
        )

        relation_scores = {}

        relation_names = {}


        for relation in normalized_relations:

            source_id = relation[
                "source_id"
            ]

            target_id = relation[
                "target_id"
            ]


            relation_strength = (

                relation["weight"]

                *

                relation["confidence"]

            )


            # Forward expansion

            if (
                source_id
                and
                source_id in matched_concepts
                and
                target_id
            ):

                expanded_concepts.add(
                    target_id
                )


                relation_scores[
                    target_id
                ] = max(

                    relation_scores.get(
                        target_id,
                        0
                    ),

                    relation_strength

                )


                relation_names[
                    target_id
                ] = relation[
                    "relation"
                ]


            # Reverse expansion
            #
            # This is important for questions like:
            #
            # "What optimization method is used
            #  for training neural networks?"
            #
            # where the useful relation may be represented
            # in the opposite direction.

            if (
                target_id
                and
                target_id in matched_concepts
                and
                source_id
            ):

                expanded_concepts.add(
                    source_id
                )


                relation_scores[
                    source_id
                ] = max(

                    relation_scores.get(
                        source_id,
                        0
                    ),

                    relation_strength

                )


                relation_names[
                    source_id
                ] = relation[
                    "relation"
                ]


        # -----------------------------------------------------
        # Second relation pass
        #
        # This allows:
        #
        # Neural Networks
        #       ↓ trained_by
        # Gradient Descent
        #       ↓ requires
        # Learning Rate
        #
        # to propagate one additional concept hop.
        # -----------------------------------------------------

        first_expansion = set(
            expanded_concepts
        )


        for relation in normalized_relations:

            source_id = relation[
                "source_id"
            ]

            target_id = relation[
                "target_id"
            ]


            relation_strength = (

                relation["weight"]

                *

                relation["confidence"]

            )


            if (
                source_id
                and
                source_id in first_expansion
                and
                target_id
            ):

                expanded_concepts.add(
                    target_id
                )


                relation_scores[
                    target_id
                ] = max(

                    relation_scores.get(
                        target_id,
                        0
                    ),

                    relation_strength * 0.9

                )


                relation_names[
                    target_id
                ] = relation[
                    "relation"
                ]


            if (
                target_id
                and
                target_id in first_expansion
                and
                source_id
            ):

                expanded_concepts.add(
                    source_id
                )


                relation_scores[
                    source_id
                ] = max(

                    relation_scores.get(
                        source_id,
                        0
                    ),

                    relation_strength * 0.9

                )


                relation_names[
                    source_id
                ] = relation[
                    "relation"
                ]


        # -----------------------------------------------------
        # Collect knowledge units
        # -----------------------------------------------------

        results = []

        seen_chunks = set()


        # Best matches first, so a chunk keeps its strongest concept and the
        # order never changes between runs.
        ordered_concepts = sorted(
            expanded_concepts,
            key=lambda concept_id: (
                -max(
                    matched_scores.get(concept_id, 0),
                    relation_scores.get(concept_id, 0)
                ),
                concept_id
            )
        )

        for concept_id in ordered_concepts:

            concept = concept_id_map.get(
                concept_id
            )


            if concept is None:

                continue


            concept_score = max(

                matched_scores.get(
                    concept_id,
                    0
                ),

                relation_scores.get(
                    concept_id,
                    0
                )

            )


            for chunk_id in concept[
                "chunk_ids"
            ]:

                if chunk_id in seen_chunks:

                    continue


                seen_chunks.add(
                    chunk_id
                )


                results.append(

                    {

                        "knowledge_unit_id":
                            chunk_id,

                        "concept_score":
                            concept_score,

                        "matched_concepts":
                            [
                                concept["name"]
                            ],

                        "relation":
                            relation_names.get(
                                concept_id
                            )

                    }

                )


        return results
