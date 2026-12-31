import json
import traceback
from collections.abc import Iterator
from threading import Lock

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.registry.manager import RegistryManager
from app.storage.chat_history import ChatHistory

router = APIRouter()

registry = RegistryManager()

_lock = Lock()
_chat = None


def get_chat():
    # Loaded on first use, for the same reason as the builder in build.py.
    # The lock is for a question asked while chat is still being prepared.
    global _chat

    with _lock:

        if _chat is None:
            from app.services.chat_service import ChatService

            _chat = ChatService()

        return _chat


class ChatRequest(BaseModel):
    ai_id: str
    question: str = Field(max_length=2000)


class SavedAnswer(BaseModel):
    # Answers have no ID, but no two were asked at the same moment.
    asked_at: str
    saved: bool


@router.post("/chat")
def ask_ai(request: ChatRequest):

    response = get_chat().ask(
        ai_id=request.ai_id,
        question=request.question
    )

    return response


@router.post("/chat/prepare")
def prepare_chat():
    """Load everything a first question would have to wait for."""

    try:
        get_chat().prepare()

    except Exception as error:
        return {"problem": _explain(error)}

    return {"problem": None}


@router.post("/chat/stream")
def stream_answer(request: ChatRequest):
    """Answer with one JSON object per line. See ChatService.stream()."""

    _check(request.ai_id)

    question = " ".join(request.question.split())

    if not question:
        raise HTTPException(status_code=400, detail="Type a question first.")

    def lines() -> Iterator[str]:

        try:
            for event in get_chat().stream(request.ai_id, question):
                yield json.dumps(event, ensure_ascii=False) + "\n"

        except Exception as error:
            yield json.dumps({"type": "error", "problem": _explain(error)}) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson")


@router.get("/ais/{ai_id}/chat")
def get_history(ai_id: str):

    _check(ai_id)

    return ChatHistory(ai_id).load()


@router.post("/ais/{ai_id}/chat/clear")
def clear_history(ai_id: str):

    _check(ai_id)

    return ChatHistory(ai_id).clear()


@router.post("/ais/{ai_id}/chat/save")
def save_answer(ai_id: str, answer: SavedAnswer):

    _check(ai_id)

    try:
        return ChatHistory(ai_id).save(answer.asked_at, answer.saved)

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


def _check(ai_id: str) -> None:

    if registry.get_ai(ai_id) is None:
        raise HTTPException(status_code=404, detail="This AI no longer exists.")


def _explain(error: Exception) -> str:

    # These already say in plain words what happened.
    if isinstance(error, ValueError):
        return str(error)

    traceback.print_exc()

    if "requires more system memory" in str(error):
        return (
            "This answer model needs more memory than is free. Close other "
            "apps, or choose a smaller model in Settings."
        )

    if isinstance(error, ConnectionError):
        return "Ollama, which writes the answers, stopped. Ask again to restart it."

    return f"Something went wrong inside PriAI: {error}"
