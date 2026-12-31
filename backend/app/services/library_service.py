import base64
from datetime import datetime
from pathlib import Path

import fitz

from app.compiler.concept_relation_store import ConceptRelationStore
from app.compiler.concept_store import ConceptStore
from app.compiler.graph_merger import remove_parts
from app.compiler.relation_store import RelationStore
from app.ingestion.figures import draw_figure
from app.registry.manager import RegistryManager
from app.services.build_jobs import clean_name
from app.storage.ai_data import delete_ai_data, delete_copy
from app.storage.chat_history import ChatHistory
from app.storage.chroma import ChromaVectorStore
from app.utils.file_manager import UPLOAD_DIR, original_name


class LibraryService:
    """The user's AIs, each with the files it was built from."""

    def __init__(self):

        self.registry = RegistryManager()

        # Files only change with a build or a removal, so they are read once.
        self.files = {}

    def list_all(self) -> list[dict]:

        return [
            self._with_files(ai)
            for ai in self.registry.list_all()
        ]

    def get(self, ai_id: str) -> dict | None:

        ai = self.registry.get_ai(ai_id)

        return self._with_files(ai) if ai else None

    def change_details(
        self,
        ai_id: str,
        name: str,
        subject: str,
        description: str
    ) -> dict:
        """
        Change what the user wrote about an AI. Its ID stays the same.
        """

        name = clean_name(name)

        if self.registry.is_name_taken(name, except_id=ai_id):
            raise ValueError(
                f"You already have an AI called {name}. Choose another name."
            )

        self.registry.update(
            ai_id,
            name=name,
            subject=subject.strip(),
            description=description.strip()
        )

        return self.get(ai_id)

    def remove_file(self, ai_id: str, source: str) -> dict:
        """
        Make an AI forget one file. The others don't have to be read again.
        """

        store = ChromaVectorStore(ai_id)
        sources = store.sources()

        if source not in sources:
            raise ValueError("This file is no longer part of the AI.")

        if len(sources) == 1:
            raise ValueError(
                "An AI needs at least one file. Add another file first, "
                "or delete the AI."
            )

        self._remove_from_graph(ai_id, store.remove_source(source))

        delete_copy(source, except_ai=ai_id)

        self.registry.update(
            ai_id,
            documents=len(sources) - 1,
            chunks=store.count(),
            changed_at=datetime.now().isoformat()
        )

        return self.get(ai_id)

    def draw_figure(self, ai_id: str, source: str, page: int, box: list[float]) -> str:
        """
        Return a figure of a file as a picture that the app can show.
        """

        figures = ChromaVectorStore(ai_id).figures_of(source)

        # Older answers keep their figure when its file is removed or changed.
        if not any(
            figure["page"] == page and figure["box"] == box for figure in figures
        ):
            raise ValueError("This picture is no longer part of the AI.")

        try:
            with fitz.open(source) as document:
                picture = draw_figure(document, page, box)

        except Exception as error:
            raise ValueError("The file of this picture can't be opened.") from error

        return "data:image/png;base64," + base64.b64encode(picture).decode()

    def delete(self, ai_id: str) -> None:

        # First, so an AI is never listed without its data.
        self.registry.delete(ai_id)

        delete_ai_data(ai_id)

    def _remove_from_graph(self, ai_id: str, removed: set[str]) -> None:

        stores = (ConceptStore(), RelationStore(), ConceptRelationStore())

        graph = remove_parts(
            *(store.load(ai_id) for store in stores),
            removed
        )

        for store, part in zip(stores, graph):
            store.save(ai_id, part)

    def _with_files(self, ai: dict) -> dict:

        key = (ai["id"], ai["created_at"], ai.get("changed_at"))

        if key not in self.files:

            try:
                store = ChromaVectorStore(ai["id"])

                files = [
                    {
                        "id": source,
                        "name": original_name(source),
                        # Where the user's own file was, if that is known.
                        "original": store.original_of(source),
                        "chapters": store.chapters_of(source),
                        **self._size_and_date(Path(source))
                    }
                    for source in store.sources()
                ]

            except Exception as error:
                # One damaged AI must not hide the others.
                print(f"Could not read the files of '{ai['id']}': {error}")

                return {**ai, "files": None, "last_asked": None}

            self.files[key] = files

        return {
            **ai,
            "files": self.files[key],
            "last_asked": ChatHistory(ai["id"]).last_asked()
        }

    def _size_and_date(self, path: Path) -> dict:

        try:
            stat = path.stat()

        except OSError:
            # The file was moved or deleted.
            return {"size": None, "added": None}

        # PriAI's copy was made when the file was added. The date of a file
        # somewhere else says nothing about that.
        is_copy = path.resolve().parent == UPLOAD_DIR.resolve()

        return {
            "size": stat.st_size,
            "added": datetime.fromtimestamp(stat.st_mtime).isoformat() if is_copy else None
        }
