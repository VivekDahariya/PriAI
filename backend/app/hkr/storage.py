"""
Saves the metadata tree of one AI in database/hkr/<ai_id>.json.

A node is stored as [parent, level, metadata]. Nodes are numbered by their
position, starting at 1, and level names are stored once and referred to by
number. A parent of 0 means the node has no parent.
"""

import json
import os
from pathlib import Path

from .models import MetadataNode


def node_id(number: int) -> str:
    return f"#{number}"


class HKRStorage:

    def __init__(self, ai_id: str, root: str | Path = "database/hkr"):
        self.path = Path(root) / f"{ai_id}.json"

    def save(self, nodes: dict[str, MetadataNode]) -> None:
        numbers = {key: i for i, key in enumerate(nodes, start=1)}
        levels = list(dict.fromkeys(node.level for node in nodes.values()))

        data = {
            "levels": levels,
            "nodes": [
                [
                    numbers.get(node.parent_id, 0),
                    levels.index(node.level),
                    node.metadata
                ]
                for node in nodes.values()
            ]
        }

        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")

        try:
            with open(temporary, "w", encoding="utf-8") as file:
                json.dump(data, file, ensure_ascii=False, separators=(",", ":"))
                file.flush()
                os.fsync(file.fileno())

            os.replace(temporary, self.path)

        finally:
            temporary.unlink(missing_ok=True)

    def load(self) -> dict[str, MetadataNode]:
        if not self.path.exists():
            return {}

        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))

            return {
                node_id(number): MetadataNode(
                    id=node_id(number),
                    level=data["levels"][level],
                    metadata=metadata,
                    parent_id=node_id(parent) if parent else None
                )
                for number, (parent, level, metadata) in enumerate(
                    data["nodes"], start=1
                )
            }

        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise ValueError(
                f"Metadata file is damaged: {self.path}"
            ) from error

    def delete(self) -> None:
        self.path.unlink(missing_ok=True)
