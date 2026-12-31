import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("resource")

# Runs separately, because the limit has to be low before ChromaDB starts.
SCRIPT = """
import resource
from app.storage.chroma import ChromaVectorStore
from app.storage.models import KnowledgeChunk

hard = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
resource.setrlimit(resource.RLIMIT_NOFILE, (256, hard))

for ai in range(25):
    ChromaVectorStore(f"ai_{ai}").add([
        KnowledgeChunk(id=str(i), text=f"text {i}", source="a.pdf",
                       chunk_index=i, embedding=[1.0, float(i)])
        for i in range(12)
    ])

for _ in range(6):
    for ai in range(25):
        assert len(ChromaVectorStore(f"ai_{ai}").search([1.0, 1.0])) == 5

print("ALL READABLE")
"""


def test_many_ais_stay_readable_with_the_macos_file_limit(tmp_path):
    backend = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(backend)},
        capture_output=True,
        text=True,
    )
    assert "ALL READABLE" in result.stdout, result.stderr[-500:]
