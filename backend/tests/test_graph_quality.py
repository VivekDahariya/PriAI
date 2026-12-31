from app.processing.pipeline import process_document
from app.compiler.compiler import KnowledgeCompiler


def test_graph_quality():
    text = """
    Gradient Descent is an optimization algorithm used to train machine learning models.

    It works by calculating the gradient of the loss function with respect to model parameters.

    The learning rate controls the size of each parameter update.
    """

    chunks = process_document(text)

    compiler = KnowledgeCompiler()

    compiled = compiler.compile(
        "ML",
        chunks
    )

    assert any(
        r.relation == "calculates_gradient_of"
        for r in compiled.concept_relations
    )