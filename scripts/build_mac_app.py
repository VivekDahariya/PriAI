"""
Builds the Mac app for Apple Silicon: release/PriAI.dmg.

    backend/venv/bin/python scripts/build_mac_app.py

The app brings everything PriAI needs, so nobody has to install Python or
Ollama: its own Python with the packages of this venv, the model that searches,
and the part of Ollama that writes answers. Only the answer model is downloaded
later, inside the app.

It is signed without an Apple developer account. macOS therefore asks before it
opens the app for the first time on another Mac.
"""

import hashlib
import importlib.metadata
import json
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
RELEASE = ROOT / "release"

# Outside of the project. If that is in a folder that iCloud keeps in sync, like
# Documents, macOS adds marks to the app that a signature does not allow.
WORK = Path.home() / "Library/Caches/PriAI-build"
DOWNLOADS = WORK / "downloads"
RUNTIME = WORK / "runtime"

APP_ID = "com.vivekdahariya.priai"
EMBEDDING_MODEL = "models--BAAI--bge-small-en-v1.5"

# A Python that runs from any folder. The one of a venv does not.
PYTHON = (
    "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/"
    "cpython-3.13.18%2B20261215-aarch64-apple-darwin-install_only_stripped.tar.gz",
    "d48c41b0e03bb060c3a87e18b00e4b1947671fb0286fa6c9066e1637f40c82c8"
)
OLLAMA = (
    "https://github.com/ollama/ollama/releases/download/v0.40.9/ollama-darwin.tgz",
    "cdfaee591d3ba7753e1bb4ae28be228ef7488199f263b7f202e0eddc900c08f4"
)
OLLAMA_LICENSE = (
    "https://raw.githubusercontent.com/ollama/ollama/v0.40.9/LICENSE",
    "5934ed2ce0d15154bcdb9c85203210abac0da4314af34081e36df4599f90b226"
)

# The rest is for Intel Macs and for a kind of model that PriAI does not use.
OLLAMA_PROGRAMS = ("ollama", "llama-server")

# What this version of Ollama needs. Packages can ask for a newer one.
OLDEST_MACOS = (14, 0)

# What backend/app imports. Their own requirements are added.
PACKAGES = (
    "fastapi", "uvicorn", "python-multipart", "pydantic", "chromadb", "sentence-transformers",
    "huggingface-hub", "numpy", "spacy", "en-core-web-sm", "pymupdf", "openpyxl", "ollama"
)

# Required by ChromaDB and Hugging Face for things that PriAI never does, and large.
NOT_NEEDED = {"kubernetes", "onnxruntime", "hf-xet"}

PYTHON_EXTRAS = ("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3")
TORCH_EXTRAS = ("include", "share", "test")

ARM64 = 0x0100000C


def main() -> None:

    check_tools()

    shutil.rmtree(RUNTIME, ignore_errors=True)
    RUNTIME.mkdir(parents=True)

    say("Collecting Python and its packages")
    add_python()
    add_packages()

    say("Collecting PriAI, its search model and Ollama")
    add_backend()
    add_embedding_model()
    add_ollama()

    say("Testing them outside of this project")
    test_runtime()

    say("Building the app")
    app = build_app()
    sign(app)

    say("Packing PriAI.dmg, which takes a few minutes")
    image = pack(app)

    print(f"\nPriAI.dmg: {megabytes(image)} MB, installed {megabytes(app)} MB\n{image}")

    # A second PriAI next to the installed one would only be confusing.
    shutil.rmtree(app)


def say(text: str) -> None:

    print(f"\n{text}...", flush=True)


def stop(problem: str) -> None:

    sys.exit(f"STOPPED: {problem}")


def run(*command, **options) -> str:

    done = subprocess.run(
        [str(part) for part in command],
        capture_output=True,
        text=True,
        **options
    )

    if done.returncode:
        print((done.stdout + done.stderr)[-3000:])
        stop(f"{Path(str(command[0])).name} did not work")

    return done.stdout


def megabytes(path: Path) -> int:

    files = path.rglob("*") if path.is_dir() else [path]

    return round(sum(f.lstat().st_size for f in files if f.is_file() and not f.is_symlink()) / 1e6)


def check_tools() -> None:

    if sys.platform != "darwin" or os.uname().machine != "arm64":
        stop("this builds the app for Apple Silicon, on a Mac with Apple Silicon")

    if sys.version_info[:2] != (3, 13):
        stop("the venv needs Python 3.13, because the app brings that version")

    if not (FRONTEND / "node_modules").exists():
        stop("run npm install in the frontend folder first")

    if shutil.disk_usage(Path.home()).free < 6e9:
        stop("this needs 6 GB of free space")


def download(url: str, checksum: str) -> Path:

    DOWNLOADS.mkdir(parents=True, exist_ok=True)

    path = DOWNLOADS / f"{checksum[:8]}-{url.split('/')[-1]}"

    if not path.exists():

        print("  downloading", url.split("/")[-1], flush=True)

        partial = path.with_suffix(".part")

        # Not with Python: on many Macs it cannot check certificates.
        command = ["curl", "--fail", "--location", "--progress-bar", "--output", partial, url]

        if subprocess.run(command).returncode:
            stop("the download did not work. Check the internet connection and try again")

        partial.replace(path)

    with path.open("rb") as file:
        found = hashlib.file_digest(file, "sha256").hexdigest()

    if found != checksum:
        path.unlink()
        stop(f"{path.name} is not the file that was expected")

    return path


def add_python() -> None:

    with tarfile.open(download(*PYTHON)) as archive:
        archive.extractall(RUNTIME, filter="tar")

    library = RUNTIME / "python/lib/python3.13"

    for name in PYTHON_EXTRAS:
        shutil.rmtree(library / name, ignore_errors=True)

    # pip and the parts for windows made with Tk.
    shutil.rmtree(library / "site-packages")
    (library / "site-packages").mkdir()

    for folder in ("include", "share"):
        shutil.rmtree(RUNTIME / "python" / folder, ignore_errors=True)

    for pattern in ("tcl*", "tk*", "itcl*", "thread*", "libtcl*", "libtk*"):
        for path in (RUNTIME / "python/lib").glob(pattern):
            shutil.rmtree(path) if path.is_dir() else path.unlink()

    for path in library.glob("lib-dynload/_tkinter*"):
        path.unlink()

    for path in (RUNTIME / "python/bin").iterdir():
        if path.name != "python3.13":
            path.unlink()


def needed_packages() -> list[importlib.metadata.Distribution]:

    from packaging.requirements import Requirement

    found = {}
    waiting = list(PACKAGES)

    while waiting:

        name = re.sub(r"[-_.]+", "-", waiting.pop()).lower()

        if name in found or name in NOT_NEEDED:
            continue

        try:
            found[name] = importlib.metadata.distribution(name)

        except importlib.metadata.PackageNotFoundError:
            stop(f"the package {name} is missing in the venv")

        for line in found[name].requires or []:

            requirement = Requirement(line)

            if not requirement.marker or requirement.marker.evaluate({"extra": ""}):
                waiting.append(requirement.name)

    return list(found.values())


def add_packages() -> None:
    """
    Copy the packages of this venv, so the app has exactly those that PriAI
    was tested with.
    """

    target = RUNTIME / "python/lib/python3.13/site-packages"
    packages = [for_older_macos(package) for package in needed_packages()]

    for package in packages:

        if package.files is None:
            stop(f"it is not known which files belong to {package.name}")

        for file in package.files:

            # Programs for the terminal are outside of site-packages.
            if ".." in file.parts or file.suffix == ".pyc":
                continue

            source = Path(file.locate())

            if source.is_file():
                (target / file).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target / file)

    for name in TORCH_EXTRAS:
        shutil.rmtree(target / "torch" / name, ignore_errors=True)

    print(f"  {len(packages)} packages, {megabytes(target)} MB")


def for_older_macos(package: importlib.metadata.Distribution) -> importlib.metadata.Distribution:
    """
    pip chooses the package that fits this Mac best, which may not run on an
    older macOS. Take the same version made for that, if there is one.
    """

    needed = needed_macos(package)

    if needed <= OLDEST_MACOS:
        return package

    folder = WORK / "older" / package.name
    shutil.rmtree(folder, ignore_errors=True)

    done = subprocess.run(
        [
            sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
            "--no-deps", "--only-binary", ":all:", "--python-version", "3.13",
            "--platform", "macosx_{}_{}_arm64".format(*OLDEST_MACOS),
            "--target", folder, f"{package.name}=={package.version}"
        ],
        capture_output=True
    )

    if done.returncode:
        print("  {} {} needs macOS {}.{}".format(package.name, package.version, *needed))
        return package

    print("  {} {} for macOS {}.{}".format(package.name, package.version, *OLDEST_MACOS))

    return next(iter(importlib.metadata.distributions(path=[str(folder)])))


def needed_macos(package: importlib.metadata.Distribution) -> tuple[int, int]:

    tags = re.findall(
        r"macosx_(\d+)_(\d+)_(?:arm64|universal2)",
        package.read_text("WHEEL") or ""
    )

    # A package that lists several versions runs on the oldest of them.
    return min(((int(first), int(second)) for first, second in tags), default=(0, 0))


def add_backend() -> None:

    shutil.copytree(
        ROOT / "backend/app",
        RUNTIME / "backend/app",
        ignore=shutil.ignore_patterns("__pycache__", ".DS_Store")
    )

    # The app may not write into itself later, and starts faster this way.
    subprocess.run(
        [
            RUNTIME / "python/bin/python3.13", "-m", "compileall", "-q", "-j", "0",
            "--invalidation-mode", "unchecked-hash",
            RUNTIME / "python/lib/python3.13", RUNTIME / "backend"
        ],
        # A few packages contain templates that are no valid Python.
        capture_output=True
    )


def add_embedding_model() -> None:

    from huggingface_hub.constants import HF_HUB_CACHE

    source = Path(HF_HUB_CACHE) / EMBEDDING_MODEL
    target = RUNTIME / "models" / EMBEDDING_MODEL

    try:
        version = (source / "refs/main").read_text().strip()

    except OSError:
        stop("the search model is not on this computer. Build any AI in PriAI first")

    (target / "refs").mkdir(parents=True)
    (target / "refs/main").write_text(version)

    # The files themselves instead of links into the cache.
    shutil.copytree(source / "snapshots" / version, target / "snapshots" / version)


def add_ollama() -> None:

    folder = RUNTIME / "ollama"
    folder.mkdir()

    with tarfile.open(download(*OLLAMA)) as archive:

        for entry in archive:

            name = Path(entry.name).name

            if not entry.isfile() or name.startswith("._"):
                continue

            data = None

            if name in OLLAMA_PROGRAMS:
                data = only_arm64(archive.extractfile(entry).read())

            elif "LICENSE" in name or "NOTICE" in name:
                data = archive.extractfile(entry).read()

            if data:
                (folder / name).write_bytes(data)
                (folder / name).chmod(0o755 if name in OLLAMA_PROGRAMS else 0o644)

    if any(not (folder / name).exists() for name in OLLAMA_PROGRAMS):
        stop("the download of Ollama has other files than expected")

    shutil.copy(download(*OLLAMA_LICENSE), folder / "OLLAMA_LICENSE")


def only_arm64(program: bytes) -> bytes:
    """Take the half for Apple Silicon out of a program for both kinds of Mac."""

    magic, count = struct.unpack(">II", program[:8])

    if magic != 0xCAFEBABE:
        return program

    for i in range(count):

        kind, _, start, size, _ = struct.unpack(">IIIII", program[8 + 20 * i:28 + 20 * i])

        if kind == ARM64:
            return program[start:start + size]

    stop("Ollama has no part for Apple Silicon")


def test_runtime() -> None:
    """
    Build an AI and ask it something, with only the collected files.
    """

    folder = WORK / "test"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()

    print(
        run(
            RUNTIME / "python/bin/python3.13",
            ROOT / "scripts/check_mac_app.py",
            cwd=folder,
            env={
                "HOME": os.environ["HOME"],
                "PATH": "/usr/bin:/bin",
                "PYTHONPATH": str(RUNTIME / "backend"),
                "PYTHONNOUSERSITE": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONWARNINGS": "ignore",
                "HF_HUB_CACHE": str(RUNTIME / "models"),
                "HF_HUB_OFFLINE": "1",
                "PRIAI_OLLAMA": str(RUNTIME / "ollama/ollama"),
                # Not the one that may be running already.
                "OLLAMA_HOST": "127.0.0.1:11987"
            }
        ),
        end=""
    )

    shutil.rmtree(folder)


def build_app() -> Path:

    run("npm", "run", "build", cwd=FRONTEND)

    package = json.loads((FRONTEND / "package.json").read_text())

    # Vite already put every library into these files.
    source = WORK / "source"
    shutil.rmtree(source, ignore_errors=True)
    shutil.copytree(FRONTEND / "out", source / "out")

    (source / "package.json").write_text(
        json.dumps({
            **{key: package[key] for key in ("name", "version", "description", "main", "type")},
            "productName": "PriAI"
        })
    )

    (WORK / "Info.plist").write_bytes(
        plistlib.dumps({
            "LSMinimumSystemVersion": oldest_macos(),
            "NSHighResolutionCapable": True,
            # Asked by macOS when the user adds a file from there.
            **{
                f"NS{place}FolderUsageDescription": "PriAI reads the files that you add to an AI."
                for place in ("Documents", "Downloads", "Desktop")
            }
        })
    )

    built = WORK / "electron"
    shutil.rmtree(built, ignore_errors=True)

    run(
        FRONTEND / "node_modules/.bin/electron-packager", source, "PriAI",
        *platform_options(),
        f"--electron-version={electron_version()}",
        f"--app-bundle-id={APP_ID}",
        "--app-category-type=public.app-category.education",
        f"--icon={ROOT / 'assets/icon.icns'}",
        f"--extend-info={WORK / 'Info.plist'}",
        f"--out={built}",
        "--no-prune", "--asar",
        cwd=FRONTEND
    )

    app = WORK / "PriAI.app"
    shutil.rmtree(app, ignore_errors=True)
    next(built.glob("*/PriAI.app")).rename(app)

    add_licenses(app, next(built.iterdir()), package)

    for part in RUNTIME.iterdir():
        shutil.move(part, app / "Contents/Resources" / part.name)

    for path in (source, built, RUNTIME):
        shutil.rmtree(path)

    (WORK / "Info.plist").unlink()

    return app


def add_licenses(app: Path, electron: Path, package: dict) -> None:
    """
    Python, its packages and Ollama have theirs in their own folders.
    """

    folder = app / "Contents/Resources/licenses"
    folder.mkdir()

    shutil.copy(ROOT / "LICENSE", folder / "PriAI.txt")
    shutil.copy(electron / "LICENSE", folder / "Electron.txt")
    shutil.copy(electron / "LICENSES.chromium.html", folder / "Chromium.html")

    # What Vite put into the screens.
    for name in (*package["dependencies"], "scheduler", "tailwindcss"):

        text = next((FRONTEND / "node_modules" / name).glob("LICENSE*"), None)

        if text is None:
            stop(f"{name} has no license file")

        shutil.copy(text, folder / f"{name.replace('/', '-').lstrip('@')}.txt")


def platform_options() -> list[str]:

    return ["--platform=darwin", "--arch=arm64"]


def electron_version() -> str:

    return json.loads((FRONTEND / "node_modules/electron/package.json").read_text())["version"]


def oldest_macos() -> str:
    """The newest macOS that any part of the app asks for."""

    packages = importlib.metadata.distributions(
        path=[str(RUNTIME / "python/lib/python3.13/site-packages")]
    )

    return ".".join(map(str, max([OLDEST_MACOS, *map(needed_macos, packages)])))


def sign(app: Path) -> None:

    # Programs copied from the internet can carry marks that a signature may not have.
    run("xattr", "-cr", app)

    if marks := marked_files(app):
        print("\n".join(marks[:10]))
        stop("macOS put marks on the app again, so it can't be signed here")

    run("codesign", "--force", "--deep", "--sign", "-", app)
    run("codesign", "--verify", "--deep", "--strict", app)

    print(f"  signed, for macOS {plistlib.loads((app / 'Contents/Info.plist').read_bytes())['LSMinimumSystemVersion']} or newer")


def marked_files(app: Path) -> list[str]:

    return [
        line for line in run("xattr", "-r", app).splitlines()
        if "com.apple.FinderInfo" in line or "com.apple.ResourceFork" in line
    ]


def pack(app: Path) -> Path:

    folder = WORK / "image"
    image = WORK / "PriAI.dmg"

    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()

    # The user drags PriAI onto this link.
    (folder / "Applications").symlink_to("/Applications")
    run("ditto", app, folder / "PriAI.app")

    command = [
        "hdiutil", "create", "-volname", "PriAI", "-srcfolder", folder,
        "-format", "ULMO", "-ov", image
    ]

    # It can fail with "Resource busy" while macOS still looks at the new files.
    for _ in range(2):

        if subprocess.run(command, capture_output=True).returncode == 0:
            break

        time.sleep(10)

    else:
        run(*command)

    shutil.rmtree(folder)

    check_image(image)

    RELEASE.mkdir(exist_ok=True)

    return Path(shutil.move(image, RELEASE / image.name))


def check_image(image: Path) -> None:
    """Check the app the way another Mac gets it."""

    opened = WORK / "opened"
    opened.mkdir(exist_ok=True)

    run("hdiutil", "attach", image, "-nobrowse", "-readonly", "-mountpoint", opened)

    try:
        run("codesign", "--verify", "--deep", "--strict", opened / "PriAI.app")
        print("  the signature is still right inside of PriAI.dmg")

    finally:
        subprocess.run(["hdiutil", "detach", "-force", opened], capture_output=True)


if __name__ == "__main__":
    main()
