"""Uploaded bytes, on disk or in the database, addressed only by server-generated keys."""

from __future__ import annotations

import hashlib
import uuid
from abc import ABC, abstractmethod
from pathlib import Path

from sqlalchemy import Engine, delete, insert, select
from sqlalchemy.exc import IntegrityError

from app.config import Settings, StorageMode
from app.persistence.models import StoredFile


class StorageError(RuntimeError):
    """A stored document is missing or no longer matches its recorded hash."""


class DocumentStore(ABC):
    @staticmethod
    def key_for(case_id: uuid.UUID, document_id: uuid.UUID) -> str:
        return f"{case_id}/{document_id}.pdf"

    def read(self, key: str, sha256: str) -> bytes:
        """Read a document and verify that it is still the one that was reviewed."""
        data = self._load(key)
        if data is None:
            raise StorageError(f"document {key} is missing from storage")
        if hashlib.sha256(data).hexdigest() != sha256:
            raise StorageError(f"document {key} does not match its recorded hash")
        return data

    @abstractmethod
    def save(self, key: str, data: bytes) -> None:
        """Write atomically and never replace an existing document."""

    @abstractmethod
    def discard(self, key: str) -> None:
        """Remove a document whose case is gone or was never committed."""

    @abstractmethod
    def _load(self, key: str) -> bytes | None: ...


class DatabaseStore(DocumentStore):
    """Keeps documents beside the records, for hosts that empty their disk on every restart."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def save(self, key: str, data: bytes) -> None:
        try:
            with self._engine.begin() as connection:
                connection.execute(insert(StoredFile).values(key=key, data=data))
        except IntegrityError:
            raise StorageError(f"document {key} already exists") from None

    def discard(self, key: str) -> None:
        with self._engine.begin() as connection:
            connection.execute(delete(StoredFile).where(StoredFile.key == key))

    def _load(self, key: str) -> bytes | None:
        with self._engine.connect() as connection:
            return connection.scalar(select(StoredFile.data).where(StoredFile.key == key))


class DiskStore(DocumentStore):
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def save(self, key: str, data: bytes) -> None:
        target = self._resolve(key)
        if target.exists():
            raise StorageError(f"document {key} already exists")
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".partial")
        partial.write_bytes(data)
        partial.replace(target)

    def discard(self, key: str) -> None:
        self._resolve(key).unlink(missing_ok=True)

    def _load(self, key: str) -> bytes | None:
        try:
            return self._resolve(key).read_bytes()
        except FileNotFoundError:
            return None

    def _resolve(self, key: str) -> Path:
        path = (self._root / key).resolve()
        if not path.is_relative_to(self._root):
            raise StorageError("storage key escapes the data directory")
        return path


def open_store(settings: Settings, engine: Engine) -> DocumentStore:
    if settings.storage is StorageMode.DATABASE:
        return DatabaseStore(engine)
    return DiskStore(settings.data_dir)
