import json
import os
from datetime import datetime
from threading import RLock


class RegistryManager:

    # Builds run in the background, while the user can rename another AI.
    _lock = RLock()

    def __init__(self):

        self.path = "registry.json"

        if not os.path.exists(self.path):
            self._save([])

    def _load(self):

        with open(self.path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _save(self, data):

        # The old list is replaced only once the new one is complete, so a
        # crash or a full disk never loses the user's AIs.
        temporary = f"{self.path}.tmp"

        with open(temporary, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
            f.flush()
            os.fsync(f.fileno())

        os.replace(temporary, self.path)

    def register(
        self,
        ai_id,
        name,
        documents,
        chunks,
        knowledge_density,
        suggested_top_k,
        suggested_threshold,
        subject=None,
        description=None,
        replaces=None
    ):
        """
        Add an AI, or update it if it exists. With replaces, it takes the
        place of the AI with that ID.
        """

        with self._lock:

            registry = self._load()

            # Building an AI again keeps what the user wrote about it, also
            # if that was changed during the build.
            old = next(
                (ai for ai in registry if ai["id"] in (ai_id, replaces)),
                {}
            )

            if old:
                name = old["name"]

            if subject is None:
                subject = old.get("subject", "")

            if description is None:
                description = old.get("description", "")

            registry = [
                ai for ai in registry
                if ai["id"] not in (ai_id, replaces)
            ]

            registry.append(
                {
                    "id": ai_id,
                    "name": name,
                    "subject": subject,
                    "description": description,
                    "documents": documents,
                    "chunks": chunks,
                    "created_at": datetime.now().isoformat(),
                    "knowledge_density": knowledge_density,
                    "suggested_top_k": suggested_top_k,
                    "suggested_threshold": suggested_threshold
                }
            )

            self._save(registry)

    def update(self, ai_id, **changes):

        with self._lock:

            registry = self._load()

            for ai in registry:

                if ai["id"] == ai_id:
                    ai.update(changes)

            self._save(registry)

    def is_name_taken(self, name, except_id=None):

        return any(
            ai["name"].casefold() == name.casefold()
            for ai in self._load()
            if ai["id"] != except_id
        )

    def get_ai(self, ai_id):

        registry = self._load()

        for ai in registry:

            if ai["id"] == ai_id:
                return ai

        return None

    def list_all(self):

        return self._load()

    def delete(self, ai_id):

        with self._lock:

            self._save(
                [
                    ai for ai in self._load()
                    if ai["id"] != ai_id
                ]
            )
