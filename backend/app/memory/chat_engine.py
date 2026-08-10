from app.memory.query_processor import QueryProcessor
from app.memory.retriever import Retriever
from app.memory.answer_engine import AnswerEngine



class KnowledgeChatEngine:


    def __init__(
        self,
        index
    ):

        self.query_processor = QueryProcessor()

        self.retriever = Retriever(
            index
        )

        self.answer_engine = AnswerEngine()



    # =====================================================
    # Ask question
    # =====================================================

    def ask(
        self,
        question: str
    ):


        # --------------------------------
        # Query understanding
        # --------------------------------

        query = self.query_processor.process(
            question
        )



        # --------------------------------
        # Retrieval
        # --------------------------------

        result = self.retriever.retrieve(
            query["search_term"]
        )



        if result is None:

            return (
                "I don't know this yet."
            )



        # --------------------------------
        # Answer generation
        # --------------------------------

        return self.answer_engine.generate(

            knowledge=result["knowledge"],

            intent=query["intent"]

        )