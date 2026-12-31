import re

from app.compiler.concept_models import (
    ConceptNode,
    ConceptRelation
)
from app.compiler.coreference_resolver import CoreferenceResolver
from app.compiler.models import KnowledgeUnit


class ConceptIndex:
    """
    Finds which concepts a text mentions, without checking every concept.

    A concept can only be in a text that contains all of its words, so only
    concepts whose longest word is in the text are compared.
    """

    WORD = re.compile(r"\w+")

    def __init__(self, concepts, normalize, specificity):
        self.concepts = concepts
        self.specificity = specificity

        # Most specific first, which is also the order of the results.
        self.ordered = sorted(concepts, key=specificity, reverse=True)
        self.by_word = {}
        self.without_words = []
        self.by_name = {}

        for position, concept in enumerate(self.ordered):
            for name in [concept.name, *concept.aliases]:
                normalized = normalize(name)

                if not normalized:
                    continue

                words = self.WORD.findall(normalized)
                entry = (
                    position,
                    re.compile(
                        r"(?<!\w)" + re.escape(normalized) + r"(?!\w)"
                    )
                )

                if words:
                    self.by_word.setdefault(
                        max(words, key=len), []
                    ).append(entry)
                else:
                    self.without_words.append(entry)

        for concept in concepts:
            for name in [concept.name, *concept.aliases]:
                self.by_name.setdefault(normalize(name), []).append(concept)

    def find_in(self, normalized_text: str) -> list[ConceptNode]:
        candidates = list(self.without_words)

        for word in set(self.WORD.findall(normalized_text)):
            candidates.extend(self.by_word.get(word, ()))

        found = {
            position
            for position, pattern in candidates
            if pattern.search(normalized_text)
        }

        return [self.ordered[position] for position in sorted(found)]

    def find_exact(self, normalized_text: str) -> ConceptNode | None:
        if not normalized_text:
            return None

        return max(
            self.by_name.get(normalized_text, ()),
            key=self.specificity,
            default=None
        )


class ConceptRelationBuilder:

    def __init__(self):

        self.coreference_resolver = CoreferenceResolver()

        self._index = None

        self._strong_pairs = set()

        # =================================================
        # EXPLICIT SEMANTIC RELATION RULES
        # =================================================

        self.rules = [

            (
                re.compile(
                    r"(.+?)\s+requires\s+(.+)",
                    re.IGNORECASE
                ),
                "requires",
                0.95,
                0.90
            ),

            (
                re.compile(
                    r"(.+?)\s+depends\s+on\s+(.+)",
                    re.IGNORECASE
                ),
                "depends_on",
                0.90,
                0.85
            ),

            (
                re.compile(
                    r"(.+?)\s+uses\s+(.+)",
                    re.IGNORECASE
                ),
                "uses",
                0.90,
                0.85
            ),

            (
                re.compile(
                    r"(.+?)\s+use\s+(.+)",
                    re.IGNORECASE
                ),
                "uses",
                0.90,
                0.85
            ),

            (
                re.compile(
                    r"(.+?)\s+used\s+to\s+train\s+(.+)",
                    re.IGNORECASE
                ),
                "used_to_train",
                0.95,
                0.90
            ),

            (
                re.compile(
                    r"(.+?)\s+used\s+for\s+training\s+(.+)",
                    re.IGNORECASE
                ),
                "used_to_train",
                0.95,
                0.90
            ),

            (
                re.compile(
                    r"(.+?)\s+controls\s+(.+)",
                    re.IGNORECASE
                ),
                "controls",
                0.90,
                0.85
            ),

            (
                re.compile(
                    r"(.+?)\s+control\s+(.+)",
                    re.IGNORECASE
                ),
                "controls",
                0.90,
                0.85
            ),

            (
                re.compile(
                    r"(.+?)\s+controls\s+the\s+(.+?)\s+of\s+(.+)",
                    re.IGNORECASE
                ),
                "controls",
                0.90,
                0.85
            ),

            (
                re.compile(
                    r"(.+?)\s+can\s+cause\s+(.+)",
                    re.IGNORECASE
                ),
                "causes",
                0.90,
                0.85
            ),

            (
                re.compile(
                    r"(.+?)\s+causes\s+(.+)",
                    re.IGNORECASE
                ),
                "causes",
                0.90,
                0.85
            ),

            (
                re.compile(
                    r"(.+?)\s+cause\s+(.+)",
                    re.IGNORECASE
                ),
                "causes",
                0.90,
                0.85
            ),

            (
                re.compile(
                   r"(.+?)\s+calculates\s+the\s+gradient\s+of\s+(.+)",
                   re.IGNORECASE
                 ),
                 "calculates_gradient_of",
                 0.95,
                 0.90
            ),

            (
                re.compile(
                    r"(.+?)\s+calculates\s+(?!the\s+gradient\s+of\s+)(.+)",
                    re.IGNORECASE
                ),
                "calculates",
                0.95,
                0.90
            ),

            (
                re.compile(
                    r"(.+?)\s+computes\s+(.+)",
                    re.IGNORECASE
                ),
                "calculates",
                0.95,
                0.90
            ),

            (
                re.compile(
                    r"(.+?)\s+works\s+by\s+calculating\s+the\s+gradient\s+of\s+(.+?)\s+with\s+respect\s+to\s+(.+)",
                    re.IGNORECASE
                ),
                "calculates",
                0.90,
                0.85
            ),

            (
                re.compile(
                    r"(.+?)\s+works\s+by\s+calculating\s+(.+)",
                    re.IGNORECASE
                ),
                "calculates",
                0.90,
                0.85
            ),

            (
                re.compile(
                    r"(.+?)\s+updates\s+(.+)",
                    re.IGNORECASE
                ),
                "updates",
                0.90,
                0.85
            ),

            (
                re.compile(
                    r"(.+?)\s+update\s+(.+)",
                    re.IGNORECASE
                ),
                "updates",
                0.90,
                0.85
            ),

            (
                re.compile(
                    r"(.+?)\s+is\s+updated\s+by\s+(.+)",
                    re.IGNORECASE
                ),
                "updated_by",
                0.90,
                0.85
            ),

            (
                re.compile(
                    r"(.+?)\s+is\s+part\s+of\s+(.+)",
                    re.IGNORECASE
                ),
                "part_of",
                0.95,
                0.90
            ),

            (
                re.compile(
                    r"(.+?)\s+belongs\s+to\s+(.+)",
                    re.IGNORECASE
                ),
                "belongs_to",
                0.95,
                0.90
            ),

            (
                re.compile(
                    r"(.+?)\s+trained\s+by\s+(.+)",
                    re.IGNORECASE
                ),
                "trained_by",
                0.90,
                0.85
            ),

            (
                re.compile(
                    r"(.+?)\s+optimized\s+by\s+(.+)",
                    re.IGNORECASE
                ),
                "optimized_by",
                0.90,
                0.85
            ),
        ]


        # First fixed word of each rule, e.g. "requires".
        self.rule_words = {
            rule[0]: re.match(
                r"\(\.\+\?\)\\s\+([a-z]+)",
                rule[0].pattern
            ).group(1)
            for rule in self.rules
        }


        # =================================================
        # RELATION PRIORITY
        #
        # Higher number = stronger meaning.
        #
        # Weak co-occurrence should never override
        # semantic relations.
        # =================================================

        self.RELATION_PRIORITY = {

            "is_a": 100,

            "requires": 90,
            "depends_on": 90,

            "used_to_train": 90,

            "uses": 80,

            "controls": 80,

            "causes": 80,

            "calculates": 80,

            "calculates_gradient_of": 85,

            "updates": 70,

            "part_of": 70,
            "belongs_to": 70,

            "trained_by": 60,
            "optimized_by": 60,

            "related_to": 10,
        }


        # =================================================
        # IS-A PATTERN
        # =================================================

        self.is_a_pattern = re.compile(

            r"^\s*(.+?)\s+is\s+an?\s+(.+?)"
            r"(?:\s+used\s+to\b"
            r"|\s+used\s+for\b"
            r"|\s+that\b"
            r"|\s+which\b"
            r"|\s+and\b"
            r"|$)",

            re.IGNORECASE
        )


        # =================================================
        # SUBJECT ANCHORED TRAINING PATTERN
        # =================================================

        self.subject_clause_pattern = re.compile(

            r"^\s*(.+?)\s+"
            r"(?:is\s+an?\s+.+?\s+)?"
            r"(used\s+to\s+train|used\s+for\s+training)"
            r"\s+(.+?)\s*$",

            re.IGNORECASE
        )

    # =====================================================
    # NORMALIZATION
    # =====================================================

    def normalize(
        self,
        text: str
    ):

        return (
            text
            .lower()
            .strip(
                " .,:;()[]{}"
            )
        )


    # =====================================================
    # SENTENCE SPLITTING
    # =====================================================

    def split_sentences(
        self,
        text: str
    ):

        return [

            sentence.strip()

            for sentence in re.split(
                r"(?<=[.!?])\s+",
                text
            )

            if sentence.strip()

        ]


    # =====================================================
    # CONCEPT SPECIFICITY
    # =====================================================

    def concept_specificity(
        self,
        concept: ConceptNode
    ):

        names = (
            [concept.name]
            +
            concept.aliases
        )

        return max(

            [
                len(
                    self.normalize(name)
                )

                for name in names

                if self.normalize(name)

            ],

            default=0
        )


    # =====================================================
    # FIND CONCEPTS IN TEXT
    # =====================================================

    def find_concepts_in_text(
        self,
        text: str,
        concepts: list[ConceptNode]
    ):

        return self._index_for(concepts).find_in(
            self.normalize(text)
        )


    # =====================================================
    # FIND EXACT CONCEPT
    # =====================================================

    def find_exact_concept(
        self,
        text: str,
        concepts: list[ConceptNode]
    ):

        return self._index_for(concepts).find_exact(
            self.normalize(text)
        )


    def _index_for(
        self,
        concepts: list[ConceptNode]
    ):

        # build() asks about the same concepts for every sentence.
        if self._index is not None and self._index.concepts is concepts:
            return self._index

        return ConceptIndex(
            concepts,
            self.normalize,
            self.concept_specificity
        )


    # =====================================================
    # FIND BEST CONCEPT
    # =====================================================

    def find_best_concept(
        self,
        text: str,
        concepts: list[ConceptNode]
    ):

        matches = (
            self.find_concepts_in_text(
                text,
                concepts
            )
        )


        if not matches:
            return None


        return max(

            matches,

            key=self.concept_specificity

        )



    # =====================================================
    # IS-A EXTRACTION
    # =====================================================

    def extract_is_a_relation(
        self,
        sentence: str,
        concepts: list[ConceptNode]
    ):


        match = self.is_a_pattern.search(
            sentence
        )


        if not match:
            return None


        left_text = (
            match.group(1)
            .strip()
        )


        right_text = (
            match.group(2)
            .strip()
        )


        source = self.find_exact_concept(
            left_text,
            concepts
        )


        if source is None:

            source = self.find_best_concept(
                left_text,
                concepts
            )


        if source is None:
            return None



        right_candidates = (
            self.find_concepts_in_text(
                right_text,
                concepts
            )
        )


        if not right_candidates:
            return None



        normalized_right = (
            self.normalize(
                right_text
            )
        )


        best_target = None
        best_position = None



        for candidate in right_candidates:

            names = (
                [candidate.name]
                +
                candidate.aliases
            )


            for name in names:

                normalized_name = (
                    self.normalize(name)
                )


                position = (
                    normalized_right.find(
                        normalized_name
                    )
                )


                if position < 0:
                    continue



                if (
                    best_position is None

                    or

                    position < best_position

                ):

                    best_position = position

                    best_target = candidate



        if best_target is None:
            return None



        if source.id == best_target.id:
            return None



        return ConceptRelation(

            source=source.id,

            target=best_target.id,

            relation="is_a",

            weight=0.90,

            confidence=0.90

        )



    # =====================================================
    # SUBJECT ANCHORED TRAINING RELATION
    # =====================================================

    def extract_subject_anchored_training(
        self,
        sentence: str,
        concepts: list[ConceptNode]
    ):


        match = (
            self.subject_clause_pattern.search(
                sentence
            )
        )


        if not match:
            return None



        subject_text = (
            match.group(1)
            .strip()
        )


        object_text = (
            match.group(3)
            .strip()
        )


        source = self.find_exact_concept(
            subject_text,
            concepts
        )


        if source is None:

            source = self.find_best_concept(
                subject_text,
                concepts
            )


        if source is None:
            return None



        target = self.find_best_concept(
            object_text,
            concepts
        )


        if target is None:
            return None



        if source.id == target.id:
            return None



        return ConceptRelation(

            source=source.id,

            target=target.id,

            relation="used_to_train",

            weight=0.95,

            confidence=0.90

        )

    def extract_gradient_relation_arguments(
        self,
        sentence: str,
        concepts: list[ConceptNode]
    ):

        match = re.search(
            r"(.+?)\s+works\s+by\s+calculating\s+the\s+gradient\s+of\s+(.+?)\s+with\s+respect\s+to",
            sentence,
            re.IGNORECASE
        )

        if not match:
            return []

        source_text = match.group(1).strip()

        target_text = match.group(2).strip()


        source = self.find_best_concept(
            source_text,
            concepts
        )

        target = self.find_best_concept(
            target_text,
            concepts
        )


        if not source or not target:
            return []


        if source.id == target.id:
            return []


        return [
            (
                source,
                target
            )
        ]


    # =====================================================
    # RELATION ARGUMENT EXTRACTION
    # =====================================================

    def extract_relation_arguments(
        self,
        sentence: str,
        left_text: str,
        right_text: str,
        relation_name: str,
        concepts: list[ConceptNode]
    ):

        left_concepts = (
            self.find_concepts_in_text(
                left_text,
                concepts
            )
        )


        right_concepts = (
            self.find_concepts_in_text(
                right_text,
                concepts
            )
        )


        if not left_concepts or not right_concepts:
            return []

        source = max(
            left_concepts,
            key=self.concept_specificity
        )


       # -----------------------------------------
       # Special handling:
       #
       # "gradient of the loss function
       #  with respect to model parameters"
       #
       # Prefer the concept immediately after "of"
       # -----------------------------------------

        if relation_name == "calculates_gradient_of":

            match = re.search(
                r"\bof\s+(?:the\s+)?(.+?)(?:\s+with\s+respect\s+to|$)",
                sentence,
                re.IGNORECASE
            )


            if match:

                target_text = (
                    match.group(1)
                    .strip()
                )
 

                target = self.find_best_concept(
                    target_text,
                    concepts
                )


                if target:

                    return [
                        (
                            source,
                            target
                        )
                    ]


        target = max(
            right_concepts,
            key=self.concept_specificity
        )


        if source.id == target.id:
            return []


        return [
            (
                source,
                target
            )
        ]





    # =====================================================
    # ADD RELATION SAFELY
    # =====================================================

    def add_relation(
        self,
        relations,
        relation_keys,
        source,
        target,
        relation_name,
        weight,
        confidence
    ):


        if source.id == target.id:
            return


        key = (
            source.id,
            target.id,
            relation_name
        )


        if key in relation_keys:
            return


        if relation_name != "related_to":
            self._strong_pairs.add(
                frozenset((source.id, target.id))
            )

        relation_keys.add(
            key
        )


        relations.append(

            ConceptRelation(

                source=source.id,

                target=target.id,

                relation=relation_name,

                weight=weight,

                confidence=confidence

            )

        )



    # =====================================================
    # CHECK STRONGER RELATION
    # =====================================================

    def has_stronger_relation(
        self,
        source_id,
        target_id
    ):

        # Every relation except "related_to" is stronger than it.
        return frozenset((source_id, target_id)) in self._strong_pairs


    # =====================================================
    # BUILD
    # =====================================================

    def build(
        self,
        concepts: list[ConceptNode],
        chunks: list[KnowledgeUnit]
    ):


        self._strong_pairs = set()

        self._index = ConceptIndex(
            concepts,
            self.normalize,
            self.concept_specificity
        )

        relations = []

        relation_keys = set()



        concept_by_id = {

            concept.id: concept

            for concept in concepts

        }



        for chunk in chunks:


            sentences = (
                self.split_sentences(
                    chunk.text
                )
            )

            sentences = (
                self.coreference_resolver.resolve(
                    sentences
                )
            )

            for sentence in sentences:



                # -----------------------------------------
                # 1. IS-A
                # -----------------------------------------

                is_a_relation = (
                    self.extract_is_a_relation(
                        sentence,
                        concepts
                    )
                )


                if is_a_relation:


                    self.add_relation(

                        relations,

                        relation_keys,

                        concept_by_id[
                            is_a_relation.source
                        ],

                        concept_by_id[
                            is_a_relation.target
                        ],

                        "is_a",

                        is_a_relation.weight,

                        is_a_relation.confidence

                    )



                # -----------------------------------------
                # 2. SUBJECT ANCHORED TRAINING
                # -----------------------------------------

                training_relation = (
                    self.extract_subject_anchored_training(
                        sentence,
                        concepts
                    )
                )



                if training_relation:


                    self.add_relation(

                        relations,

                        relation_keys,

                        concept_by_id[
                            training_relation.source
                        ],

                        concept_by_id[
                            training_relation.target
                        ],

                        training_relation.relation,

                        training_relation.weight,

                        training_relation.confidence

                    )

                # -----------------------------------------
                # GRADIENT RELATION
                # -----------------------------------------

                gradient_pairs = (
                    self.extract_gradient_relation_arguments(
                        sentence,
                        concepts
                    )
                )


                for source, target in gradient_pairs:

                    self.add_relation(

                        relations,

                        relation_keys,

                        source,

                        target,

                        "calculates_gradient_of",

                        0.95,

                        0.90

                    )


                # -----------------------------------------
                # 3. NORMAL SEMANTIC RULES
                # -----------------------------------------

                lowered = sentence.casefold()

                for (
                    pattern,
                    relation_name,
                    weight,
                    confidence

                ) in self.rules:

                    # The patterns are slow on long sentences, so skip the
                    # ones whose verb is not there.
                    if self.rule_words[pattern] not in lowered:
                        continue




                    for match in pattern.finditer(
                        sentence
                    ):


                        left_text = (
                            match.group(1)
                        )


                        right_text = (
                            match.group(
                                match.lastindex
                            )
                        )



                        # Avoid duplicate bad training edge

                        if (

                            relation_name == "used_to_train"

                            and

                            training_relation is not None

                        ):

                            continue



                        pairs = (
                            self.extract_relation_arguments(
                                sentence,
                                left_text,
                                right_text,
                                relation_name,
                                concepts
                            )
                        )



                        for source, target in pairs:


                            self.add_relation(

                                relations,

                                relation_keys,

                                source,

                                target,

                                relation_name,

                                weight,

                                confidence

                            )



                # -----------------------------------------
                # 4. WEAK CO-OCCURRENCE
                # -----------------------------------------

                mentioned = (
                    self.find_concepts_in_text(
                        sentence,
                        concepts
                    )
                )



                if len(mentioned) < 2:
                    continue



                for i in range(
                    len(mentioned)
                ):


                    for j in range(
                        i + 1,
                        len(mentioned)
                    ):


                        source = mentioned[i]

                        target = mentioned[j]



                        if self.has_stronger_relation(

                            source.id,

                            target.id

                        ):

                            continue



                        key = (

                            source.id,

                            target.id,

                            "related_to"

                        )


                        reverse_key = (

                            target.id,

                            source.id,

                            "related_to"

                        )



                        if (

                            key in relation_keys

                            or

                            reverse_key in relation_keys

                        ):

                            continue



                        relation_keys.add(
                            key
                        )



                        relations.append(

                            ConceptRelation(

                                source=source.id,

                                target=target.id,

                                relation="related_to",

                                weight=0.50,

                                confidence=0.60

                            )

                        )



        return relations


