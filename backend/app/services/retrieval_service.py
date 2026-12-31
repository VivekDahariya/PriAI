from app.embeddings.model import load_embedding_model

from app.retrieval.confidence import assess, drop_weak_chunks
from app.retrieval.ranker import HybridRanker
from app.retrieval.graph_retriever import GraphRetriever
from app.retrieval.concept_retriever import ConceptRetriever

from app.compiler.concept_extractor import ConceptExtractor

from app.storage.chroma import ChromaVectorStore

# About three pages. The model can read a file like that as a whole.
SHORT_FILE_CHUNKS = 8


class RetrievalService:

    def __init__(self):

        self.embedding_model = load_embedding_model()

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


        # ChromaDB returns squared distances between unit vectors,
        # so this is the cosine similarity.
        return max(
            0,
            1 - distance / 2
        )


    # ---------------------------------------------------------
    # Retrieve
    # ---------------------------------------------------------

    def retrieve(
        self,
        ai_id: str,
        question: str,
        top_k: int = 10
    ) -> list[dict]:

        chunks, _ = self.retrieve_with_confidence(
            ai_id,
            question,
            top_k
        )

        return chunks


    def retrieve_with_confidence(
        self,
        ai_id: str,
        question: str,
        top_k: int = 10
    ):

        store = ChromaVectorStore(
            ai_id
        )


        query_embedding = (
            self.embedding_model.encode(

                question

            ).tolist()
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
                    concept_unit_ids,
                    query_embedding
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

                            "page": chunk.get("page"),

                            "last_page": chunk.get("last_page"),

                            "chapter": chunk.get("chapter"),

                            "name": chunk.get("name"),

                            "sheet": chunk.get("sheet"),

                            "row": chunk.get("row"),

                            "last_row": chunk.get("last_row"),

                            "knowledge_unit_id":
                                knowledge_unit_id,

                            "hkr_node":
                                chunk.get(
                                    "hkr_node_id"
                                )

                        },

                    "distance":
                        chunk.get(
                            "distance"
                        ),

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
                    expanded_node_ids,
                    query_embedding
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

                    "page": metadata.get("page"),

                    "last_page": metadata.get("last_page"),

                    "chapter": metadata.get("chapter"),

                    "name": metadata.get("name"),

                    "sheet": metadata.get("sheet"),

                    "row": metadata.get("row"),

                    "last_row": metadata.get("last_row"),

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

                    "page": chunk.get("page"),

                    "last_page": chunk.get("last_page"),

                    "chapter": chunk.get("chapter"),

                    "name": chunk.get("name"),

                    "sheet": chunk.get("sheet"),

                    "row": chunk.get("row"),

                    "last_row": chunk.get("last_row"),

                    "knowledge_unit_id":
                        chunk.get(
                            "knowledge_unit_id"
                        ),

                    "distance":
                        chunk.get(
                            "distance"
                        ),

                    "hkr_node_id":
                        node_id,

                    "vector_score":
                        self.calculate_vector_score(
                            chunk.get(
                                "distance"
                            )
                        ),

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

        ranked = self.ranker.rank(
            retrieved
        )

        chunk_count = store.count()

        return (
            self._with_whole_short_file(
                store,
                query_embedding,
                drop_weak_chunks(ranked, chunk_count)
            ),
            assess(ranked, chunk_count)
        )


    def _with_whole_short_file(
        self,
        store: ChromaVectorStore,
        query_embedding: list[float],
        chunks: list[dict]
    ) -> list[dict]:
        """
        If the best match is from a short file, use all of that file.

        In a letter or a certificate, the date or the name stands alone in
        another part than the one that looks most like the question.
        """

        source = chunks[0].get("source") if chunks else None

        if not source:
            return chunks

        known = {chunk["knowledge_unit_id"]: chunk for chunk in chunks}

        whole = [
            {
                **chunk,
                "vector_score": self.calculate_vector_score(chunk["distance"]),
                "concept_score": 0,
                "from_graph": False,
                **known.get(chunk["knowledge_unit_id"], {}),
                "is_whole_file": True
            }
            for chunk in store.get_short_file(source, query_embedding, SHORT_FILE_CHUNKS)
        ]

        used = {chunk["knowledge_unit_id"] for chunk in whole}

        return self.ranker.rank(whole) + [
            chunk for chunk in chunks if chunk["knowledge_unit_id"] not in used
        ]
