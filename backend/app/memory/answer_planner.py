class AnswerPlanner:

    # =====================================================
    # Relation groups by semantic intent
    #
    # These are semantic priorities, not answer templates.
    # The planner chooses useful facts; the verbalizer
    # remains responsible for language generation.
    # =====================================================

    INTENT_RELATION_PRIORITY = {

        "what_is": {

            "is_a": 100,
            "part_of": 80,
            "belongs_to": 80,

        },

        "what_does": {

            "used_to_train": 100,
            "uses": 90,
            "calculates": 90,
            "updates": 90,
            "controls": 85,
            "causes": 80,

        },

        "why": {

            "causes": 100,
            "controls": 95,
            "requires": 90,
            "depends_on": 90,
            "used_to_train": 70,

        },

        "how_it_works": {

            "calculates": 100,
            "updates": 100,
            "uses": 95,
            "controls": 90,
            "requires": 85,
            "depends_on": 85,
            "used_to_train": 50,

        },

        "lookup": {}

    }


    # =====================================================
    # Maximum number of facts
    #
    # Prevents a large knowledge graph from dumping every
    # relation into a single answer.
    # =====================================================

    MAX_FACTS = 6


    # =====================================================
    # Build semantic answer plan
    # =====================================================

    def build(
        self,
        knowledge,
        intent="lookup"
    ):

        if knowledge is None:

            return None


        plan = {

            "subject":
                knowledge["concept"],

            "types":
                knowledge.get(
                    "types",
                    []
                ),

            "facts": []

        }


        relationships = knowledge.get(
            "relationships",
            {}
        )


        # -------------------------------------------------
        # Determine semantic priorities for this intent
        # -------------------------------------------------

        priorities = (
            self.INTENT_RELATION_PRIORITY.get(
                intent,
                {}
            )
        )


        candidates = []


        # -------------------------------------------------
        # Collect facts
        # -------------------------------------------------

        for relation, targets in relationships.items():

            for target in targets:

                priority = priorities.get(
                    relation,
                    0
                )


                candidates.append(

                    {

                        "relation": relation,

                        "target": target["name"],

                        "priority": priority

                    }

                )


        # -------------------------------------------------
        # Intent-aware filtering
        #
        # For a known intent, relations with no semantic
        # relevance are ignored.
        #
        # For lookup, preserve all relations.
        # -------------------------------------------------

        if intent != "lookup":

            candidates = [

                fact

                for fact in candidates

                if fact["priority"] > 0

            ]


        # -------------------------------------------------
        # Stronger relations first
        #
        # Stable sorting preserves extraction order when
        # two relations have equal priority.
        # -------------------------------------------------

        candidates.sort(

            key=lambda fact:
                fact["priority"],

            reverse=True

        )


        # -------------------------------------------------
        # Limit answer size
        # -------------------------------------------------

        candidates = candidates[
            :self.MAX_FACTS
        ]


        # -------------------------------------------------
        # Remove internal ranking metadata
        #
        # The verbalizer should receive a clean semantic
        # plan, not implementation details.
        # -------------------------------------------------

        for fact in candidates:

            plan["facts"].append(

                {

                    "relation":
                        fact["relation"],

                    "target":
                        fact["target"]

                }

            )


        return plan