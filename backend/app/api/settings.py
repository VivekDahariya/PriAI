from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.generation.answer_models import AnswerModels
from app.registry.manager import RegistryManager

router = APIRouter()

models = AnswerModels()


class ModelName(BaseModel):
    name: str


@router.get("/model")
def get_model():
    return models.status()


@router.get("/model/choices")
def get_choices():
    return _explained(models.choices)


@router.post("/model/choose")
def choose_model(model: ModelName):
    return _explained(lambda: models.choose(model.name))


@router.post("/model/download")
def download_model(model: ModelName):
    return _explained(lambda: models.start_download(model.name))


@router.post("/model/download/stop")
def stop_download():
    return models.stop_download()


@router.get("/storage")
def get_storage():
    """How much space the AIs take, and where they are."""

    folder = Path("database").resolve()

    return {
        "folder": str(folder),
        "bytes": sum(
            path.stat().st_size
            for path in folder.rglob("*")
            if path.is_file()
        ),
        "ais": len(RegistryManager().list_all())
    }


def _explained(action):
    """These raise ValueError with a text for the user."""

    try:
        return action()

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
