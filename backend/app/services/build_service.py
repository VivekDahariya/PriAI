import hashlib
from collections.abc import Callable

from app.embeddings.model import load_embedding_model

from app.compiler.concept_relation_store import ConceptRelationStore
from app.compiler.compiler import KnowledgeCompiler
from app.compiler.concept_store import ConceptStore
from app.compiler.graph_merger import add_new_relations, merge_concepts
from app.compiler.relation_store import RelationStore

from app.ingestion.extractor import find_picture_pages
from app.ingestion.loader import load_chapters, load_figures, load_file
from app.processing.pipeline import pages_without_text, process_content

from app.registry.manager import RegistryManager
from app.retrieval.confidence import confidence_cutoff
from app.services.context_service import ContextService

from app.storage.ai_data import delete_ai_data
from app.storage.chroma import ChromaVectorStore
from app.storage.models import KnowledgeChunk

from app.utils.file_manager import original_name
from app.utils.slug import generate_ai_id


# Small enough to show progress and to stop quickly, large enough to be fast.
BATCH_SIZE = 64

# Where each kind of work starts within a file, and how much of it it is.
LINKING = (0, 1 / 3)
LEARNING = (1 / 3, 2 / 3)


class BuildService:

    def __init__(self):

        self.embedding_model = load_embedding_model()

        self.registry = RegistryManager()

        self.compiler = KnowledgeCompiler()

        self.relation_store = RelationStore()

        self.concept_store = ConceptStore()

        self.concept_relation_store = ConceptRelationStore()


    def build(
        self,
        ai_name: str,
        files: list[str],
        ai_id: str | None = None,
        subject: str | None = None,
        description: str | None = None,
        report: Callable = lambda **changes: None,
        originals: dict[str, str] | None = None,
        replaces: str | None = None
    ):
        """
        Build an AI, or add files to one that exists.

        report is called with every step, and may raise an error to stop the
        build. A new AI that is stopped or fails leaves nothing behind.

        originals says where the user's own files are that were copied. With
        replaces, the finished AI takes the place of the one with that ID.
        """

        ai_id = ai_id or generate_ai_id(ai_name)

        is_new = not ChromaVectorStore.exists(ai_id)

        try:
            self._build(
                ai_id, ai_name, files, subject, description, report,
                originals or {}, replaces
            )

        except BaseException:
            if is_new:
                delete_ai_data(ai_id)

            raise


    def _build(
        self,
        ai_id: str,
        ai_name: str,
        files: list[str],
        subject: str | None,
        description: str | None,
        report: Callable,
        originals: dict[str, str],
        replaces: str | None
    ):

        print(f"\n🤖 Building AI: {ai_name}")
        print(f"🆔 AI ID: {ai_id}")

        all_chunks = []


        # ----------------------------------------
        # Read every file first, so an unreadable
        # file stops the build before saving anything
        # ----------------------------------------

        documents = []

        for index, file_path in enumerate(files):

            print(f"\n📄 Loading: {file_path}")

            report(stage="reading", file=index)

            try:
                content = load_file(file_path)

                chunks = process_content(content, load_chapters(file_path))

            except ValueError as error:
                raise ValueError(
                    f"{original_name(file_path)}: {error}"
                ) from error

            if not chunks:

                raise ValueError(
                    f"No readable text found in {original_name(file_path)}. "
                    "Scanned pages and pictures can't be read yet."
                )

            empty = pages_without_text(content)

            if empty:

                report(
                    picture_pages=(
                        index,
                        find_picture_pages(file_path, empty)
                    )
                )

            documents.append(
                (file_path, chunks, load_figures(file_path))
            )


        report(stage="learning", sizes=[len(chunks) for _, chunks, _ in documents])

        store = ChromaVectorStore(ai_id)


        concepts = self.concept_store.load(ai_id)

        relations = self.relation_store.load(ai_id)

        concept_relations = self.concept_relation_store.load(ai_id)

        # Numbers continue across files, so two files never share an ID.
        next_unit = store.next_unit_number()


        for index, (file_path, chunks, figures) in enumerate(documents):

            print("🧹 Processing...")

            def report_part(action, share, part):

                # Learning takes about twice as long as linking.
                start, size = LINKING if action == "linking" else LEARNING

                report(
                    file=index,
                    action=action,
                    done=start + size * share,
                    page=chunks[part].group.get("page")
                )

            compiled = self.compiler.compile(

                document_name=original_name(file_path),

                document_metadata={
                    "source": file_path,
                    **(
                        {"original": originals[file_path]}
                        if file_path in originals else {}
                    )
                },

                tree=store.tree,

                chunks=[chunk.text for chunk in chunks],

                locations=[
                    (chunk.groups, chunk.place)
                    for chunk in chunks
                ],

                first_unit=next_unit,

                on_chunk=lambda i: report_part("linking", i / len(chunks), i)

            )

            next_unit += len(compiled.units)

            # Kept with the file, so they are found, moved and removed with it.
            for figure in figures:

                store.tree.add_child(
                    parent_id=compiled.document.root_node,
                    level="figure",
                    metadata={
                        "page": figure.page,
                        "caption": figure.caption,
                        "box": list(figure.box)
                    }
                )


            concepts, concept_ids = merge_concepts(
                concepts,
                compiled.concepts
            )

            add_new_relations(
                relations,
                compiled.relations
            )

            add_new_relations(
                concept_relations,
                [
                    relation.model_copy(
                        update={
                            "source": concept_ids[relation.source],
                            "target": concept_ids[relation.target]
                        }
                    )
                    for relation in compiled.concept_relations
                ]
            )


            print(
                f"📦 {len(compiled.units)} chunks created"
            )


            # Batches are much faster than one chunk at a time.
            embeddings = []

            for start in range(0, len(compiled.units), BATCH_SIZE):

                report_part("learning", start / len(chunks), start)

                embeddings.extend(
                    self.embedding_model.encode(
                        [
                            unit.text
                            for unit in compiled.units[start:start + BATCH_SIZE]
                        ]
                    )
                )

            report(file=index, done=1)

            for chunk_index, (chunk, unit, embedding) in enumerate(
                zip(chunks, compiled.units, embeddings)
            ):

                chunk_id = hashlib.md5(
                    f"{ai_id}_{file_path}_{unit.id}".encode()
                ).hexdigest()

                all_chunks.append(

                    KnowledgeChunk(

                        id=chunk_id,

                        knowledge_unit_id=unit.id,

                        text=unit.text,

                        source=file_path,

                        chunk_index=chunk_index,

                        embedding=embedding,

                        hkr_node_id=unit.hkr_node_id,

                        page=chunk.group.get("page"),

                        last_page=chunk.place.get(
                            "last_page",
                            chunk.group.get("page")
                        )

                    )

                )


        total_chunks = len(all_chunks)


        # ----------------------------------------
        # Store all documents together, so they
        # share one word dictionary
        # ----------------------------------------

        print("💾 Storing...")

        # The last moment to stop: from here on, everything is saved.
        report(stage="saving")


        store.add(

            all_chunks

        )

        self.concept_store.save(ai_id, concepts)

        self.relation_store.save(ai_id, relations)

        self.concept_relation_store.save(ai_id, concept_relations)


        # ----------------------------------------
        # Knowledge Density
        # ----------------------------------------

        # Counts everything in the AI, including files added earlier.
        total_chunks = store.count()

        if total_chunks < 100:

            density = "Low"

        elif total_chunks < 1000:

            density = "Medium"

        else:

            density = "High"


        suggested_top_k = ContextService().max_chunks

        suggested_threshold = round(
            confidence_cutoff(total_chunks),
            3
        )


        # ----------------------------------------
        # Registry
        # ----------------------------------------

        self.registry.register(

            ai_id=ai_id,

            name=ai_name,

            documents=len(store.sources()),

            chunks=total_chunks,

            knowledge_density=density,

            suggested_top_k=suggested_top_k,

            suggested_threshold=suggested_threshold,

            subject=subject,

            description=description,

            replaces=replaces

        )


        print("\n━━━━━━━━━━━━━━━━━━━━━━━━━━")

        print("✅ AI Build Completed")

        print(f"AI Name      : {ai_name}")

        print(f"AI ID        : {ai_id}")

        print(f"Files        : {len(files)}")

        print(f"Total Chunks : {total_chunks}")

        print(f"Density      : {density}")

        print(f"Top-K        : {suggested_top_k}")

        print(f"Threshold    : {suggested_threshold}")

        print("━━━━━━━━━━━━━━━━━━━━━━━━━━")
