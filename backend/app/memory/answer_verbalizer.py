class AnswerVerbalizer:


    # =====================================================
    # Relation grammar
    #
    # These describe grammatical behavior, not knowledge.
    #
    # The knowledge graph remains completely generic.
    # =====================================================

    RELATION_GRAMMAR = {

        "used_to_train": {
            "verb": "is used to train",
            "style": "subject_target",
        },

        "calculates": {
            "verb": "calculates",
            "style": "subject_target",
        },

        "updates": {
            "verb": "updates",
            "style": "subject_target",
        },

        "controls": {
            "verb": "controls",
            "style": "subject_target",
        },

        "causes": {
            "verb": "can cause",
            "style": "subject_target",
        },

        "uses": {
            "verb": "uses",
            "style": "subject_target",
        },

        "requires": {
            "verb": "requires",
            "style": "subject_target",
        },

        "depends_on": {
            "verb": "depends on",
            "style": "subject_target",
        },

        "part_of": {
            "verb": "is part of",
            "style": "subject_target",
        },

        "belongs_to": {
            "verb": "belongs to",
            "style": "subject_target",
        },

        "trained_by": {
            "verb": "is trained by",
            "style": "subject_target",
        },

        "optimized_by": {
            "verb": "is optimized by",
            "style": "subject_target",
        },

        "is_a": {
            "verb": "is an",
            "style": "subject_target",
        },

    }


    # =====================================================
    # Verbalize one semantic fact
    # =====================================================

    def verbalize_fact(
        self,
        subject,
        relation,
        target
    ):

        grammar = self.RELATION_GRAMMAR.get(
            relation
        )


        if grammar is None:

            return (
                f"{subject} {relation.replace('_', ' ')} "
                f"{target}"
            )


        return (
            f"{subject} "
            f"{grammar['verb']} "
            f"{target}"
        )


    # =====================================================
    # Verbalize a complete plan
    # =====================================================

    def verbalize(
        self,
        plan,
        intent="lookup"
    ):

        if plan is None:

            return (
                "I don't know this yet."
            )


        subject = plan.get(
            "subject"
        )


        types = plan.get(
            "types",
            []
        )


        facts = plan.get(
            "facts",
            []
        )


        # -------------------------------------------------
        # WHAT IS
        # -------------------------------------------------

        if intent == "what_is":

            if types:

                type_name = types[0]

                article = "an"

                if type_name[0].lower() not in "aeiou":

                    article = "a"


                return (
                    f"{subject} is "
                    f"{article} "
                    f"{type_name}."
                )


            return (
                f"{subject}."
            )


        # -------------------------------------------------
        # WHAT DOES
        # -------------------------------------------------

        if intent == "what_does":

            useful_facts = [

                fact

                for fact in facts

                if fact["relation"]
                != "is_a"

            ]


            if not useful_facts:

                return (
                    "I don't know this yet."
                )


            sentences = []


            for fact in useful_facts:

                sentences.append(

                    self.verbalize_fact(

                        subject,

                        fact["relation"],

                        fact["target"]

                    )

                )


            return (
                ". ".join(
                    sentences
                )
                +
                "."
            )


        # -------------------------------------------------
        # WHY
        # -------------------------------------------------

        if intent == "why":

            useful_facts = [

                fact

                for fact in facts

                if fact["relation"]
                in {
                    "causes",
                    "controls",
                    "depends_on",
                    "requires"
                }

            ]


            if not useful_facts:

                return (
                    "I don't know this yet."
                )


            sentences = []


            for fact in useful_facts:

                sentences.append(

                    self.verbalize_fact(

                        subject,

                        fact["relation"],

                        fact["target"]

                    )

                )


            return (
                ". ".join(
                    sentences
                )
                +
                "."
            )


        # -------------------------------------------------
        # HOW IT WORKS
        # -------------------------------------------------

        if intent == "how_it_works":

            useful_facts = [

                fact

                for fact in facts

                if fact["relation"]
                != "is_a"

            ]


            if not useful_facts:

                return (
                    "I don't know this yet."
                )


            sentences = []


            for fact in useful_facts:

                sentences.append(

                    self.verbalize_fact(

                        subject,

                        fact["relation"],

                        fact["target"]

                    )

                )


            return (
                ". ".join(
                    sentences
                )
                +
                "."
            )


        # -------------------------------------------------
        # LOOKUP / FALLBACK
        # -------------------------------------------------

        sentences = []


        if types:

            type_name = types[0]

            article = "an"

            if type_name[0].lower() not in "aeiou":

                article = "a"


            sentences.append(

                f"{subject} is "
                f"{article} "
                f"{type_name}"

            )


        for fact in facts:

            sentences.append(

                self.verbalize_fact(

                    subject,

                    fact["relation"],

                    fact["target"]

                )

            )


        if not sentences:

            return subject


        return (
            ". ".join(
                sentences
            )
            +
            "."
        )