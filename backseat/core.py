"""Persistence boundary, scoped evidence and bounded retrieval."""

import json
import os
import re
import sys
import zipfile
from pathlib import Path

from .memory import MemoryStore
from .provider import CodexProvider, LocalProvider


def data_dir():
    if os.environ.get("BACKSEAT_DATA"):
        return Path(os.environ["BACKSEAT_DATA"]).expanduser().resolve()
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Backseat Intelligence"
    return (
        Path(os.getenv("LOCALAPPDATA", Path.home() / ".local/share"))
        / "Backseat Intelligence"
    )


def provider(config):
    if config["mode"] == "Codex":
        return CodexProvider(
            model=config["model"],
            executable=config["cli"] or "codex",
            allow_hosted=config["consent"],
            allow_image=config["images"],
        )
    if config["mode"] == "Ollama":
        return LocalProvider(model=config["model"], allow_image=config["images"])
    raise ValueError("Select a model in Settings first.")


class Archive:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.frames = self.root / "evidence"
        self.frames.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.frames.is_symlink():
            raise ValueError("Evidence directory must be local")
        self.store = MemoryStore(self.root / "memory.sqlite3")

    def frame(self, row):
        path = Path(row.get("image_path") or "")
        if (
            path.parent == self.frames
            and re.fullmatch("[0-9a-f]{32}\\.jpg", path.name)
            and not path.is_symlink()
            and path.is_file()
            and path.resolve().parent == self.frames
        ):
            return path
        return None

    def record(self, obs, session):
        record = dict(obs, session_id=session, modality=obs["kind"])
        if obs.get("image_path") and self.frame(obs) is None:
            raise ValueError("Unmanaged frame")
        record["text"] = " ".join(filter(None, [obs["summary"], obs.get("transcript")]))
        return self.store.add_observation(record)

    def visuals(self, session, through=None, limit=-1):
        return [
            r for r in self.store.visual_rows(session, through, limit) if self.frame(r)
        ]

    def recall(self, question, session=None):
        hits = {}
        for term in sorted(set(re.findall(r"\w{4,}", question)), key=len, reverse=True)[
            :4
        ]:
            for row in self.store.search(term, 4, session_id=session):
                hits[row["id"]] = row
        for row in self.store.context(limit=6, session_id=session):
            hits.setdefault(row["id"], row)
        return list(hits.values())[:10]

    def delete(self, key=None):
        if key is None:
            self.store.delete_all()
        else:
            self.store.delete(key)
        keep = {x.get("image_path") for x in self.store.export()["memories"]}
        for path in self.frames.glob("*.jpg"):
            if str(path) not in keep and self.frame({"image_path": str(path)}):
                path.unlink()

    def export(self, destination):
        data = self.store.export()
        with zipfile.ZipFile(
            destination, "x", compression=zipfile.ZIP_DEFLATED
        ) as file:
            for row in data["memories"]:
                image = self.frame(row)
                row.pop("image_path", None)
                if image:
                    row["image_path"] = "evidence/" + image.name
                    file.write(image, row["image_path"])
            file.writestr(
                "memories.json", json.dumps(data, indent=2, ensure_ascii=False)
            )
