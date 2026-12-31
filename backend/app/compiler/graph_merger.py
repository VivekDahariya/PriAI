"""
Merges the concepts and relations of one file into those of an AI.

The compiler numbers concepts from C1 for every file, so new concepts get
the next free number here. The same concept in two files stays one concept.
"""

import re

from app.compiler.models import ConceptNode


def _get(item, name: str):
    return item[name] if isinstance(item, dict) else getattr(item, name)


def merge_concepts(existing, new) -> tuple[list[ConceptNode], dict[str, str]]:
    """Return all concepts, and the final ID of each new concept."""
    by_name = {
        _get(concept, "name").lower(): ConceptNode(
            id=_get(concept, "id"),
            name=_get(concept, "name"),
            chunk_ids=list(_get(concept, "chunk_ids")),
        )
        for concept in existing
    }

    used = [
        int(concept.id[1:])
        for concept in by_name.values()
        if re.fullmatch(r"C\d+", concept.id)
    ]
    next_number = max(used, default=0) + 1
    final_ids = {}

    for concept in new:
        key = concept.name.lower()

        if key not in by_name:
            by_name[key] = ConceptNode(id=f"C{next_number}", name=concept.name)
            next_number += 1

        merged = by_name[key]
        merged.chunk_ids = list(
            dict.fromkeys([*merged.chunk_ids, *concept.chunk_ids])
        )
        final_ids[concept.id] = merged.id

    return list(by_name.values()), final_ids


def remove_parts(
    concepts: list,
    relations: list,
    concept_relations: list,
    removed: set[str]
) -> tuple[list[ConceptNode], list, list]:
    """
    Take parts of a file out of the graph, with every concept that was only
    in them.
    """
    kept = []

    for concept in concepts:
        chunk_ids = [i for i in _get(concept, "chunk_ids") if i not in removed]

        if chunk_ids:
            kept.append(
                ConceptNode(
                    id=_get(concept, "id"),
                    name=_get(concept, "name"),
                    chunk_ids=chunk_ids
                )
            )

    gone = {_get(c, "id") for c in concepts} - {c.id for c in kept} | removed

    def is_kept(relation) -> bool:
        return not {_get(relation, "source"), _get(relation, "target")} & gone

    return (
        kept,
        [relation for relation in relations if is_kept(relation)],
        [relation for relation in concept_relations if is_kept(relation)]
    )


def add_new_relations(relations: list, new: list) -> None:
    """Add relations that are not in the list yet."""

    def key(relation):
        return tuple(
            _get(relation, name) for name in ("source", "target", "relation")
        )

    known = {key(relation) for relation in relations}

    for relation in new:
        if key(relation) not in known:
            known.add(key(relation))
            relations.append(relation)
