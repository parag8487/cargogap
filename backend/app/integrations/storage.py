"""Uploaded bytes on local disk, addressed only by server-generated keys."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path


class StorageError(RuntimeError):
    """A stored document is missing or no longer matches its recorded hash."""


class DocumentStore:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    @staticmethod
    def key_for(case_id: uuid.UUID, document_id: uuid.UUID) -> str:
        return f"{case_id}/{document_id}.pdf"

    def save(self, key: str, data: bytes) -> None:
        """Write atomically and never replace an existing document."""
        target = self._resolve(key)
        if target.exists():
            raise StorageError(f"document {key} already exists")
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".partial")
        partial.write_bytes(data)
        partial.replace(target)

    def read(self, key: str, sha256: str) -> bytes:
        """Read a document and verify that it is still the one that was reviewed."""
        try:
            data = self._resolve(key).read_bytes()
        except FileNotFoundError:
            raise StorageError(f"document {key} is missing from storage") from None
        if hashlib.sha256(data).hexdigest() != sha256:
            raise StorageError(f"document {key} does not match its recorded hash")
        return data

    def discard(self, key: str) -> None:
        """Remove a file whose database transaction did not commit."""
        self._resolve(key).unlink(missing_ok=True)

    def _resolve(self, key: str) -> Path:
        path = (self._root / key).resolve()
        if not path.is_relative_to(self._root):
            raise StorageError("storage key escapes the data directory")
        return path
