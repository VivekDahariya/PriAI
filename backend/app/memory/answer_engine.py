from app.memory.answer_verbalizer import AnswerVerbalizer


class AnswerEngine:


    def __init__(self):

        self.verbalizer = AnswerVerbalizer()


    # =====================================================
    # Generate answer
    #
    # AnswerEngine coordinates answer rendering.
    #
    # Semantic interpretation is handled by AnswerPlanner.
    # Language realization is handled by AnswerVerbalizer.
    # =====================================================

    def generate(
        self,
        plan,
        intent="lookup"
    ):

        if plan is None:

            return (
                "I don't know this yet."
            )


        return self.verbalizer.verbalize(

            plan=plan,

            intent=intent

        )