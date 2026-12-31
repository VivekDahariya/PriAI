from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel
from fastapi import HTTPException
from fastapi import UploadFile
from fastapi import File
from fastapi import Form

from app.services.build_jobs import BuildJobs
from app.utils.file_manager import save_upload


router = APIRouter()


@lru_cache
def get_builder():
    # Loaded on first use: the AI models take several seconds to load,
    # and the app should open without waiting for them.
    from app.services.build_service import BuildService

    return BuildService()


jobs = BuildJobs(get_builder)


class NewAI(BaseModel):
    name: str
    subject: str = ""
    description: str = ""
    # Files on this computer.
    paths: list[str]


@router.post("/builds")
def start_build(new_ai: NewAI):

    try:
        return jobs.start(
            name=new_ai.name,
            subject=new_ai.subject,
            description=new_ai.description,
            paths=new_ai.paths
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


@router.get("/builds/current")
def get_build():
    return jobs.status()


@router.post("/builds/current/stop")
def stop_build():
    return jobs.stop()


@router.post("/build")
def build_ai(
    ai_name: str = Form(...),
    files: list[UploadFile] = File(...)
):
    paths = []

    try:
        for file in files:
            paths.append(
                save_upload(file)
            )

        get_builder().build(
            ai_name=ai_name,
            files=paths
        )

    except ValueError as error:
        # The files were not used, so their copies are not kept.
        for path in paths:
            Path(path).unlink(missing_ok=True)

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    return {
        "success": True,
        "message": "AI built successfully."
    }
