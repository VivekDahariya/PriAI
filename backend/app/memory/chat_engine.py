from app.memory.query_processor import QueryProcessor
from app.memory.retriever import Retriever
from app.memory.answer_planner import AnswerPlanner
from app.memory.answer_verbalizer import AnswerVerbalizer

from app.reasoning.graph_reasoner import GraphReasoner


class KnowledgeChatEngine:

    def __init__(
        self,
        index,
        concepts,
        relations
    ):

        self.query_processor = QueryProcessor()

        self.retriever = Retriever(
            index
        )

        self.planner = AnswerPlanner()

        self.verbalizer = AnswerVerbalizer()

        self.reasoner = GraphReasoner(
            concepts,
            relations
        )

        self.concepts = concepts

        self.relations = relations

        self.concept_ids = {

            concept.name.lower():
                concept.id

            for concept in concepts

        }


    def ask(
        self,
        question: str
    ):

        query = self.query_processor.process(
            question
        )


        result = self.retriever.retrieve(
            query["search_term"]
        )


        if result is None:

            return (
                "I don't know this yet."
            )


        plan = self.planner.build(

            result["knowledge"],

            intent=query["intent"]

        )


        return self.verbalizer.verbalize(

            plan,

            intent=query["intent"]

        )