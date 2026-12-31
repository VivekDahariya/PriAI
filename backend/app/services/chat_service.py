import re
import traceback
from collections.abc import Iterator
from datetime import datetime

from app.generation.generator import Generator
from app.generation.marks import is_explained, is_the_whole_answer, read_marks
from app.generation.prompt_builder import PromptBuilder
from app.generation.templates import NOT_FOUND

from app.services.agreement_service import AgreementService
from app.services.context_service import ContextService
from app.services.figure_service import FigureService
from app.services.retrieval_service import RetrievalService
from app.services.small_talk import reply_to_small_talk
from app.services.source_service import SourceService
from app.services.support_service import SupportService, by_sentence

from app.storage.chat_history import ChatHistory
from app.storage.chroma import ChromaVectorStore

from app.utils.file_manager import original_name

# Answers for more marks are explanations, not one fact to compare.
MOST_MARKS_TO_COMPARE = 2

# Another way in which the model says that the files do not have the answer.
SAYS_NOTHING = re.compile(
    r"\W*(?:the|these) (?:\w+ )?texts? (?:do(?:es)?(?: not|n't)) (?:\w+ )?"
    r"(?:provide|mention|contain|say|state|specify|give|include|explain|define|describe|discuss)\b",
    re.IGNORECASE
)


class ChatService:


    def __init__(self):

        self.retriever = RetrievalService()

        self.context_service = ContextService()

        self.prompt_builder = PromptBuilder(
            self.retriever.extractor.nlp
        )

        self.generator = Generator()

        self.source_service = SourceService(
            self.retriever.embedding_model
        )

        self.figure_service = FigureService(
            self.retriever.embedding_model
        )

        self.support_service = SupportService()

        self.agreement_service = AgreementService(
            self.generator,
            self.source_service
        )



    def prepare(self) -> None:

        self.generator.prepare()



    def ask(
        self,
        ai_id: str,
        question: str
    ):
        """
        Answer in one go, with every text the model saw.
        """

        chunks, confidence = self._read(ai_id, question)

        search, marks = read_marks(question)

        return {

            "answer": self.generator.generate(
                self.prompt_builder.build(search, chunks, marks)
            ),

            "sources": chunks,

            "confidence": confidence

        }



    def stream(
        self,
        ai_id: str,
        question: str
    ) -> Iterator[dict]:
        """
        Answer for the app, step by step:

        {"type": "text"} for each new piece of the answer,
        {"type": "answer"} when it is complete, with its sources,
        {"type": "end"} after checking if the files agree.

        An answer that is complete is saved, also if the app is closed while
        the files are still being compared.
        """

        reply = reply_to_small_talk(
            question,
            lambda: [original_name(source) for source in ChromaVectorStore(ai_id).sources()]
        )

        if reply:
            yield from self._say(ai_id, question, reply)
            return

        chunks, confidence = self._read(ai_id, question)

        search, marks = read_marks(question)

        answer = ""
        left_out = []

        for text in self._write(search, marks, chunks, left_out):

            answer += text

            yield {"type": "text", "text": text}

        answer = answer.strip()

        found = bool(answer)

        sources = self.source_service.find(answer, chunks) if found else []

        turn = {
            "question": question,
            "answer": answer,
            # strong, weak or none, or talk for a reply to "hello"
            "match": (
                "none" if not found
                else "strong" if confidence["level"] == "high"
                else "weak"
            ),
            "sources": sources,
            "figures": self._figures(ai_id, search, answer, sources, chunks),
            # How many sentences the model added that the texts do not say.
            "left_out": len(left_out),
            "disagreement": [],
            "asked_at": datetime.now().isoformat()
        }

        try:

            yield {"type": "answer", "turn": turn}

            if found and (marks or 1) <= MOST_MARKS_TO_COMPARE:

                turn["disagreement"] = self.agreement_service.check(
                    search,
                    chunks,
                    confidence
                )

        except Exception:

            # The answer itself is complete, so it is not thrown away.
            traceback.print_exc()

        finally:

            ChatHistory(ai_id).add(turn)

        yield {"type": "end", "turn": turn}



    def _write(
        self,
        question: str,
        marks: int | None,
        chunks: list[dict],
        left_out: list[str]
    ) -> Iterator[str]:
        """
        Write the answer. A sentence that is not in the texts is never shown.
        """

        if is_explained(question, marks):

            pieces = self._write_once(question, marks, chunks, left_out, explain=True)

            start = next(pieces, None)

            if not left_out:

                if start is not None:
                    yield start
                    yield from pieces

                return

            # The main statement was not in the texts, so the rest explains
            # nothing. A short answer stays closer to what is written there.
            pieces.close()
            left_out.clear()

        yield from self._write_once(question, marks, chunks, left_out)



    def _write_once(
        self,
        question: str,
        marks: int | None,
        chunks: list[dict],
        left_out: list[str],
        explain: bool = False
    ) -> Iterator[str]:

        prompt = self.prompt_builder.build(question, chunks, marks, explain)

        return self.support_service.keep_supported(
            _until_answered(
                _hold_back_not_found(self.generator.stream(prompt)),
                question,
                marks
            ),
            question,
            chunks,
            left_out
        )



    def _figures(
        self,
        ai_id: str,
        question: str,
        answer: str,
        sources: list[dict],
        chunks: list[dict]
    ) -> list[dict]:

        try:
            return self.figure_service.find(
                ai_id, question, answer, sources, chunks
            )

        except Exception:

            # An answer is still good without a picture.
            traceback.print_exc()

            return []



    def _say(self, ai_id: str, message: str, reply: str) -> Iterator[dict]:

        turn = {
            "question": message,
            "answer": reply,
            "match": "talk",
            "sources": [],
            "figures": [],
            "left_out": 0,
            "disagreement": [],
            "asked_at": datetime.now().isoformat()
        }

        ChatHistory(ai_id).add(turn)

        yield {"type": "text", "text": reply}
        yield {"type": "answer", "turn": turn}
        yield {"type": "end", "turn": turn}



    def _read(self, ai_id: str, question: str):

        search, _ = read_marks(question)

        retrieved, confidence = self.retriever.retrieve_with_confidence(

            ai_id=ai_id,

            question=search

        )

        # Only chunks the model really sees can be sources.
        chunks = self.context_service.select_chunks(

            retrieved

        )

        return chunks, confidence



def _until_answered(
    pieces: Iterator[str],
    question: str,
    marks: int | None
) -> Iterator[str]:
    """
    Pass the answer on, but only its first sentence if that says everything,
    and nothing if it says that there is no answer.
    """

    for i, sentence in enumerate(by_sentence(pieces)):

        if i == 0 and SAYS_NOTHING.match(sentence):
            return

        yield sentence

        if i == 0 and marks is None and is_the_whole_answer(question, sentence):
            return



def _hold_back_not_found(pieces: Iterator[str]) -> Iterator[str]:
    """
    Pass the answer on, but nothing at all if it says that the files do not
    have it.
    """

    start = ""
    decided = False

    for piece in pieces:

        if decided:
            yield piece
            continue

        start += piece

        if NOT_FOUND.startswith(start.strip().upper()):
            continue

        if start.strip().upper().startswith(NOT_FOUND):
            return

        decided = True

        yield start.lstrip()

    if not decided and start.strip().upper() != NOT_FOUND:
        yield start.strip()
