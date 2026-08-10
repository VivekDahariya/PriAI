import re

from app.compiler.concept_models import (
    ConceptNode,
    ConceptRelation
)

from app.compiler.models import KnowledgeUnit


class ConceptRelationBuilder:

    def __init__(self):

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
                    r"(.+?)\s+calculates\s+(.+)",
                    re.IGNORECASE
                ),
                "calculates",
                0.95,
                0.90
            ),

            (
                re.compile(
                    r"(.+?)\s+calculate\s+(.+)",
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

        normalized = self.normalize(
            text
        )

        matches = []


        ordered = sorted(

            concepts,

            key=self.concept_specificity,

            reverse=True

        )


        for concept in ordered:

            names = (
                [concept.name]
                +
                concept.aliases
            )


            for name in names:

                normalized_name = (
                    self.normalize(name)
                )


                if not normalized_name:
                    continue


                pattern = (

                    r"(?<!\w)"

                    +
                    re.escape(
                        normalized_name
                    )

                    +
                    r"(?!\w)"

                )


                if re.search(
                    pattern,
                    normalized
                ):

                    matches.append(
                        concept
                    )

                    break


        return matches



    # =====================================================
    # FIND EXACT CONCEPT
    # =====================================================

    def find_exact_concept(
        self,
        text: str,
        concepts: list[ConceptNode]
    ):

        normalized = self.normalize(
            text
        )


        if not normalized:
            return None


        candidates = []


        for concept in concepts:

            names = (
                [concept.name]
                +
                concept.aliases
            )


            for name in names:

                if (
                    self.normalize(name)
                    ==
                    normalized
                ):

                    candidates.append(
                        concept
                    )


        if not candidates:
            return None


        return max(

            candidates,

            key=self.concept_specificity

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


        left_concepts = sorted(
            left_concepts,
            key=self.concept_specificity,
            reverse=True
        )


        right_concepts = sorted(
            right_concepts,
            key=self.concept_specificity,
            reverse=True
        )


        source = left_concepts[0]
        target = right_concepts[0]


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
        relation_keys,
        source_id,
        target_id
    ):


        for (
            existing_source,
            existing_target,
            existing_relation

        ) in relation_keys:


            if existing_relation == "related_to":
                continue



            same_direction = (

                existing_source == source_id

                and

                existing_target == target_id

            )



            reverse_direction = (

                existing_source == target_id

                and

                existing_target == source_id

            )



            if (
                same_direction
                or
                reverse_direction
            ):


                if (

                    self.RELATION_PRIORITY[
                        existing_relation
                    ]

                    >

                    self.RELATION_PRIORITY[
                        "related_to"
                    ]

                ):

                    return True



        return False



    # =====================================================
    # BUILD
    # =====================================================

    def build(
        self,
        concepts: list[ConceptNode],
        chunks: list[KnowledgeUnit]
    ):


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
                # 3. NORMAL SEMANTIC RULES
                # -----------------------------------------

                for (
                    pattern,
                    relation_name,
                    weight,
                    confidence

                ) in self.rules:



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

                            relation_keys,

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



