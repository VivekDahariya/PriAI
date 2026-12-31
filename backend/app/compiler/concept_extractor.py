import re
import spacy
from app.compiler.concept_scorer import ConceptScorer

class ConceptExtractor:

    """
    Domain-independent semantic concept extractor.

    Concepts are discovered from linguistic evidence:

    - noun phrases
    - dependency structure
    - compound nouns

    NOT from:
    - capitalization
    - domain dictionaries
    - hardcoded technical keywords

    """

    def __init__(self):

        self.nlp = spacy.load(
            "en_core_web_sm",
            # Not used for concepts, and slow.
            exclude=["ner", "lemmatizer"]
        )

        # Short phrases repeat a lot within a document.
        self._parsed = {}

        self.scorer = ConceptScorer()

    # =====================================================
    # PARSING
    # =====================================================

    MAX_PARSED = 20000


    def parse(
        self,
        phrases: list[str]
    ):
        """
        Parse short phrases, each different one only once.
        """

        if len(self._parsed) > self.MAX_PARSED:
            self._parsed.clear()

        new = [
            phrase
            for phrase in dict.fromkeys(phrases)
            if phrase not in self._parsed
        ]

        self._parsed.update(
            zip(new, self.nlp.pipe(new))
        )

        return [
            self._parsed[phrase]
            for phrase in phrases
        ]


    # =====================================================
    # NORMALIZATION
    # =====================================================

    def normalize(
        self,
        text: str
    ):

        text = re.sub(
            r"\s+",
            " ",
            text
        )

        text = text.strip(
            " .,;:()[]{}"
        )

        return text



    # =====================================================
    # REMOVE DETERMINERS / PRONOUNS
    # =====================================================

    def clean_phrase(
        self,
        phrase
    ):


        doc = self.parse([phrase])[0]


        tokens = []


        for token in doc:


            if token.pos_ in {
                "DET",
                "PRON"
            }:

                continue


            tokens.append(
                token.text
            )

        phrase = phrase.replace(
            " 's",
            "'s"
        )

        return self.normalize(
            " ".join(tokens)
        )



    # =====================================================
    # VALIDATE CONCEPT
    # =====================================================

    def is_valid_concept(
        self,
        phrase
    ):


        phrase = self.normalize(
            phrase
        )


        if not phrase:
            return False



        doc = self.parse([phrase])[0]


        # -----------------------------------------
        # Reject verb phrases
        #
        # Photosynthesis converts
        # Increasing mass
        #
        # -----------------------------------------

        if any(
            token.pos_ in {
                "VERB",
                "AUX"
            }

            for token in doc
        ):

            return False



        # -----------------------------------------
        # Reject pure pronoun/determiner phrases
        # -----------------------------------------

        if all(
            token.pos_
            in {
                "DET",
                "PRON"
            }

            for token in doc
        ):

            return False



        # -----------------------------------------
        # Length control
        # -----------------------------------------

        if len(doc) > 6:

            return False



        return True



    # =====================================================
    # EXTRACT NOUN CHUNKS
    # =====================================================

    def extract_noun_chunks(
        self,
        doc
    ):


        concepts = []


        phrases = [
            chunk.text
            for chunk in doc.noun_chunks
        ]

        # Parsing them together is much faster than one by one.
        self.parse(phrases)

        cleaned_phrases = [
            self.clean_phrase(phrase)
            for phrase in phrases
        ]

        for cleaned, parsed in zip(
            cleaned_phrases,
            self.parse(cleaned_phrases)
        ):

            if self.scorer.score(parsed) >= 3:

                concepts.append(cleaned)


        return concepts



    # =====================================================
    # EXTRACT COMPOUND NOUNS
    # =====================================================

    def extract_compounds(
        self,
        doc
    ):


        phrases = [
            self.normalize(
                token.text + " " + token.head.text
            )
            for token in doc
            if token.dep_ == "compound"
        ]

        self.parse(phrases)

        return [
            phrase
            for phrase in phrases
            if self.is_valid_concept(phrase)
        ]



    # =====================================================
    # DEDUPLICATE
    # =====================================================

    def deduplicate(
        self,
        concepts
    ):


        result=[]

        seen=set()


        for concept in concepts:


            key = concept.lower()


            if key in seen:
                continue


            seen.add(key)

            result.append(
                concept
            )


        return result



    # =====================================================
    # REMOVE NESTED CONCEPTS
    # =====================================================

    def remove_nested(
        self,
        concepts
    ):


        result=[]


        for concept in concepts:


            redundant=False


            for other in concepts:


                if concept == other:
                    continue


                if (
                    concept.lower()
                    in
                    other.lower()
                ):

                    if len(other) > len(concept):

                        redundant=True
                        break



            if not redundant:

                result.append(
                    concept
                )


        return result



    # =====================================================
    # MAIN EXTRACTION
    # =====================================================

    def extract(
        self,
        text: str
    ):


        doc = self.nlp(
            text
        )


        candidates=[]



        # noun phrases

        candidates.extend(
            self.extract_noun_chunks(
                doc
            )
        )



        # compound concepts

        candidates.extend(
            self.extract_compounds(
                doc
            )
        )



        candidates = self.deduplicate(
            candidates
        )


        candidates = self.remove_nested(
            candidates
        )


        return candidates
 

