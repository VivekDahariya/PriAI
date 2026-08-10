class MemoryIndex:


    def __init__(self):

        self.concepts = {}

        self.name_index = {}

        self.relation_index = {}



    def build(
        self,
        memory
    ):


        self.concepts = memory


        for concept_id, data in memory.items():


            name = (
                data["concept"]
                .lower()
            )


            self.name_index[name] = concept_id



            for relation, targets in data["relationships"].items():


                if relation not in self.relation_index:

                    self.relation_index[relation] = []


                self.relation_index[relation].append(
                    {
                        "source": concept_id,
                        "targets": targets
                    }
                )


        return self



    def find_concept(
        self,
        query
    ):


        query = query.lower().strip()


        return self.name_index.get(
            query
        )



    def get_concept(
        self,
        concept_id
    ):


        return self.concepts.get(
            concept_id
        )