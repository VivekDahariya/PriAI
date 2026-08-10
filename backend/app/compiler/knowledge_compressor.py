from app.compiler.concept_models import (
    ConceptNode,
    ConceptRelation
)



class KnowledgeCompressor:


    def __init__(self):

        self.strong_relations = {

            "is_a",

            "used_to_train",

            "uses",

            "controls",

            "causes",

            "calculates",

            "requires",

            "depends_on",

        }



    def compress(
        self,
        concepts: list[ConceptNode],
        relations: list[ConceptRelation]
    ):


        concept_map = {

            c.id: c

            for c in concepts

        }


        memory = {}


        for concept in concepts:


            memory[concept.id] = {

                "concept": concept.name,

                "types": [],

                "relationships": {},

            }



        for relation in relations:


            if relation.relation not in self.strong_relations:
                continue



            source = memory.get(
                relation.source
            )

            target = concept_map.get(
                relation.target
            )


            if (
                source is None
                or
                target is None
            ):
                continue



            if relation.relation == "is_a":

                source["types"].append(
                    target.name
                )


            else:

                source["relationships"].setdefault(
                    relation.relation,
                    []
                ).append(
                    {
                         "id": target.id,
                         "name": target.name
                     }

                )



        return memory

