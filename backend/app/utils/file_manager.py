from pathlib import Path
import os
import re
import shutil
import uuid

from fastapi import UploadFile

UPLOAD_DIR = Path("database/uploads")

UPLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True
)


def save_upload(file: UploadFile):

    filename = f"{uuid.uuid4()}_{file.filename}"

    path = UPLOAD_DIR / filename

    with path.open("wb") as buffer:
        shutil.copyfileobj(
            file.file,
            buffer
        )

    return str(path)


def save_copy(file_path: str) -> str:
    """Copy a file from this computer into PriAI's own folder."""
    path = UPLOAD_DIR / f"{uuid.uuid4()}_{original_name(file_path)}"

    try:
        shutil.copyfile(file_path, path)

    except OSError as error:
        path.unlink(missing_ok=True)

        raise ValueError(
            f"{Path(file_path).name} could not be opened. "
            "It may have been moved or deleted."
        ) from error

    return str(path)


def keep_added_date(old_copy: str, new_copy: str) -> None:
    """
    The date of a copy says when the user added the file, so a copy that
    replaces another one gets its date.
    """
    if Path(old_copy).resolve().parent == UPLOAD_DIR.resolve():
        date = Path(old_copy).stat().st_mtime
        os.utime(new_copy, (date, date))


def original_name(file_path: str) -> str:
    """Return a file's name without the unique prefix added on upload."""
    return re.sub(
        r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}_",
        "",
        Path(file_path).name
    )
