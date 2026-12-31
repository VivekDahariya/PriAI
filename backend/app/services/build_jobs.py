import filecmp
import threading
import time
import traceback
from collections.abc import Callable
from pathlib import Path

from app.registry.manager import RegistryManager
from app.storage.ai_data import delete_ai_data
from app.storage.chat_history import ChatHistory
from app.storage.chroma import ChromaVectorStore
from app.utils.file_manager import keep_added_date, original_name, save_copy
from app.utils.slug import unique_ai_id

# How much of the progress bar each stage takes. Learning is nearly all the
# work, so reading and saving only get a small part.
READING = 2
LEARNING = 95


class BuildStopped(Exception):
    pass


class BuildJob:
    """One build that runs in the background, and how far it is."""

    def __init__(
        self,
        kind: str,
        ai_id: str,
        name: str,
        paths: list[str],
        replaces: str | None = None
    ):

        self.started = time.monotonic()
        self.learning_started = None
        self.stopping = False
        self.sizes = [1] * len(paths)

        self.status = {
            # new, add (files to an AI) or again (every file of an AI)
            "kind": kind,
            "ai_id": ai_id,
            # The AI that stays in use until this one is finished.
            "replaces": replaces,
            "name": name,
            # building, done, stopped or failed
            "state": "building",
            # starting, reading, learning or saving
            "stage": "starting",
            "stopping": False,
            "percent": 0,
            "seconds": 0,
            "seconds_left": None,
            # The file being worked on, what is done with it, and its page.
            "file": None,
            "action": None,
            "page": None,
            "files": [
                {
                    "name": original_name(path),
                    "size": Path(path).stat().st_size if Path(path).is_file() else None,
                    # From 0 to 1.
                    "done": 0,
                    "picture_pages": []
                }
                for path in paths
            ],
            "problem": None
        }

    def report(
        self,
        stage=None,
        file=None,
        action=None,
        done=None,
        page=None,
        sizes=None,
        picture_pages=None
    ):
        if self.stopping:
            raise BuildStopped

        status = self.status

        if sizes:
            self.sizes = sizes
            self.learning_started = time.monotonic()

        if picture_pages:
            index, pages = picture_pages
            status["files"][index]["picture_pages"] = pages

        if stage:
            status["stage"] = stage

        if file is not None:
            status.update(file=file, action=action, page=page)

            if done is not None:
                status["files"][file]["done"] = done

        self._measure()

    def _measure(self):

        status = self.status

        share = sum(
            size * file["done"]
            for size, file in zip(self.sizes, status["files"])
        ) / sum(self.sizes)

        if status["stage"] == "learning":
            status["percent"] = int(READING + LEARNING * share)

            elapsed = time.monotonic() - self.learning_started

            # The first seconds say little about the whole build.
            if elapsed > 3 and share > 0.05:
                status["seconds_left"] = round(elapsed * (1 - share) / share)

        elif status["stage"] == "saving":
            status.update(percent=READING + LEARNING, seconds_left=None)

    def finish(self, state: str, problem: str | None = None):

        if state == "done":
            self.status["percent"] = 100

        self.status.update(
            problem=problem,
            seconds=round(time.monotonic() - self.started),
            seconds_left=None
        )

        # Last, because the app stops asking once the state changes.
        self.status["state"] = state


class BuildJobs:
    """Runs one build at a time, so it does not slow down the computer."""

    def __init__(self, get_builder: Callable):

        self.get_builder = get_builder
        self.registry = RegistryManager()
        self.lock = threading.Lock()
        self.job = None
        self.thread = None

    def start(
        self,
        name: str,
        subject: str,
        description: str,
        paths: list[str]
    ) -> dict:
        """Build a new AI."""

        name = clean_name(name)

        _need_files(paths)

        with self.lock:

            self._need_free()

            if self.registry.is_name_taken(name):
                raise ValueError(
                    f"You already have an AI called {name}. Choose another name."
                )

            return self._launch(
                BuildJob(
                    kind="new",
                    # Data of a removed AI can still exist, and must not be
                    # mixed into a new one.
                    ai_id=unique_ai_id(name, ChromaVectorStore.exists),
                    name=name,
                    paths=paths
                ),
                paths,
                subject=subject.strip(),
                description=description.strip()
            )

    def add_files(self, ai_id: str, paths: list[str]) -> dict:
        """Teach an AI more files. It only has to learn the new ones."""

        _need_files(paths)

        with self.lock:

            self._need_free()

            ai = self._need_ai(ai_id)

            known = ChromaVectorStore(ai_id).sources()

            for path in paths:
                if any(_is_same(path, source) for source in known):
                    raise ValueError(
                        f"{Path(path).name} is already in {ai['name']}."
                    )

            return self._launch(
                BuildJob("add", ai_id, ai["name"], paths),
                paths
            )

    def build_again(self, ai_id: str) -> dict:
        """
        Read every file of an AI again, in its newest version.

        The AI is built next to the old one, which is only replaced at the
        end. If the build stops or fails, nothing has changed.
        """

        with self.lock:

            self._need_free()

            ai = self._need_ai(ai_id)

            store = ChromaVectorStore(ai_id)

            sources = store.sources()

            _need_files(sources)

            return self._launch(
                BuildJob(
                    kind="again",
                    ai_id=unique_ai_id(ai["name"], ChromaVectorStore.exists),
                    name=ai["name"],
                    paths=sources,
                    replaces=ai_id
                ),
                sources,
                originals=[store.original_of(source) for source in sources]
            )

    def is_busy(self, ai_id: str) -> bool:

        return (
            self._is_running()
            and ai_id in (self.job.status["ai_id"], self.job.status["replaces"])
        )

    def _is_running(self) -> bool:

        return bool(self.thread and self.thread.is_alive())

    def _need_free(self) -> None:

        if self._is_running():
            raise ValueError(
                f"PriAI builds one AI at a time, and "
                f"{self.job.status['name']} is not finished yet."
            )

    def _need_ai(self, ai_id: str) -> dict:

        ai = self.registry.get_ai(ai_id)

        if ai is None:
            raise ValueError("This AI no longer exists.")

        return ai

    def _launch(self, job: BuildJob, paths: list[str], **options) -> dict:

        self.job = job
        self.thread = threading.Thread(
            target=self._run,
            args=(job, paths),
            kwargs=options,
            daemon=True
        )
        self.thread.start()

        return job.status

    def _run(self, job, paths, originals=None, subject=None, description=None):

        copies = {}
        state, problem = "failed", None
        replaces = job.status["replaces"]

        try:
            for path, original in zip(paths, originals or paths):
                job.report()
                copy, original = _copy_newest(path, original)
                copies[copy] = original

            self.get_builder().build(
                ai_name=job.status["name"],
                files=list(copies),
                ai_id=job.status["ai_id"],
                subject=subject,
                description=description,
                report=job.report,
                originals={c: o for c, o in copies.items() if o},
                replaces=replaces
            )
            state = "done"

        except BuildStopped:
            state = "stopped"

        except ValueError as error:
            problem = str(error)

        except Exception as error:
            traceback.print_exc()
            problem = f"Something went wrong inside PriAI: {error}"

        if state != "done":
            # The files were not used, so their copies are not kept.
            for copy in copies:
                Path(copy).unlink(missing_ok=True)

        elif replaces:
            try:
                ChatHistory(replaces).move_to(job.status["ai_id"])
                delete_ai_data(replaces)

            except Exception:
                # The new AI is complete. Only old data was left behind.
                traceback.print_exc()

        job.finish(state, problem)

    def status(self) -> dict | None:

        return self.job.status if self.job else None

    def stop(self, wait: bool = False) -> dict | None:

        if self.job and self.job.status["state"] == "building":
            self.job.stopping = True
            self.job.status["stopping"] = True

            if wait:
                self.thread.join()

        return self.status()


def clean_name(name: str) -> str:

    name = " ".join(name.split())

    if not name:
        raise ValueError("Give your AI a name.")

    return name


def _need_files(paths: list[str]) -> None:

    if not paths:
        raise ValueError("Add at least one PDF, text or Excel file.")


def _is_same(path: str, source: str) -> bool:

    try:
        return filecmp.cmp(path, source, shallow=False)

    except OSError:
        # A file that can't be opened is reported when it is copied.
        return False


def _copy_newest(path: str, original: str | None) -> tuple[str, str | None]:
    """
    Copy the user's own file, or PriAI's copy of it if that is all there is.
    """

    if path == original:
        # A file that the user is adding right now.
        return save_copy(path), original

    try:
        copy = save_copy(original or path)

    except ValueError:
        copy = save_copy(path)

    keep_added_date(path, copy)

    return copy, original
