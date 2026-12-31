class ConceptScorer:


    STOPWORDS = {
        "the",
        "a",
        "an",
        "this",
        "that",
        "its",
        "their",
        "his",
        "her"
    }


    WEAK_WORDS = {
        "equation",
        "object",
        "thing",
        "example",
        "way",
        "part"
    }



    def score(self, doc):

        score = 0


        # -------------------------
        # Length
        # -------------------------

        if len(doc) == 1:
            score += 1

        elif 2 <= len(doc) <= 4:
            score += 3

        else:
            score -= 2



        # -------------------------
        # Noun evidence
        # -------------------------

        nouns = sum(
            token.pos_ in {
                "NOUN",
                "PROPN"
            }

            for token in doc
        )


        score += nouns



        # -------------------------
        # Compound noun bonus
        # -------------------------

        if any(
            token.dep_ == "compound"
            for token in doc
        ):
            score += 2



        # -------------------------
        # Remove weak concepts
        # -------------------------

        if any(
            token.text.lower()
            in self.WEAK_WORDS

            for token in doc
        ):
            score -= 3



        # -------------------------
        # Determiner penalty
        # -------------------------

        if any(
            token.text.lower()
            in self.STOPWORDS

            for token in doc
        ):
            score -= 2



        return score