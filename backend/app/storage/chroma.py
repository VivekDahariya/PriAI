import re
from pathlib import Path
from threading import Lock

import chromadb
import numpy

from app.hkr.manager import HKRManager

from .base import BaseVectorStore
from .models import KnowledgeChunk
from .text_store import TextStore

try:
    import resource
except ImportError:
    # Not available on Windows.
    resource = None


FILE_LIMIT = 4096


def raise_file_limit():
    # ChromaDB sizes its cache of open AIs from this limit, which is only 256
    # on macOS. When that cache fills up, it reports AIs as missing on disk
    # until the program restarts.
    if resource is None:
        return

    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    target = FILE_LIMIT if hard == resource.RLIM_INFINITY else min(FILE_LIMIT, hard)

    if soft != resource.RLIM_INFINITY and soft < target:
        resource.setrlimit(resource.RLIMIT_NOFILE, (target, hard))



_lock = Lock()
_clients = {}


def open_database():
    """
    Return the connection to ./database, always the same one.

    ChromaDB shares one database between its connections and closes it with
    the last of them. Opening two at the same moment, or opening one while
    another closes, breaks both.
    """
    folder = Path("database").resolve()

    with _lock:

        if folder not in _clients:
            raise_file_limit()

            _clients[folder] = chromadb.PersistentClient(path="./database")

        return _clients[folder]



class ChromaVectorStore(BaseVectorStore):


    def __init__(
        self,
        collection_name: str
    ):

        self.client = open_database()


        self.collection_name = self.sanitize_name(
            collection_name
        )


        self.collection = self.client.get_or_create_collection(

            name=self.collection_name

        )


        self.texts = TextStore(
            self.collection_name
        )

        self.tree = HKRManager(
            self.collection_name
        )



    @staticmethod
    def exists(ai_id: str) -> bool:

        # Looking up a missing AI in the constructor would create it.
        return ai_id in {c.name for c in open_database().list_collections()}



    @staticmethod
    def sanitize_name(
        name: str
    ):

        name = name.lower()

        name = re.sub(
            r"[^a-z0-9._-]",
            "_",
            name
        )

        name = name.strip(
            "._-"
        )


        if len(name) < 3:

            name = (
                name +
                "_ai"
            )


        return name



    def add(
        self,
        chunks: list[KnowledgeChunk]
    ):

        # Metadata and text are saved first, so a stored vector
        # can always find both.
        self.tree.save()

        self.texts.save(
            {c.id: c.text for c in chunks}
        )

        batch_size = self.client.get_max_batch_size()

        for start in range(0, len(chunks), batch_size):

            batch = chunks[start:start + batch_size]

            self.collection.add(

                ids=[c.id for c in batch],

                metadatas=[self._own_metadata(c) for c in batch],

                embeddings=[c.embedding for c in batch]

            )



    def _own_metadata(
        self,
        chunk: KnowledgeChunk
    ) -> dict:

        # Store only what the metadata tree does not already say.
        links = {"knowledge_unit_id": chunk.knowledge_unit_id}

        if chunk.hkr_node_id:
            links["hkr_node"] = chunk.hkr_node_id

        inherited = self._full_metadata(links)

        values = {
            "source": chunk.source,
            "chunk": chunk.chunk_index,
            "page": chunk.page,
            "last_page": chunk.last_page
        }

        return {
            **links,
            **{
                key: value
                for key, value in values.items()
                if value is not None and inherited.get(key) != value
            }
        }



    def _full_metadata(
        self,
        stored: dict
    ) -> dict:

        # AIs built by older versions have all their metadata in ChromaDB,
        # so stored values are used as they are.
        metadata = {
            **self.tree.resolve_metadata(stored.get("hkr_node")),
            **stored
        }

        if "page" in metadata:
            metadata.setdefault("last_page", metadata["page"])

        return metadata



    def count(self) -> int:

        return self.collection.count()



    def sources(self) -> list[str]:

        # The files of this AI, oldest first. Older versions stored the file
        # on every chunk, newer ones store it once, on the book.
        stored = self.collection.get(include=["metadatas"])["metadatas"]

        return list(
            dict.fromkeys(
                [m["source"] for m in stored if "source" in m]
                + [
                    node.metadata["source"]
                    for node in self.tree.nodes.values()
                    if node.level == "book" and "source" in node.metadata
                ]
            )
        )



    def original_of(self, source: str) -> str | None:

        # Where the user's own file was when it was added.
        for node in self.tree.nodes.values():
            if node.level == "book" and node.metadata.get("source") == source:
                return node.metadata.get("original")

        return None



    def chapters_of(self, source: str) -> list[dict]:

        # The chapters of a file, in order, each with its first page.
        books = {
            node.id for node in self.tree.nodes.values()
            if node.level == "book" and node.metadata.get("source") == source
        }

        chapters = {
            node.id: {"title": node.metadata["chapter"], "page": None}
            for node in self.tree.nodes.values()
            if node.level == "chapter" and node.parent_id in books
        }

        for node in self.tree.nodes.values():
            chapter = chapters.get(node.parent_id)

            if chapter and node.level == "page" and chapter["page"] is None:
                chapter["page"] = node.metadata["page"]

        return list(chapters.values())



    def figures_of(self, source: str) -> list[dict]:

        # The figures of a file, in order, each with its page, caption and box.
        books = {
            node.id for node in self.tree.nodes.values()
            if node.level == "book" and node.metadata.get("source") == source
        }

        return [
            node.metadata for node in self.tree.nodes.values()
            if node.level == "figure" and node.parent_id in books
        ]



    def next_unit_number(self) -> int:

        # Not the number of chunks: after removing a file, that number can
        # already belong to a chunk of another file.
        stored = self.collection.get(include=["metadatas"])["metadatas"]

        used = [
            int(number)
            for metadata in stored
            for number in re.findall(r"\d+$", metadata.get("knowledge_unit_id", ""))
        ]

        return max(used, default=0) + 1



    def _chunks_of(self, source: str) -> list[tuple[str, dict]]:

        # The ID and the stored metadata of every chunk of one file.
        stored = self.collection.get(include=["metadatas"])

        return [
            (chunk_id, metadata)
            for chunk_id, metadata in zip(stored["ids"], stored["metadatas"])
            if self._full_metadata(metadata).get("source") == source
        ]



    def get_short_file(
        self,
        source: str,
        query_embedding: list[float],
        most_chunks: int
    ) -> list[dict]:
        """
        Return every chunk of a file, or nothing if it has more than that.
        """

        chunks = self._chunks_of(source)

        if len(chunks) > most_chunks:
            return []

        return self.get_by_knowledge_units(
            [metadata["knowledge_unit_id"] for _, metadata in chunks],
            query_embedding
        )



    def remove_source(self, source: str) -> set[str]:
        """
        Remove one file. Return the IDs of its knowledge units and its places
        in the metadata tree, which the idea graph refers to.
        """

        removed = self._chunks_of(source)

        ids = [chunk_id for chunk_id, _ in removed]

        batch_size = self.client.get_max_batch_size()

        # The metadata goes last. If this is cut off, the file is still
        # listed and can be removed again.
        for start in range(0, len(ids), batch_size):
            self.collection.delete(ids=ids[start:start + batch_size])

        self.texts.remove(ids)

        self.tree.clear_book(source)

        return {
            metadata[key]
            for _, metadata in removed
            for key in ("knowledge_unit_id", "hkr_node")
            if key in metadata
        }



    def _get_texts(
        self,
        ids: list[str],
        documents: list[str | None]
    ) -> list[str]:

        # AIs built by older versions still have their text in ChromaDB.
        missing = [
            chunk_id
            for chunk_id, document in zip(ids, documents)
            if document is None
        ]

        saved = self.texts.load(missing) if missing else {}

        if len(saved) != len(missing):
            raise ValueError(
                f"Text is missing for {len(missing) - len(saved)} chunks "
                f"of '{self.collection_name}'. Rebuild this AI."
            )

        return [
            saved[chunk_id] if document is None else document
            for chunk_id, document in zip(ids, documents)
        ]



    def search(
        self,
        query_embedding,
        top_k=5
    ):


        result = self.collection.query(

            query_embeddings=[
                query_embedding
            ],

            n_results=top_k,


            include=[

                "documents",

                "metadatas",

                "distances"

            ]

        )


        chunks = []


        documents = self._get_texts(
            result["ids"][0],
            result["documents"][0]
        )

        metadatas = [
            self._full_metadata(metadata)
            for metadata in result["metadatas"][0]
        ]

        distances = result["distances"][0]



        for doc, metadata, distance in zip(

            documents,

            metadatas,

            distances

        ):


            chunks.append(

                {

                    "text": doc,

                    "metadata": metadata,

                    "distance": distance,


                    "hkr_node_id":
                        metadata.get(
                            "hkr_node"
                        ),


                    "knowledge_unit_id":
                        metadata.get(
                            "knowledge_unit_id"
                        )

                }

            )


        return chunks



    def get_by_hkr_nodes(
        self,
        node_ids: list[str],
        query_embedding: list[float] | None = None
    ):

        return self._get_by("hkr_node", node_ids, query_embedding)



    def get_by_knowledge_units(
        self,
        unit_ids: list[str],
        query_embedding: list[float] | None = None
    ):

        return self._get_by("knowledge_unit_id", unit_ids, query_embedding)



    def _get_by(
        self,
        key: str,
        values: list[str],
        query_embedding: list[float] | None
    ) -> list[dict]:

        # With a query embedding, each chunk also gets its real distance to
        # the question, calculated the same way as in search().
        if not values:
            return []

        include = ["documents", "metadatas"]

        if query_embedding is not None:
            include.append("embeddings")

        result = self.collection.get(
            where={key: {"$in": values}},
            include=include
        )

        texts = self._get_texts(
            result["ids"],
            result["documents"]
        )

        chunks = []

        for i, (text, stored) in enumerate(zip(texts, result["metadatas"])):

            metadata = self._full_metadata(stored)

            distance = None

            if query_embedding is not None:
                difference = (
                    numpy.asarray(result["embeddings"][i])
                    - numpy.asarray(query_embedding)
                )
                distance = float(difference @ difference)

            chunks.append(
                {
                    "text": text,
                    "source": metadata.get("source"),
                    "chunk": metadata.get("chunk"),
                    "page": metadata.get("page"),
                    "last_page": metadata.get("last_page"),
                    "chapter": metadata.get("chapter"),
                    "name": metadata.get("name"),
                    "sheet": metadata.get("sheet"),
                    "row": metadata.get("row"),
                    "last_row": metadata.get("last_row"),
                    "distance": distance,
                    "knowledge_unit_id": metadata.get("knowledge_unit_id"),
                    "hkr_node_id": metadata.get("hkr_node")
                }
            )

        return chunks



    def delete(self):

        self.client.delete_collection(

            self.collection_name

        )

        self.texts.delete()

        self.tree.delete()
