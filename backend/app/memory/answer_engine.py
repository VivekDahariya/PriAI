class AnswerEngine:


    # =====================================================
    # Generate answer
    # =====================================================

    def generate(
        self,
        knowledge,
        intent="lookup"
    ):


        if knowledge is None:

            return (
                "I don't know this yet."
            )


        concept = knowledge["concept"]


        relationships = (
            knowledge.get(
                "relationships",
                {}
            )
        )


        types = (
            knowledge.get(
                "types",
                []
            )
        )


        # =================================================
        # Helper
        # =================================================

        def names_from_relation(
            relation
        ):

            return [

                target["name"]

                for target in relationships.get(
                    relation,
                    []
                )

            ]


        # =================================================
        # WHAT IS
        # =================================================

        if intent == "what_is":


            if types:

                answer = (
                    f"{concept} is "
                    f"{types[0]}"
                )

            else:

                answer = concept



            if "used_to_train" in relationships:


                names = names_from_relation(
                    "used_to_train"
                )


                if names:

                    answer += (
                        " used to train "
                        +
                        ", ".join(names)
                    )


            return answer + "."



        # =================================================
        # WHAT DOES
        # =================================================

        if intent == "what_does":


            response = []


            for relation in [

                "used_to_train",
                "uses",
                "controls",
                "calculates",
                "updates"

            ]:


                targets = names_from_relation(
                    relation
                )


                for target in targets:


                    if relation == "used_to_train":

                        response.append(
                            f"{concept} trains {target}"
                        )


                    elif relation == "uses":

                        response.append(
                            f"{concept} uses {target}"
                        )


                    elif relation == "controls":

                        response.append(
                            f"{concept} controls {target}"
                        )


                    elif relation == "calculates":

                        response.append(
                            f"{concept} calculates {target}"
                        )


                    elif relation == "updates":

                        response.append(
                            f"{concept} updates {target}"
                        )



            if response:

                return ". ".join(response) + "."



        # =================================================
        # WHY
        # =================================================

        if intent == "why":


            response = []


            for relation in [

                "controls",
                "causes",
                "used_to_train"

            ]:


                targets = names_from_relation(
                    relation
                )


                for target in targets:


                    if relation == "controls":

                        response.append(
                            f"{concept} is important because it controls {target}"
                        )


                    elif relation == "causes":

                        response.append(
                            f"{concept} is important because it affects {target}"
                        )


                    elif relation == "used_to_train":

                        response.append(
                            f"{concept} is important because it is used to train {target}"
                        )



            if response:

                return ". ".join(response) + "."



        # =================================================
        # HOW IT WORKS
        # =================================================

        if intent == "how_it_works":


            response = []


            for relation, targets in relationships.items():


                for target in targets:


                    response.append(

                        f"{relation.replace('_',' ')} {target['name']}"

                    )



            if response:

                return (

                    concept
                    +
                    " works by "
                    +
                    ", ".join(response)
                    +
                    "."

                )



        # =================================================
        # LOOKUP FALLBACK
        # =================================================

        response_parts = []


        if types:

            response_parts.append(
                f"{concept} is {types[0]}"
            )


        for relation, targets in relationships.items():

            for target in targets:

                response_parts.append(
                    f"{relation.replace('_',' ')} {target['name']}"
                )


        if response_parts:

            return (
                ". ".join(response_parts)
                +
                "."
            )


        return concept