
from app.compiler.concept_models import (
    ConceptNode,
    ConceptRelation
)


class ConceptGraphOptimizer:


    def __init__(self):

        # =================================================
        # Relation importance
        #
        # Strong semantic relations survive.
        # Weak relations are candidates for removal.
        # =================================================

        self.priority = {

            "is_a": 100,

            "requires": 90,
            "depends_on": 90,

            "used_to_train": 90,

            "uses": 80,

            "controls": 80,

            "causes": 80,

            "calculates": 80,

            "updates": 70,

            "part_of": 70,
            "belongs_to": 70,

            "trained_by": 60,
            "optimized_by": 60,

            "related_to": 10,

        }



    # =====================================================
    # Remove duplicate relations
    # =====================================================

    def remove_duplicates(
        self,
        relations: list[ConceptRelation]
    ):


        seen = set()

        result = []


        for relation in relations:


            key = (

                relation.source,

                relation.target,

                relation.relation

            )


            if key in seen:
                continue


            seen.add(key)

            result.append(
                relation
            )


        return result



    # =====================================================
    # REMOVE REDUNDANT RELATED EDGES
    #
    # Removes weak edges when concepts are already connected
    # through a strong semantic path.
    #
    # Example:
    #
    # A --is_a--> B
    #
    # A --used_to_train--> C
    #
    # B --related_to--> C
    #
    # The third edge is redundant.
    #
    # =====================================================

    def remove_redundant_related(
        self,
        relations: list[ConceptRelation]
    ):


        strong_graph = {}


        for relation in relations:


            if relation.relation == "related_to":
                continue


            strong_graph.setdefault(
                relation.source,
                []
            ).append(
                relation.target
            )


            strong_graph.setdefault(
                relation.target,
                []
            ).append(
                relation.source
            )



        def connected_by_strong_path(
            start,
            target,
            visited=None
        ):


            if visited is None:
                visited = set()


            if start == target:
                return True


            visited.add(start)



            for neighbour in strong_graph.get(
                start,
                []
            ):


                if neighbour in visited:
                    continue


                if connected_by_strong_path(
                    neighbour,
                    target,
                    visited
                ):

                    return True


            return False



        filtered = []



        for relation in relations:


            if relation.relation != "related_to":

                filtered.append(
                    relation
                )

                continue



            if connected_by_strong_path(
                relation.source,
                relation.target
            ):

                continue



            filtered.append(
                relation
            )


        return filtered


    # =====================================================
    # Calculate concept importance
    # =====================================================

    def calculate_importance(
        self,
        concepts: list[ConceptNode],
        relations: list[ConceptRelation]
    ):


        scores = {

            concept.id: 0.0

            for concept in concepts

        }



        for relation in relations:

            priority_multiplier = (

               self.priority.get(
                   relation.relation,
                   1
                )
                /
               100

            )


            weight = (

                relation.weight
                *
                relation.confidence
                *
                priority_multiplier


            )


            scores[
                relation.source
            ] += weight



            scores[
                relation.target
            ] += weight



        return scores



    # =====================================================
    # Optimize graph
    # =====================================================

    def optimize(
        self,
        concepts: list[ConceptNode],
        relations: list[ConceptRelation]
    ):


        optimized_relations = (
            self.remove_duplicates(
                relations
            )
        )


        optimized_relations = (
            self.remove_redundant_related(
                optimized_relations
            )
        )


        importance = (
            self.calculate_importance(
                concepts,
                optimized_relations
            )
        )


        return {

            "concepts": concepts,

            "relations": optimized_relations,

            "importance": importance

        }


   

   
    