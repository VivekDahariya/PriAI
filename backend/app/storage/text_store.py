"""
Saves the text of one AI, compressed with that AI's own word dictionary.

Each AI has one file, database/text/<ai_id>.bin:

    checksum (4 bytes) | header size (4 bytes) | header | encoded text

The header is JSON with the dictionary words, the chunk IDs and the size of
each encoded chunk.
"""

import json
import os
import zlib
from pathlib import Path

from app.compiler.dictionary_builder import build_dictionary
from app.compiler.dictionary_encoder import DictionaryEncoder, to_bytes


class TextStore:

    def __init__(self, ai_id: str, root: str | Path = "database/text"):
        self.path = Path(root) / f"{ai_id}.bin"

    def save(self, texts: dict[str, str]) -> None:
        """
        Add chunk texts to this AI, keeping the ones already saved.

        The dictionary is rebuilt from all the text, so its numbers stay as
        short as possible when documents are added. The new file replaces the
        old one only after everything in it has been read back correctly.
        """
        self._write({**self.load(), **texts})

    def remove(self, chunk_ids: list[str]) -> None:
        """Remove chunk texts, also from the word dictionary."""
        if not chunk_ids or not self.path.exists():
            return

        texts = self.load()

        for chunk_id in chunk_ids:
            texts.pop(chunk_id, None)

        self._write(texts)

    def _write(self, merged: dict[str, str]) -> None:
        words = build_dictionary(merged.values())
        encoder = DictionaryEncoder(words)
        encoded = [encoder.encode(text) for text in merged.values()]

        header = to_bytes(json.dumps(
            {
                # Words never contain spaces, so a space separates them.
                "words": " ".join(words),
                "ids": list(merged),
                "sizes": [len(data) for data in encoded],
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ))

        content = len(header).to_bytes(4, "big") + header + b"".join(encoded)

        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")

        try:
            with open(temporary, "wb") as file:
                file.write(zlib.crc32(content).to_bytes(4, "big") + content)
                file.flush()
                os.fsync(file.fileno())

            if self._read(temporary) != merged:
                raise ValueError("Saved text does not match the original")

            os.replace(temporary, self.path)

        finally:
            temporary.unlink(missing_ok=True)

    def load(self, chunk_ids: list[str] | None = None) -> dict[str, str]:
        """Return original text by chunk ID, for all chunks or only some."""
        if not self.path.exists():
            return {}

        return self._read(self.path, chunk_ids)

    def delete(self) -> None:
        self.path.unlink(missing_ok=True)

    @staticmethod
    def _read(path: Path, chunk_ids: list[str] | None = None) -> dict[str, str]:
        data = path.read_bytes()

        if len(data) < 8 or zlib.crc32(data[4:]) != int.from_bytes(data[:4], "big"):
            raise ValueError(f"Text file is damaged: {path}")

        start = 8 + int.from_bytes(data[4:8], "big")
        header = json.loads(data[8:start].decode("utf-8", "surrogatepass"))
        encoder = DictionaryEncoder(header["words"].split())

        wanted = None if chunk_ids is None else set(chunk_ids)
        texts = {}

        for chunk_id, size in zip(header["ids"], header["sizes"]):
            if wanted is None or chunk_id in wanted:
                texts[chunk_id] = encoder.decode(data[start:start + size])

            start += size

        return texts
