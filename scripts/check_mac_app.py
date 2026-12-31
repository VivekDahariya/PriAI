"""
Checks the parts of the Mac app. build_mac_app.py runs it with the Python that
the app brings, in an empty folder.
"""

import contextlib
import io
import sys
from pathlib import Path

import fitz

NOTES = (
    "A lens bends light towards one point, which is called the focus. The distance between the lens "
    "and the focus is the focal length. The focal length of the blue lens is 35 centimetres."
)
QUESTION = "What is the focal length of the blue lens?"


def main() -> None:

    for module in list(sys.modules.values()):
        path = getattr(module, "__file__", None)
        if path and not Path(path).is_relative_to(Path(sys.prefix)) and path != __file__:
            sys.exit(f"{path} is not part of the app")

    with fitz.open() as document:
        document.new_page().insert_textbox((50, 50, 500, 300), NOTES)
        document.save("Lens.pdf")

    # The same import that starts the backend.
    import app.desktop  # noqa: F401
    from app.services.build_service import BuildService

    with contextlib.redirect_stdout(io.StringIO()):
        BuildService().build("Lens", ["Lens.pdf"])

    print("  an AI was built", flush=True)

    from app.generation import ollama_server
    from app.generation.answer_models import CATALOG
    from app.services.chat_service import ChatService

    try:
        models = ollama_server.installed_models(start=True)

        if CATALOG[0].name not in models:
            print("  Ollama starts. No answer was written, because the answer model is not on this computer")
            return

        *_, end = ChatService().stream("lens", QUESTION)
        answer = end["turn"]["answer"]

        if "35" not in answer:
            sys.exit(f"The answer is wrong: {answer or 'none'}")

        print(f"  it answered: {answer}")

    finally:
        ollama_server.stop()


if __name__ == "__main__":
    main()
