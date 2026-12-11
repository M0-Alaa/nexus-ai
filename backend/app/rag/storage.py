from __future__ import annotations

import os
import tempfile
from pathlib import Path
from uuid import UUID

from app.core.config import Settings
from app.rag.errors import DocumentValidationError


class DocumentStorage:
    def __init__(self, root: Path) -> None:
        self._root = root.expanduser().resolve()

    @classmethod
    def from_settings(cls, settings: Settings) -> DocumentStorage:
        return cls(settings.upload_directory)

    @staticmethod
    def key_for(organization_id: UUID, document_id: UUID, extension: str) -> str:
        return f"{organization_id}/{document_id}{extension}"

    def _resolve(self, storage_key: str) -> Path:
        target = (self._root / storage_key).resolve()
        if self._root not in target.parents:
            raise DocumentValidationError("The document storage path is invalid")
        return target

    def save(self, storage_key: str, content: bytes) -> None:
        target = self._resolve(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", prefix=".upload-", dir=target.parent, delete=False
            ) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(content)
                temporary.flush()
                os.fsync(temporary.fileno())
            os.replace(temporary_path, target)
        except OSError:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            raise

    def read(self, storage_key: str) -> bytes:
        return self._resolve(storage_key).read_bytes()

    def delete(self, storage_key: str) -> None:
        target = self._resolve(storage_key)
        target.unlink(missing_ok=True)
        try:
            target.parent.rmdir()
        except OSError:
            pass
