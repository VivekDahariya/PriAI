import re


class ConceptExtractor:

    """
    Lightweight rule-based technical concept extractor.

    Goals:
    - Extract meaningful technical concepts.
    - Prefer canonical noun phrases over arbitrary fragments.
    - Avoid generic words such as "optimization", "update", "value".
    - Avoid nested/overlapping concepts when a more specific concept exists.
    - Preserve concepts needed by ConceptRelationBuilder.
    - Remain deterministic and dependency-free.
    """

    STOPWORDS = {
        "the",
        "a",
        "an",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "this",
        "that",
        "these",
        "those",
        "it",
        "they",
        "them",
        "their",
        "its",
        "of",
        "to",
        "for",
        "and",
        "or",
        "in",
        "on",
        "by",
        "with",
        "using",
        "used",
        "from",
        "as",
        "at",
        "into",
        "than",
        "then",
        "can",
        "could",
        "will",
        "would",
        "should",
        "make",
        "makes",
        "made",
        "works",
        "working",
        "commonly",
        "very",
        "large",
        "small",
        "each",
        "more",
        "less",
        "very",
        "then",
    }

    # Words that are usually not useful as standalone concepts.
    GENERIC_WORDS = {
        "algorithm",
        "method",
        "methods",
        "process",
        "system",
        "thing",
        "way",
        "direction",
        "size",
        "part",
        "type",
        "example",
        "result",
        "value",
        "values",
        "function",
        "model",
        "models",
        "parameter",
        "parameters",
        "optimization",
        "training",
        "update",
        "updates",
        "gradient",
        "gradients",
        "optimizer",
        "overshoot",
        "network",
        "networks",
    }

    # Generic words which are acceptable ONLY when they are part
    # of a stronger technical phrase.
    ALLOWED_GENERIC_TERMS = {
        "algorithm",
        "function",
        "rate",
        "parameters",
        "process",
        "methods",
        "optimization",
        "network",
        "networks",
        "model",
        "models",
    }

    # Common technical phrase patterns.
    #
    # These are intentionally domain-oriented rather than trying
    # to parse every noun phrase in English.
    TECHNICAL_PATTERNS = [

        r"\bGradient\s+Descent\b",

        r"\bNeural\s+Networks?\b",

        r"\bMachine\s+Learning\b",

        r"\bDeep\s+Learning\b",

        r"\bLoss\s+Function\b",

        r"\bLearning\s+Rate\b",

        r"\bModel\s+Parameters?\b",

        r"\bBackpropagation\b",

        r"\bOptimization\s+Algorithm\b",

        r"\bGradient[- ]based\s+Optimization\b",

        r"\bOptimization\s+Process\b",

        r"\bOptimization\s+Methods?\b",

        r"\bGradient[- ]based\s+Optimization\s+Methods?\b",

    ]

    # Additional noun-like technical phrases.
    #
    # These are deliberately restrictive.
    NOUN_PATTERNS = [

        (
            r"\b(?:loss|learning|model|gradient|optimization|"
            r"training|neural|machine)"
            r"\s+"
            r"(?:function|rate|parameters?|process|methods?|"
            r"algorithm|networks?|learning)\b"
        ),

    ]

    def normalize(
        self,
        text: str
    ) -> str:

        text = re.sub(
            r"\s+",
            " ",
            text
        )

        return text.strip(
            " .,;:()[]{}"
        )

    # =====================================================
    # BASIC VALIDATION
    # =====================================================

    def is_valid_concept(
        self,
        phrase: str
    ) -> bool:

        phrase = self.normalize(
            phrase
        )

        if not phrase:
            return False

        words = phrase.split()

        if not words:
            return False

        lowered = [
            word.lower()
            for word in words
        ]

        # -------------------------------------------------
        # Single-word concepts
        # -------------------------------------------------

        if len(words) == 1:

            word = lowered[0]

            # Generic standalone words are rejected.
            if word in self.GENERIC_WORDS:
                return False

            if word in self.STOPWORDS:
                return False

            # Lowercase ordinary words are generally rejected.
            #
            # This prevents:
            #
            # optimization
            # gradients
            # update
            # overshoot
            # optimizer
            #
            # from becoming concepts.
            if word == words[0]:
                return False

            # Technical-looking tokens are allowed.
            if (
                "-" in word
                or any(
                    char.isdigit()
                    for char in word
                )
                or any(
                    symbol in word
                    for symbol in (
                        "#",
                        "+",
                        "."
                    )
                )
            ):
                return True

            # Proper/capitalized technical term.
            if words[0][0].isupper():
                return True

            return False

        # -------------------------------------------------
        # Length control
        # -------------------------------------------------

        if len(words) > 5:
            return False

        # -------------------------------------------------
        # Grammar-start rejection
        # -------------------------------------------------

        if lowered[0] in self.STOPWORDS:
            return False

        # -------------------------------------------------
        # Too many stopwords
        # -------------------------------------------------

        stopword_count = sum(
            word in self.STOPWORDS
            for word in lowered
        )

        if stopword_count >= len(words) / 2:
            return False

        # -------------------------------------------------
        # Reject phrases that look like sentence fragments.
        # -------------------------------------------------

        if any(
            word in {
                "used",
                "works",
                "calculating",
                "controls",
                "cause",
                "make",
                "makes",
                "training",
                "then",
            }
            for word in lowered
        ):
            return False

        return True

    # =====================================================
    # CANONICALIZE
    # =====================================================

    def canonicalize(
        self,
        phrase: str
    ) -> str:

        phrase = self.normalize(
            phrase
        )

        replacements = {
            "neural network": "Neural network",
            "neural networks": "Neural networks",

            "machine learning": "machine learning",

            "gradient descent": "Gradient Descent",

            "loss function": "loss function",

            "learning rate": "learning rate",

            "model parameter": "model parameter",
            "model parameters": "model parameters",

            "backpropagation": "Backpropagation",

            "optimization algorithm":
                "optimization algorithm",

            "optimization process":
                "optimization process",

            "optimization method":
                "optimization method",

            "optimization methods":
                "optimization methods",

            "gradient-based optimization":
                "gradient-based optimization",

            "gradient based optimization":
                "gradient-based optimization",
        }

        return replacements.get(
            phrase.lower(),
            phrase
        )

    # =====================================================
    # EXTRACT
    # =====================================================

    def extract(
        self,
        text: str
    ) -> list[str]:

        candidates = []

        # =================================================
        # 1. Strong technical phrases
        # =================================================

        for pattern in self.TECHNICAL_PATTERNS:

            matches = re.findall(
                pattern,
                text,
                flags=re.IGNORECASE
            )

            for match in matches:

                concept = self.canonicalize(
                    match
                )

                if self.is_valid_concept(
                    concept
                ):

                    candidates.append(
                        concept
                    )

        # =================================================
        # 2. Restrictive noun phrases
        # =================================================

        for pattern in self.NOUN_PATTERNS:

            matches = re.findall(
                pattern,
                text,
                flags=re.IGNORECASE
            )

            for match in matches:

                concept = self.canonicalize(
                    match
                )

                if self.is_valid_concept(
                    concept
                ):

                    candidates.append(
                        concept
                    )

        # =================================================
        # 3. Capitalized technical terms
        # =================================================

        capitalized = re.findall(

            r"\b"
            r"[A-Z][A-Za-z0-9+#.-]{2,}"
            r"(?:\s+[A-Z][A-Za-z0-9+#.-]{2,})*"
            r"\b",

            text
        )

        for match in capitalized:

            concept = self.canonicalize(
                match
            )

            if self.is_valid_concept(
                concept
            ):

                candidates.append(
                    concept
                )

        # =================================================
        # 4. Deduplicate
        # =================================================

        concepts = []

        seen = set()

        for concept in candidates:

            normalized = self.normalize(
                concept
            )

            key = normalized.lower()

            if key in seen:
                continue

            seen.add(key)

            concepts.append(
                normalized
            )

        # =================================================
        # 5. Remove nested concepts
        #
        # Example:
        #
        # gradient-based optimization
        # gradient-based optimization methods
        #
        # Keep the stronger canonical concept rather than
        # creating two nearly identical nodes.
        # =================================================

        concepts = self.remove_redundant_concepts(
            concepts
        )

        return concepts

    # =====================================================
    # REMOVE REDUNDANT / NESTED CONCEPTS
    # =====================================================

    def remove_redundant_concepts(
        self,
        concepts: list[str]
    ) -> list[str]:

        normalized = {
            concept: concept.lower()
            for concept in concepts
        }

        result = []

        for concept in concepts:

            concept_lower = normalized[
                concept
            ]

            redundant = False

            for other in concepts:

                if concept == other:
                    continue

                other_lower = normalized[
                    other
                ]

                # If another concept contains this concept
                # as a complete phrase, do not automatically
                # remove it. We only remove cases where the
                # larger phrase is clearly a grammatical
                # extension of the same concept.
                #
                # Example:
                #
                # gradient-based optimization
                # gradient-based optimization methods
                #
                # The latter is redundant.

                if not re.search(
                    r"(?<!\w)"
                    + re.escape(concept_lower)
                    + r"(?!\w)",
                    other_lower
                ):
                    continue

                extra = other_lower.replace(
                    concept_lower,
                    ""
                ).strip()

                if extra in {
                    "methods",
                    "method",
                    "algorithm",
                    "process",
                    "models",
                    "model",
                    "networks",
                    "network",
                    "parameters",
                    "parameter",
                }:

                    redundant = True
                    break

            if not redundant:
                result.append(
                    concept
                )

        return result