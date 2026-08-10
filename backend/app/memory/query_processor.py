import re


class QueryProcessor:


    def process(
        self,
        query: str
    ):


        original = query


        text = (
            query
            .lower()
            .strip()
        )


        intent = "lookup"



        # ==========================================
        # WHAT IS
        # ==========================================

        if text.startswith(
            "what is "
        ):

            intent = "what_is"

            text = text.replace(
                "what is ",
                "",
                1
            )



        # ==========================================
        # WHAT DOES
        # ==========================================

        elif text.startswith(
            "what does "
        ):

            intent = "what_does"

            text = text.replace(
                "what does ",
                "",
                1
            )


            # remove action words at end

            text = re.sub(
                r"\s+(train|use|uses|do|does|make|create|produce|generate|calculate|calculate|work).*?$",
                "",
                text
            )



        # ==========================================
        # HOW DOES
        # ==========================================

        elif text.startswith(
            "how does "
        ):

            intent = "how_it_works"

            text = text.replace(
                "how does ",
                "",
                1
            )


            text = re.sub(
                r"\s+work.*?$",
                "",
                text
            )



        # ==========================================
        # WHY
        # ==========================================

        elif text.startswith(
            "why "
        ):

            intent = "why"

            text = text.replace(
                "why ",
                "",
                1
            )


            text = re.sub(
                r"^(is|are|was|were)\s+",
                "",
                text
            )


            text = re.sub(
                r"\s+(important|useful|needed|necessary|required).*?$",
                "",
                text
            )



        # ==========================================
        # FINAL CLEAN
        # ==========================================

        text = text.strip(
            " ?."
        )


        return {

            "original": original,

            "intent": intent,

            "search_term": text

        }