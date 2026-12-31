from collections.abc import Callable

from app.compiler.models import (
    CompiledKnowledge,
    KnowledgeUnit,
    MetadataDictionary
)
from app.compiler.coreference_resolver import CoreferenceResolver
from app.compiler.relation_builder import RelationBuilder
from app.compiler.concept_builder import ConceptBuilder
from app.compiler.concept_relation_builder import ConceptRelationBuilder
from app.compiler.concept_extractor import ConceptExtractor
from app.compiler.concept_graph_optimizer import ConceptGraphOptimizer
from app.hkr.manager import HKRManager
from app.hkr.dictionary import KnowledgeDictionary
from app.compiler.coreference_resolver import CoreferenceResolver

class KnowledgeCompiler:

    def __init__(self):

        self.dictionary = KnowledgeDictionary()

        self.relation_builder = RelationBuilder()

        self.concept_builder = ConceptBuilder()

        self.extractor = ConceptExtractor()

        self.concept_relation_builder = ConceptRelationBuilder()

        self.graph_optimizer = ConceptGraphOptimizer()

        self.coreference_resolver = CoreferenceResolver()

    def compile(

        self,

        document_name: str,

        chunks: list[str],

        locations: list[tuple[list[dict], dict]] | None = None,

        first_unit: int = 1,

        tree: HKRManager | None = None,

        document_metadata: dict | None = None,

        on_chunk: Callable[[int], None] | None = None

    ):

        if tree is None:
            tree = HKRManager()

        document = tree.create_document(
            document_name,
            document_metadata
        )

        units = []

        # reset concept index
        self.concept_builder = ConceptBuilder()

        group_nodes = {}

        for i, chunk in enumerate(chunks):

            if on_chunk:
                on_chunk(i)

            # A chunk stores only what its groups do not already say. Those
            # are a chapter, a page or a sheet, from large to small. Files
            # without groups put chunks directly under the document.
            groups, place = locations[i] if locations else ([], {})
            parent_id = document.root_node

            for group in groups:

                key = (parent_id, *group.items())

                if key not in group_nodes:

                    group_nodes[key] = tree.add_child(
                        parent_id=parent_id,
                        level=next(iter(group)),
                        metadata=group
                    )

                parent_id = group_nodes[key].id

            chunk_node = tree.add_child(
                parent_id=parent_id,
                level="chunk",
                metadata={"chunk": i, **place}
            )

            encoded_metadata = self.dictionary.encode_metadata(
                {
                    "document": document_name,
                    **{key: value for group in groups for key, value in group.items()},
                    **place
                }
            )

            concepts = self.extractor.extract(

                chunk

            )

            unit = KnowledgeUnit(

                id=f"KU{first_unit + i}",

                text=chunk,

                hkr_node_id=chunk_node.id,

                parent_id=parent_id,

                level="chunk",

                metadata=encoded_metadata,

                concepts=concepts

            )

            units.append(

                unit

            )

            self.concept_builder.add_concepts(

                chunk_id=unit.id,

                concepts=unit.concepts

            )

        relations = self.relation_builder.build(

            units

        )

        concepts = self.concept_builder.build()


        concept_relations = self.concept_relation_builder.build(

            concepts,

            units

        )


        optimized_graph = self.graph_optimizer.optimize(

            concepts=concepts,

            relations=concept_relations

        )


        concept_relations = optimized_graph["relations"]


        return CompiledKnowledge(

            document=document,

            hierarchy=tree.nodes,

            dictionary=MetadataDictionary(

                word_to_id=self.dictionary.word_to_id,

                id_to_word=self.dictionary.id_to_word

            ),

            units=units,

            relations=relations,

            concepts=concepts,

            concept_relations=concept_relations

        )



