from .metadata_resolver import MetadataResolver
from .models import KnowledgeDocument, MetadataNode
from .storage import HKRStorage, node_id


class HKRManager:
    """
    The metadata tree of one AI: book -> chapter -> page or
    sheet -> chunk. A file that has no chapters, pages or sheets skips them.

    Each value is stored once, on the group it belongs to, and everything
    below that group inherits it. Changes are kept in memory until save().
    Without an AI ID the tree is temporary and is never written to disk.
    """

    def __init__(self, ai_id: str | None = None):
        self.storage = HKRStorage(ai_id) if ai_id else None
        self.nodes = self.storage.load() if self.storage else {}
        self.metadata_resolver = MetadataResolver(self)

    def create_document(
        self,
        name: str,
        metadata: dict | None = None
    ) -> KnowledgeDocument:

        root = self._add(
            level="book",
            metadata={"name": name, **(metadata or {})},
            parent_id=None
        )

        return KnowledgeDocument(
            id=root.id,
            name=name,
            root_node=root.id
        )

    def add_child(
        self,
        parent_id: str,
        level: str,
        metadata: dict
    ) -> MetadataNode:

        if parent_id not in self.nodes:
            raise ValueError(f"Unknown parent node: {parent_id}")

        return self._add(level, metadata, parent_id)

    def _add(self, level, metadata, parent_id) -> MetadataNode:

        node = MetadataNode(
            id=node_id(len(self.nodes) + 1),
            level=level,
            metadata=metadata,
            parent_id=parent_id
        )

        self.nodes[node.id] = node

        return node

    def clear_book(self, source: str) -> None:
        """
        Forget a file and everything below it, and save that.

        The nodes stay as empty places, because the chunks of other files
        refer to theirs by position.
        """
        cleared = set()

        # A parent always comes before its children.
        for node in self.nodes.values():
            is_book = node.level == "book" and node.metadata.get("source") == source

            if is_book or node.parent_id in cleared:
                node.metadata = {}
                cleared.add(node.id)

        if cleared:
            self.save()

    def resolve_metadata(self, node_id):
        return self.metadata_resolver.resolve(node_id)

    def get_node(self, node_id):
        return self.nodes.get(node_id)

    def save(self) -> None:
        if self.storage and self.nodes:
            self.storage.save(self.nodes)

    def delete(self) -> None:
        self.nodes = {}

        if self.storage:
            self.storage.delete()
