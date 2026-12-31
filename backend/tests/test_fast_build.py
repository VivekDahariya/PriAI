import random
import re

from app.compiler.concept_extractor import ConceptExtractor
from app.compiler.concept_graph_optimizer import ConceptGraphOptimizer
from app.compiler.concept_models import ConceptNode, ConceptRelation
from app.compiler.concept_relation_builder import ConceptRelationBuilder


def simple_search(builder, text, concepts):
    """The plain way: compare the text with every concept."""
    text = builder.normalize(text)
    ordered = sorted(concepts, key=builder.concept_specificity, reverse=True)
    return [
        concept for concept in ordered
        if any(
            name and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text)
            for name in map(builder.normalize, [concept.name, *concept.aliases])
        )
    ]


def test_indexed_search_finds_exactly_the_same_concepts():
    builder = ConceptRelationBuilder()
    rng = random.Random(4)
    parts = ["force", "mass", "net", "e", "c++", "o'neill", "x-ray", "\u092c\u0932", "caf\u00e9", "3.5", "&"]
    for _ in range(300):
        concepts = [
            ConceptNode(f"C{i}", " ".join(rng.choices(parts, k=rng.randint(1, 3))),
                        aliases=[rng.choice(parts)] if rng.random() < 0.3 else [])
            for i in range(12)
        ]
        text = "".join(rng.choice(parts) + rng.choice([" ", " ", ", ", "", "-", ". "]) for _ in range(12))
        assert builder.find_concepts_in_text(text, concepts) == simple_search(builder, text, concepts)


def test_exact_search_picks_the_most_specific_concept():
    builder = ConceptRelationBuilder()
    concepts = [ConceptNode("C1", "Force"), ConceptNode("C2", "Net Force", aliases=["force"])]
    assert builder.find_exact_concept(" Force. ", concepts).id == "C2"
    assert builder.find_exact_concept("mass", concepts) is None
    assert builder.find_exact_concept("", concepts) is None


def test_every_relation_rule_is_still_used():
    builder = ConceptRelationBuilder()
    sentences = {
        "requires": "Alpha requires Beta.", "depends_on": "Alpha Depends on Beta.",
        "uses": "Alpha USES Beta.", "controls": "Alpha controls Beta.",
        "causes": "Alpha can cause Beta.", "calculates": "Alpha computes Beta.",
        "updates": "Alpha updates Beta.", "part_of": "Alpha is part of Beta.",
        "belongs_to": "Alpha belongs to Beta.", "trained_by": "Alpha trained by Beta.",
        "optimized_by": "Alpha optimized by Beta.", "used_to_train": "Alpha used to train Beta.",
    }
    concepts = [ConceptNode("C1", "Alpha"), ConceptNode("C2", "Beta")]
    for relation, sentence in sentences.items():
        unit = type("Unit", (), {"text": sentence})()
        found = {(r.source, r.relation, r.target) for r in builder.build(concepts, [unit])}
        assert ("C1", relation, "C2") in found, sentence


def test_long_chains_of_concepts_do_not_crash():
    count = 5000
    chain = [
        ConceptRelation(source=f"C{i}", target=f"C{i + 1}", relation="uses", weight=0.9, confidence=0.9)
        for i in range(count)
    ]
    weak = [
        ConceptRelation(source="C0", target=f"C{count}", relation="related_to", weight=0.5, confidence=0.6),
        ConceptRelation(source="C0", target="Other", relation="related_to", weight=0.5, confidence=0.6),
    ]
    # Only the link that adds something new is kept.
    assert ConceptGraphOptimizer().remove_redundant_related(chain + weak) == chain + weak[1:]


def test_each_phrase_is_parsed_only_once(monkeypatch):
    extractor = ConceptExtractor()
    text = "Neural networks need training data. Gradient descent trains neural networks."
    first = extractor.extract(text)
    assert "Neural networks" in first

    parsed = []
    pipe = extractor.nlp.pipe
    monkeypatch.setattr(extractor.nlp, "pipe", lambda texts: parsed.extend(texts) or pipe(texts))
    assert extractor.extract(text) == first
    assert parsed == []
