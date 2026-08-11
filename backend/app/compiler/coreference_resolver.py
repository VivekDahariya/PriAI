class CoreferenceResolver:


    def resolve(
        self,
        sentences
    ):

        resolved=[]

        last_concept=None


        for sentence in sentences:

            if sentence.startswith(
                ("It ", "it ")
            ):

                if last_concept:

                    sentence = sentence.replace(
                        "It",
                        last_concept
                    )

            else:

                words = sentence.split()

                if len(words)>1:
                    last_concept = words[0] + " " + words[1]


            resolved.append(
                sentence
            )


        return resolved