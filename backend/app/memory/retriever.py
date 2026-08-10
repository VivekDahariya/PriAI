from app.memory.memory_index import MemoryIndex



class Retriever:


    def __init__(
        self,
        index: MemoryIndex
    ):

        self.index = index



    def retrieve(
        self,
        query: str
    ):


        concept_id = (
            self.index.find_concept(
                query
            )
        )


        if concept_id is None:

            return None



        concept = (
            self.index.get_concept(
                concept_id
            )
        )


        return {

            "id": concept_id,

            "knowledge": concept

        }