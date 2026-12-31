"""
Starts the backend for the desktop app: python -m app.desktop

It uses any free port and prints it as PRIAI_PORT=<port>. Only this computer
can connect. When the app closes or crashes, its end of the pipe closes too,
and the backend finishes its current work and stops.
"""

import socket
import sys
import threading

import uvicorn

from app.api.build import jobs
from app.api.settings import models
from app.generation import ollama_server
from app.main import app


def main():

    server = uvicorn.Server(
        uvicorn.Config(app, log_level="warning")
    )

    def stop_with_app():
        sys.stdin.buffer.read()
        server.should_exit = True

    threading.Thread(target=stop_with_app, daemon=True).start()

    with socket.socket() as connection:
        connection.bind(("127.0.0.1", 0))

        # The app can connect from here on. Requests wait until the
        # server is ready.
        connection.listen()

        print(f"PRIAI_PORT={connection.getsockname()[1]}", flush=True)

        server.run(sockets=[connection])

    # Nothing may be cut off while it is being saved.
    jobs.stop(wait=True)

    models.stop_download(wait=True)

    ollama_server.stop()


if __name__ == "__main__":
    main()
