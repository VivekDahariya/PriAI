from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.api import build
from app.services.library_service import LibraryService

router = APIRouter()

library = LibraryService()


class Details(BaseModel):
    name: str
    subject: str = ""
    description: str = ""


class NewFiles(BaseModel):
    # Files on this computer.
    paths: list[str]


class OneFile(BaseModel):
    id: str


class OneFigure(BaseModel):
    # The ID of its file.
    id: str
    page: int
    box: list[float]


@router.get("/ais")
def list_ais():
    return library.list_all()


@router.get("/ais/{ai_id}")
def get_ai(ai_id: str):
    return _need(ai_id)


@router.patch("/ais/{ai_id}")
def change_details(ai_id: str, details: Details):

    _need(ai_id)

    return _explained(
        lambda: library.change_details(
            ai_id,
            details.name,
            details.subject,
            details.description
        )
    )


@router.post("/ais/{ai_id}/files")
def add_files(ai_id: str, files: NewFiles):

    _need(ai_id)

    return _explained(lambda: build.jobs.add_files(ai_id, files.paths))


@router.post("/ais/{ai_id}/files/remove")
def remove_file(ai_id: str, file: OneFile):

    _need(ai_id, free=True)

    return _explained(lambda: library.remove_file(ai_id, file.id))


@router.post("/ais/{ai_id}/figure")
def get_figure(ai_id: str, figure: OneFigure):

    _need(ai_id)

    return _explained(
        lambda: library.draw_figure(ai_id, figure.id, figure.page, figure.box)
    )


@router.post("/ais/{ai_id}/build")
def build_again(ai_id: str):

    _need(ai_id)

    return _explained(lambda: build.jobs.build_again(ai_id))


@router.delete("/ais/{ai_id}")
def delete_ai(ai_id: str):

    _need(ai_id, free=True)

    library.delete(ai_id)

    return {
        "success": True,
        "message": "AI deleted successfully."
    }


def _need(ai_id: str, free: bool = False) -> dict:

    ai = library.get(ai_id)

    if ai is None:
        raise HTTPException(
            status_code=404,
            detail="This AI no longer exists."
        )

    if free and build.jobs.is_busy(ai_id):
        raise HTTPException(
            status_code=400,
            detail=f"{ai['name']} is being built. Wait until it is finished, or stop it."
        )

    return ai


def _explained(action):
    """Services raise ValueError with a text for the user."""

    try:
        return action()

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
