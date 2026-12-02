"""Persistent folder indexing and cosine search, independent of the UI."""

import hashlib
import heapq
import os
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .adapters import MediaEmbedder
from .media import media_kind, read_clips, read_image, thumbnail

Progress = Callable[[int, int, str], None]


@dataclass(frozen=True)
class ScanResult:
    indexed: int
    unchanged: int
    removed: int
    errors: list[str]
    cancelled: bool


@dataclass(frozen=True)
class Match:
    path: Path
    kind: str
    start: float
    end: float
    score: float
    preview: bytes


class ScanCancelled(Exception):
    pass


def unit_vector(values: np.ndarray, dimensions: int) -> np.ndarray:
    vector = np.asarray(values, dtype="<f4")
    if vector.shape != (dimensions,) or not np.isfinite(vector).all():
        raise ValueError("The adapter returned an invalid embedding.")
    length = np.linalg.norm(vector)
    if not np.isfinite(length) or length == 0:
        raise ValueError("The adapter returned an invalid embedding norm.")
    return vector / length


class MediaIndex:
    def __init__(self, data: Path, root: Path, adapter_id: str, model_key: str, dimensions: int):
        self.root = root.resolve()
        self.dimensions = dimensions
        key = hashlib.sha256(f"1\n{os.path.normcase(str(self.root))}\n{adapter_id}\n{model_key}".encode())
        directory = data / "indexes"
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / f"{key.hexdigest()}.sqlite3"
        with closing(self.connect()) as connection:
            connection.executescript("""
                PRAGMA journal_mode = WAL;
                CREATE TABLE IF NOT EXISTS files (
                    path TEXT PRIMARY KEY, kind TEXT NOT NULL,
                    mtime INTEGER NOT NULL, size INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS clips (
                    id INTEGER PRIMARY KEY, path TEXT NOT NULL REFERENCES files(path) ON DELETE CASCADE,
                    start REAL NOT NULL, end REAL NOT NULL,
                    vector BLOB NOT NULL, preview BLOB NOT NULL
                );
                CREATE INDEX IF NOT EXISTS clips_by_path ON clips(path);
            """)

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=15)
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def count(self) -> int:
        with closing(self.connect()) as connection:
            return connection.execute("SELECT COUNT(*) FROM files").fetchone()[0]

    def refresh(self, model: MediaEmbedder, progress: Progress, cancelled: Callable[[], bool]) -> ScanResult:
        if not self.root.is_dir():
            raise ValueError("The media folder is unavailable.")
        errors = []
        walk_errors = []
        files = {}
        progress(0, 0, "Finding media files…")
        for folder, dirs, names in os.walk(self.root, onerror=walk_errors.append):
            if cancelled():
                return ScanResult(0, 0, 0, [], True)
            directory = Path(folder)
            dirs[:] = sorted(name for name in dirs if not (directory / name).is_symlink()
                             and not (directory / name).is_junction())
            for name in sorted(names):
                path = directory / name
                kind = media_kind(path)
                if kind in model.kinds and not path.is_symlink():
                    files[path.relative_to(self.root).as_posix()] = kind

        indexed = unchanged = removed = 0
        with closing(self.connect()) as connection:
            old = {path: (mtime, size) for path, mtime, size in
                   connection.execute("SELECT path, mtime, size FROM files")}
            for position, (relative, kind) in enumerate(files.items()):
                if cancelled():
                    return ScanResult(indexed, unchanged, removed, errors, True)
                path = self.root / relative
                progress(position, len(files), relative)
                try:
                    stat = path.stat()
                    signature = (stat.st_mtime_ns, stat.st_size)
                    if old.get(relative) == signature:
                        unchanged += 1
                        continue
                    clips = self._embed_file(model, path, kind, cancelled)
                    stat = path.stat()
                    if signature != (stat.st_mtime_ns, stat.st_size):
                        raise ValueError("File changed during indexing. Refresh to try again.")
                    with connection:
                        connection.execute("DELETE FROM files WHERE path = ?", (relative,))
                        connection.execute("INSERT INTO files VALUES (?, ?, ?, ?)", (relative, kind, *signature))
                        connection.executemany(
                            "INSERT INTO clips (path, start, end, vector, preview) VALUES (?, ?, ?, ?, ?)",
                            ((relative, *clip) for clip in clips),
                        )
                    indexed += 1
                except ScanCancelled:
                    return ScanResult(indexed, unchanged, removed, errors, True)
                except (OSError, ValueError, RuntimeError) as error:
                    errors.append(f"{relative}: {error}")
                    if relative in old:
                        with connection:
                            connection.execute("DELETE FROM files WHERE path = ? AND mtime = ? AND size = ?",
                                               (relative, *old[relative]))
            if cancelled():
                return ScanResult(indexed, unchanged, removed, errors, True)
            if walk_errors:
                errors.extend(str(error) for error in walk_errors)
            else:
                with connection:
                    cursor = connection.executemany("DELETE FROM files WHERE path = ? AND mtime = ? AND size = ?",
                        ((path, *old[path]) for path in old.keys() - files.keys()))
                    removed = cursor.rowcount
        progress(len(files), len(files), "Index updated")
        return ScanResult(indexed, unchanged, removed, errors, False)

    def _embed_file(self, model: MediaEmbedder, path: Path, kind: str, cancelled: Callable[[], bool]):
        if kind == "image":
            image = read_image(path)
            embedding = unit_vector(model.embed_image(image), self.dimensions)
            return [(0.0, 0.0, embedding.tobytes(), thumbnail(image))]
        clips = []
        for start, end, frames in read_clips(path, model.video_frames):
            if cancelled():
                raise ScanCancelled()
            embedding = unit_vector(model.embed_video(frames), self.dimensions)
            clips.append((start, end, embedding.tobytes(), thumbnail(frames[len(frames) // 2])))
        if not clips:
            raise ValueError("No video frames were decoded.")
        return clips

    def search(self, query: np.ndarray, kind: str, limit: int = 48) -> list[Match]:
        query = unit_vector(query, self.dimensions)
        best = {}
        with closing(self.connect()) as connection:
            connection.execute("BEGIN")
            rows = connection.execute("""
                SELECT clips.id, clips.path, files.kind, clips.start, clips.end, clips.vector
                FROM clips JOIN files USING(path) WHERE (? = 'all' OR files.kind = ?)
            """, (kind, kind))
            while batch := rows.fetchmany(512):
                vectors = np.frombuffer(b"".join(row[5] for row in batch), dtype="<f4")
                scores = vectors.reshape(-1, self.dimensions) @ query
                for (clip_id, path, media_type, start, end, _), score in zip(batch, scores):
                    if path not in best or score > best[path][0]:
                        best[path] = (float(score), clip_id, path, media_type, start, end)
            ranked = heapq.nsmallest(limit, best.values(), key=lambda match: (-match[0], match[2]))
            return [Match(self.root / path, media_type, start, end, score,
                          connection.execute("SELECT preview FROM clips WHERE id = ?", (clip_id,)).fetchone()[0])
                    for score, clip_id, path, media_type, start, end in ranked]
