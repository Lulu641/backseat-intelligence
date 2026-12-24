"""Local, evidence-linked memory storage. No network dependencies or model calls."""

from __future__ import annotations

import json
from contextlib import contextmanager, nullcontext
import math
import sqlite3
import threading
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

LAYERS = ("sensory", "working", "episodic", "semantic")
KINDS = ("observation", "context", "reflection", "concept", "hypothesis", "prediction")


def _utcnow() -> str:
    return datetime.now(UTC).isoformat()


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def _confidence(value: Any) -> float:
    result = float(value)
    if not math.isfinite(result) or not 0 <= result <= 1:
        raise ValueError("confidence must be finite and between zero and one")
    return result


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class MemoryStore:
    """Thread-safe SQLite store with distinct layer types and linked evidence.

    Evidence is metadata stored in SQLite, not managed filesystem paths. The
    capture component owns and must delete any retained media outside SQLite.
    """

    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA secure_delete=ON")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                source TEXT NOT NULL,
                application TEXT NOT NULL DEFAULT '',
                session_id TEXT NOT NULL DEFAULT '',
                layer TEXT NOT NULL CHECK (layer IN ('sensory','working','episodic','semantic')),
                kind TEXT NOT NULL CHECK (kind IN ('observation','context','reflection','concept','hypothesis','prediction')),
                text TEXT NOT NULL,
                confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
                evidence TEXT NOT NULL DEFAULT '[]',
                payload TEXT NOT NULL DEFAULT '{}',
                supersedes INTEGER REFERENCES memories(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS evidence_links (
                memory_id INTEGER NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
                evidence_id INTEGER NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
                PRIMARY KEY(memory_id, evidence_id)
            );
            CREATE INDEX IF NOT EXISTS memories_layer_id ON memories(layer,id);
            CREATE INDEX IF NOT EXISTS memories_session_id ON memories(session_id,id);
            CREATE INDEX IF NOT EXISTS memories_application ON memories(application);
            CREATE INDEX IF NOT EXISTS evidence_links_evidence ON evidence_links(evidence_id);
            CREATE INDEX IF NOT EXISTS memories_supersedes ON memories(supersedes);
        """)

    def _row(self, row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["evidence"] = json.loads(result["evidence"])
        payload = json.loads(result.pop("payload"))
        ids = self._db.execute(
            "SELECT evidence_id FROM evidence_links WHERE memory_id=? ORDER BY evidence_id",
            (result["id"],),
        ).fetchall()
        result["evidence_ids"] = [item[0] for item in ids]
        return {**payload, **result}

    @contextmanager
    def write_batch(self):
        with self._lock, self._db:
            self._batching = True
            try:
                yield
            finally:
                self._batching = False

    def _insert(
        self, memory: dict[str, Any], *, evidence_ids: Iterable[int] = ()
    ) -> int:
        layer = str(memory["layer"])
        kind = str(memory["kind"])
        if layer not in LAYERS or kind not in KINDS:
            raise ValueError("unsupported memory layer or kind")
        text = str(memory.get("text") or "")
        evidence = memory.get("evidence") or []
        if not isinstance(evidence, list):
            evidence = [evidence]
        ids = list(dict.fromkeys(int(item) for item in evidence_ids))
        if (
            kind in {"reflection", "concept", "hypothesis", "prediction", "context"}
            and not ids
        ):
            raise ValueError("derived memories require existing evidence IDs")
        if not text.strip():
            raise ValueError("memory text must not be empty")
        columns = {
            "timestamp",
            "source",
            "application",
            "session_id",
            "layer",
            "kind",
            "text",
            "confidence",
            "evidence",
            "supersedes",
            "evidence_ids",
            "id",
        }
        payload = {key: value for key, value in memory.items() if key not in columns}
        with (
            self._lock,
            nullcontext() if getattr(self, "_batching", False) else self._db,
        ):
            for item in ids:
                if (
                    self._db.execute(
                        "SELECT 1 FROM memories WHERE id=?", (item,)
                    ).fetchone()
                    is None
                ):
                    raise ValueError(f"unknown evidence ID: {item}")
            cur = self._db.execute(
                """
                INSERT INTO memories(timestamp,source,application,session_id,layer,kind,text,
                                     confidence,evidence,payload,supersedes)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """,
                (
                    str(memory.get("timestamp") or _utcnow()),
                    str(memory.get("source") or "unknown"),
                    str(memory.get("application") or memory.get("app") or ""),
                    str(memory.get("session_id") or ""),
                    layer,
                    kind,
                    text,
                    _confidence(memory.get("confidence", 1.0)),
                    _json(evidence),
                    _json(payload),
                    memory.get("supersedes"),
                ),
            )
            mid = int(cur.lastrowid)
            self._db.executemany(
                "INSERT INTO evidence_links VALUES (?,?)",
                [(mid, evidence_id) for evidence_id in ids],
            )
            return mid

    def add_observation(self, obs: dict[str, Any]) -> int:
        """Persist observed text; do not treat model-generated claims as observations."""
        item = dict(obs)
        item["text"] = (
            item.get("text")
            or item.get("summary")
            or item.get("transcript")
            or item.get("content")
        )
        item["layer"] = "sensory"
        item["kind"] = "observation"
        item.pop("supersedes", None)
        if not item["text"]:
            # Preserve useful measurements even without text or a transcript.
            item["text"] = str(item.get("description") or "Observation recorded")
        return self._insert(item)

    def add_working(
        self,
        text: str,
        evidence_ids: Iterable[int],
        *,
        confidence: float = 0.8,
        session_id: str = "",
    ) -> int:
        return self._insert(
            dict(
                text=text,
                layer="working",
                kind="context",
                source="working-context",
                session_id=session_id,
                confidence=confidence,
            ),
            evidence_ids=evidence_ids,
        )

    def add_reflection(
        self,
        text: str,
        evidence_ids: Iterable[int],
        *,
        confidence: float = 0.5,
        session_id: str = "",
        kind: str = "reflection",
        layer: str | None = None,
        source: str = "reflection",
        question: str = "",
        review_series: str = "",
    ) -> int:
        """Store explicit interpretations with evidence, distinct from observations."""
        if kind not in {"reflection", "concept", "hypothesis", "prediction"}:
            raise ValueError("invalid derived memory kind")
        chosen_layer = layer or ("semantic" if kind == "concept" else "episodic")
        if chosen_layer not in {"episodic", "semantic"}:
            raise ValueError("reflection must belong to episodic or semantic memory")
        return self._insert(
            dict(
                text=text,
                layer=chosen_layer,
                question=question,
                review_series=review_series,
                kind=kind,
                source=source,
                confidence=confidence,
                session_id=session_id,
            ),
            evidence_ids=evidence_ids,
        )

    def revise_theory(
        self,
        theory_id: int,
        text: str,
        evidence_ids: Iterable[int],
        *,
        confidence: float = 0.5,
    ) -> int:
        """Append a revision, retaining earlier belief and its evidentiary record."""
        with self._lock:
            old = self.get(theory_id)
            if old is None or old["kind"] not in {
                "hypothesis",
                "prediction",
                "concept",
            }:
                raise ValueError(
                    "revision requires a hypothesis, prediction or concept"
                )
            if self._db.execute(
                "SELECT 1 FROM memories WHERE supersedes=?", (theory_id,)
            ).fetchone():
                raise ValueError(
                    "theory was already superseded; revise the newest version"
                )
            return self._insert(
                dict(
                    text=text,
                    layer=old["layer"],
                    kind=old["kind"],
                    source="theory-revision",
                    confidence=confidence,
                    session_id=old["session_id"],
                    supersedes=theory_id,
                ),
                evidence_ids=evidence_ids,
            )

    def get(self, memory_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM memories WHERE id=?", (memory_id,)
            ).fetchone()
            return self._row(row) if row is not None else None

    def sessions(self, series=None):
        where = "kind='observation'"
        params = ()
        if series:
            where += " AND json_extract(payload,'$.series')=?"
            params = (series,)
        with self._lock:
            return [
                dict(r)
                for r in self._db.execute(
                    "SELECT session_id,min(id) AS first_id,min(timestamp) AS started, min(source) AS source, "
                    "max(json_extract(payload,'$.series')) AS series, max(json_extract(payload,'$.episode')) AS episode FROM memories WHERE "
                    + where
                    + " GROUP BY session_id ORDER BY first_id",
                    params,
                )
            ]

    def series_notes(self, series, before=None, limit=6):
        """Most recent saved answer per episode, only within the selected chronology."""
        if not series:
            return []
        result = []
        for index, item in enumerate(self.sessions(series), 1):
            if before and item["first_id"] >= before:
                break
            with self._lock:
                row = self._db.execute(
                    "SELECT * FROM memories WHERE session_id=? AND kind='reflection' "
                    "AND id<? ORDER BY id DESC LIMIT 1",
                    (item["session_id"], before or 2**63 - 1),
                ).fetchone()
                if row:
                    note = self._row(row)
                    note["text"] = (
                        f"Episode {index} prior interpretation (unverified): "
                        + note["text"][:1000]
                    )
                    result.append(note)
        with self._lock:
            latest = self._db.execute(
                "SELECT * FROM memories WHERE kind='reflection' "
                "AND json_extract(payload,'$.review_series')=? AND id<? ORDER BY id DESC LIMIT 1",
                (series, before or 2**63 - 1),
            ).fetchone()
            if latest and not any(r["id"] == latest["id"] for r in result):
                note = self._row(latest)
                note["text"] = (
                    "Prior series interpretation (unverified): " + note["text"][:1200]
                )
                result.append(note)
        return result[-limit:]

    def visual_ids(self, session, through=None):
        with self._lock:
            return [
                r[0]
                for r in self._db.execute(
                    "SELECT id FROM memories WHERE session_id=? AND id<=? AND kind='observation' "
                    "AND json_extract(payload,'$.modality')='visual' ORDER BY id",
                    (session, through or 2**63 - 1),
                )
            ]

    def visual_rows(self, session, through=None, limit=-1):
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM memories WHERE session_id=? AND id<=? AND kind='observation' "
                "AND json_extract(payload,'$.modality')='visual' ORDER BY id DESC LIMIT ?",
                (session, through or 2**63 - 1, limit),
            ).fetchall()
            return [self._row(row) for row in reversed(rows)]

    def timeline(
        self,
        limit: int = 100,
        *,
        layer: str | None = None,
        application: str | None = None,
        session_id: str | None = None,
    ) -> list[dict[str, Any]]:
        return self.search(
            "", limit, layer=layer, application=application, session_id=session_id
        )

    def search(
        self,
        query: str,
        limit: int = 30,
        *,
        layer: str | None = None,
        application: str | None = None,
        session_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Case-insensitive literal multi-term search; SQL metacharacters are escaped."""
        where: list[str] = []
        params: list[Any] = []
        for term in str(query).split():
            where.append(
                "(lower(text) LIKE ? ESCAPE '\\' OR lower(source) LIKE ? ESCAPE '\\' "
                "OR lower(application) LIKE ? ESCAPE '\\')"
            )
            params.extend(["%" + _escape_like(term.lower()) + "%"] * 3)
        for field, value in (
            ("layer", layer),
            ("application", application),
            ("session_id", session_id),
        ):
            if value is not None:
                where.append(f"{field}=?")
                params.append(value)
        sql = "SELECT * FROM memories" + (
            " WHERE " + " AND ".join(where) if where else ""
        )
        params.append(min(max(int(limit), 1), 1000))
        with self._lock:
            rows = self._db.execute(
                sql + " ORDER BY id DESC LIMIT ?", params
            ).fetchall()
            return [self._row(row) for row in rows]

    def context(
        self, query: str = "", limit: int = 20, *, session_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Bounded model context; only explicitly selected session if supplied."""
        return self.search(query, limit=limit, session_id=session_id)

    def list_theories(
        self, limit: int = 100, *, include_superseded: bool = False
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM memories m WHERE kind IN ('hypothesis','prediction','concept')"
        if not include_superseded:
            sql += " AND NOT EXISTS (SELECT 1 FROM memories n WHERE n.supersedes=m.id)"
        with self._lock:
            rows = self._db.execute(
                sql + " ORDER BY id DESC LIMIT ?", (min(max(int(limit), 1), 1000),)
            ).fetchall()
            return [self._row(row) for row in rows]

    def delete(self, memory_id: int) -> None:
        """Remove memory and derived memories that rely on it, rather than orphan claims."""
        with self._lock, self._db:
            self._db.execute(
                """
                WITH RECURSIVE dependent(id) AS (
                    SELECT id FROM memories WHERE id=?
                    UNION
                    SELECT e.memory_id FROM evidence_links e JOIN dependent d ON e.evidence_id=d.id
                    UNION
                    SELECT m.id FROM memories m JOIN dependent d ON m.supersedes=d.id
                )
                DELETE FROM memories WHERE id IN (SELECT id FROM dependent)
            """,
                (memory_id,),
            )
        with self._lock:
            self._db.execute("VACUUM")

    def delete_all(self) -> None:
        """Delete all database records, references and SQLite free-page content."""
        with self._lock:
            with self._db:
                self._db.execute("DELETE FROM evidence_links")
                self._db.execute("DELETE FROM memories")
            self._db.execute("VACUUM")

    def export(self) -> dict[str, Any]:
        """Return JSON-compatible snapshot; no implicit external transfer."""
        with self._lock:
            rows = self._db.execute("SELECT * FROM memories ORDER BY id").fetchall()
            return {
                "schema_version": 1,
                "exported_at": _utcnow(),
                "memories": [self._row(row) for row in rows],
            }

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def __enter__(self) -> MemoryStore:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
