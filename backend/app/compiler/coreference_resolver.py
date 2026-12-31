class CoreferenceResolver:


    PRONOUNS = (
        "It ",
        "it ",
        "This ",
        "this ",
        "That ",
        "that ",
    )


    def resolve(
        self,
        sentences
    ):

        resolved = []

        last_concept = None


        for sentence in sentences:


            stripped = sentence.strip()


            # ---------------------------------
            # Replace references
            # ---------------------------------

            if stripped.startswith(
                self.PRONOUNS
            ):

                if last_concept:

                    sentence = (
                        last_concept
                        +
                        sentence[len(stripped.split()[0]):]
                    )


            else:

                concept = self.extract_subject(
                    sentence
                )


                if concept:

                    last_concept = concept


            resolved.append(
                sentence
            )


        return resolved



    def extract_subject(
        self,
        sentence
    ):

        words = sentence.split()


        if len(words) < 2:

            return None


        stopwords = {

            "The",
            "A",
            "An"
        }


        if words[0] in stopwords:

            return None


        return (
            words[0]
            +
            " "
            +
            words[1]
        )