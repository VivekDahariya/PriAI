class ContextService:

    # The model reads the texts, the question and its own answer from one
    # window of 4,096 tokens. Texts that do not fit would push out the rules.
    MOST_TOKENS = 2600

    def __init__(
        self,
        max_chunks: int = 8
    ):

        self.max_chunks = max_chunks


    def select_chunks(
        self,
        retrieved_chunks: list[dict]
    ) -> list[dict]:
        """
        Pick the texts for the model. Chunks arrive best first.
        """

        selected = []
        seen = set()
        tokens = 0

        for chunk in retrieved_chunks:

            text = chunk.get("text", "").strip()

            if not text or text.lower() in seen:
                continue

            tokens += self._count_tokens(text)

            if len(selected) == self.max_chunks or (selected and tokens > self.MOST_TOKENS):
                break

            seen.add(text.lower())
            selected.append(chunk)

        return selected


    def _count_tokens(self, text: str) -> int:

        # Never too low for English, and close for Hindi and other scripts,
        # which need far more tokens per letter.
        return len(text.encode()) // 3 + 1
