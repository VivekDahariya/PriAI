from sentence_transformers import SentenceTransformer

from app.retrieval.ranker import HybridRanker
from app.retrieval.graph_retriever import GraphRetriever
from app.retrieval.concept_retriever import ConceptRetriever

from app.compiler.concept_extractor import ConceptExtractor

from app.storage.chroma import ChromaVectorStore


class RetrievalService:

    def __init__(self):

        self.embedding_model = SentenceTransformer(
            "BAAI/bge-small-en-v1.5"
        )

        self.graph = GraphRetriever()

        self.ranker = HybridRanker()

        self.extractor = ConceptExtractor()

        self.concept_retriever = ConceptRetriever()


    # ---------------------------------------------------------
    # Vector score
    # ---------------------------------------------------------

    def calculate_vector_score(
        self,
        distance
    ):

        if distance is None:

            return 0


        return max(
            0,
            1 - distance
        )


    # ---------------------------------------------------------
    # Graph score
    # ---------------------------------------------------------

    def calculate_graph_score(
        self,
        weight,
        confidence
    ):

        if weight is None:

            return 0


        if confidence is None:

            confidence = 1.0


        return (
            weight *
            confidence
        )


    # ---------------------------------------------------------
    # Retrieve
    # ---------------------------------------------------------

    def retrieve(
        self,
        ai_id: str,
        question: str,
        top_k: int = 10
    ):

        store = ChromaVectorStore(
            ai_id
        )


        # =====================================================
        # 1. Concept Retrieval
        # =====================================================

        query_concepts = self.extractor.extract(
            question
        )


        concept_results = (
            self.concept_retriever.retrieve(

                ai_id=ai_id,

                query_concepts=query_concepts

            )
        )


        concept_unit_ids = [

            result["knowledge_unit_id"]

            for result in concept_results

            if result.get(
                "knowledge_unit_id"
            )

        ]


        concept_chunks = []


        if concept_unit_ids:

            concept_chunks = (
                store.get_by_knowledge_units(

                    concept_unit_ids

                )
            )


        # Build lookup for concept metadata

        concept_metadata = {

            result["knowledge_unit_id"]:
                result

            for result in concept_results

            if result.get(
                "knowledge_unit_id"
            )

        }


        # =====================================================
        # 2. Vector Retrieval
        # =====================================================

        query_embedding = (
            self.embedding_model.encode(

                question

            ).tolist()
        )


        vector_results = store.search(

            query_embedding=query_embedding,

            top_k=top_k

        )


        # Work on a mutable result list

        results = list(
            vector_results
        )


        # =====================================================
        # 3. Merge Concept + Vector Results
        # =====================================================

        existing_units = {

            result.get(
                "knowledge_unit_id"
            )

            for result in results

            if result.get(
                "knowledge_unit_id"
            )

        }


        for chunk in concept_chunks:

            knowledge_unit_id = (
                chunk.get(
                    "knowledge_unit_id"
                )
            )


            concept_info = (
                concept_metadata.get(
                    knowledge_unit_id,
                    {}
                )
            )


            if knowledge_unit_id in existing_units:

                # Enrich existing vector result

                for result in results:

                    if (
                        result.get(
                            "knowledge_unit_id"
                        )
                        ==
                        knowledge_unit_id
                    ):

                        result[
                            "concept_score"
                        ] = concept_info.get(
                            "concept_score",
                            0
                        )

                        result[
                            "matched_concepts"
                        ] = concept_info.get(
                            "matched_concepts",
                            []
                        )

                        result[
                            "concept_relation"
                        ] = concept_info.get(
                            "relation"
                        )

                        break

                continue


            results.append(

                {

                    "text":
                        chunk.get(
                            "text",
                            ""
                        ),

                    "metadata":
                        {

                            "source":
                                chunk.get(
                                    "source"
                                ),

                            "chunk":
                                chunk.get(
                                    "chunk"
                                ),

                            "knowledge_unit_id":
                                knowledge_unit_id,

                            "hkr_node":
                                chunk.get(
                                    "hkr_node_id"
                                )

                        },

                    # Concept retrieval is already
                    # a strong semantic signal.

                    "distance":
                        0.20,

                    "vector_score":
                        0.80,

                    "hkr_node_id":
                        chunk.get(
                            "hkr_node_id"
                        ),

                    "knowledge_unit_id":
                        knowledge_unit_id,

                    "concept_score":
                        concept_info.get(
                            "concept_score",
                            0
                        ),

                    "matched_concepts":
                        concept_info.get(
                            "matched_concepts",
                            []
                        ),

                    "concept_relation":
                        concept_info.get(
                            "relation"
                        )

                }

            )


        # =====================================================
        # 4. HKR Graph Expansion
        # =====================================================

        node_ids = []


        for result in results:

            node_id = result.get(
                "hkr_node_id"
            )


            if node_id:

                node_ids.append(
                    node_id
                )


        # Remove duplicates while preserving order

        node_ids = list(
            dict.fromkeys(
                node_ids
            )
        )


        expanded_nodes = []


        if node_ids:

            expanded_nodes = self.graph.expand(

                ai_id=ai_id,

                node_ids=node_ids,

                hops=2,

                max_nodes=15

            )


        expanded_node_ids = [

            node["node_id"]

            for node in expanded_nodes

            if node.get(
                "node_id"
            )

        ]


        graph_chunks = []


        if expanded_node_ids:

            graph_chunks = (
                store.get_by_hkr_nodes(

                    expanded_node_ids

                )
            )


        # =====================================================
        # 5. Convert Vector + Concept Results
        # =====================================================

        retrieved = []

        existing_nodes = set()


        for result in results:

            node_id = result.get(
                "hkr_node_id"
            )


            if node_id:

                existing_nodes.add(
                    node_id
                )


            metadata = result.get(
                "metadata",
                {}
            )


            vector_score = (
                result.get(
                    "vector_score"
                )
            )


            if vector_score is None:

                vector_score = (
                    self.calculate_vector_score(

                        result.get(
                            "distance"
                        )

                    )
                )


            concept_score = result.get(
                "concept_score",
                0
            )


            graph_score = result.get(
                "graph_score",
                0
            )


            # Hybrid retrieval score.
            #
            # Concept results get a meaningful score
            # instead of being treated as plain vector hits.

            retrieval_score = max(

                vector_score,

                concept_score,

                graph_score

            )


            retrieved.append(

                {

                    "text":
                        result.get(
                            "text",
                            ""
                        ),

                    "source":
                        metadata.get(
                            "source"
                        ),

                    "chunk":
                        metadata.get(
                            "chunk"
                        ),

                    "distance":
                        result.get(
                            "distance"
                        ),

                    "knowledge_unit_id":
                        result.get(
                            "knowledge_unit_id"
                        ),

                    "hkr_node_id":
                        node_id,

                    "vector_score":
                        vector_score,

                    "concept_score":
                        concept_score,

                    "matched_concepts":
                        result.get(
                            "matched_concepts",
                            []
                        ),

                    "concept_relation":
                        result.get(
                            "concept_relation"
                        ),

                    "graph_score":
                        graph_score,

                    "retrieval_score":
                        retrieval_score,

                    "from_graph":
                        False

                }

            )


        # =====================================================
        # 6. Graph Results
        # =====================================================

        for chunk in graph_chunks:

            node_id = chunk.get(
                "hkr_node_id"
            )


            if not node_id:

                continue


            if node_id in existing_nodes:

                continue


            graph_metadata = next(

                (

                    node

                    for node in expanded_nodes

                    if node.get(
                        "node_id"
                    ) == node_id

                ),

                {}

            )


            graph_score = (
                self.calculate_graph_score(

                    graph_metadata.get(
                        "weight"
                    ),

                    graph_metadata.get(
                        "confidence"
                    )

                )
            )


            retrieved.append(

                {

                    "text":
                        chunk.get(
                            "text",
                            ""
                        ),

                    "source":
                        chunk.get(
                            "source"
                        ),

                    "chunk":
                        chunk.get(
                            "chunk"
                        ),

                    "knowledge_unit_id":
                        chunk.get(
                            "knowledge_unit_id"
                        ),

                    "distance":
                        None,

                    "hkr_node_id":
                        node_id,

                    "vector_score":
                        0,

                    "concept_score":
                        0,

                    "graph_relation":
                        graph_metadata.get(
                            "relation"
                        ),

                    "graph_weight":
                        graph_metadata.get(
                            "weight"
                        ),

                    "graph_confidence":
                        graph_metadata.get(
                            "confidence"
                        ),

                    "graph_score":
                        graph_score,

                    "retrieval_score":
                        graph_score,

                    "from_graph":
                        True,

                    "graph_context":
                        expanded_nodes

                }

            )


            existing_nodes.add(
                node_id
            )


        # =====================================================
        # 7. Final Hybrid Ranking
        # =====================================================

        return self.ranker.rank(

            retrieved

        )