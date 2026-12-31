from collections.abc import Iterator

import ollama

from app.generation.answer_models import chosen_model
from app.generation.ollama_server import ensure_model
from app.generation.templates import SYSTEM_TEMPLATE

# Room for the question, its texts and the answer. It has to be the same in
# every call, because Ollama loads the model again when it changes.
CONTEXT_TOKENS = 4096
ANSWER_TOKENS = 1000


class Generator:

    @property
    def model(self) -> str:

        # Asked every time, because the user can choose another one.
        return chosen_model()

    def prepare(self) -> None:
        """Load the model before the first question, which takes seconds."""

        model = self.model

        ensure_model(model)

        ollama.chat(
            model=model,
            messages=[],
            options={"num_ctx": CONTEXT_TOKENS}
        )

    def stream(
        self,
        prompt: str,
        system: str = SYSTEM_TEMPLATE,
        most_tokens: int = ANSWER_TOKENS
    ) -> Iterator[str]:
        """
        Yield the reply piece by piece. Closing the iterator stops the model.
        """

        model = self.model

        ensure_model(model)

        for part in ollama.chat(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt}
            ],
            options={
                # The same question gets the same answer every time.
                "temperature": 0,
                "num_ctx": CONTEXT_TOKENS,
                "num_predict": most_tokens
            },
            stream=True
        ):
            yield part["message"]["content"]

    def generate(
        self,
        prompt: str,
        system: str = SYSTEM_TEMPLATE,
        most_tokens: int = ANSWER_TOKENS
    ) -> str:

        return "".join(self.stream(prompt, system, most_tokens)).strip()
