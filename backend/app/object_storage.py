"""Private object storage used by question art and handwritten answers.

Database rows keep portable ``/uploads/<key>`` references. The bytes can live
in the local Docker volume or a private Supabase Storage bucket without
changing those rows or exposing provider URLs to clients.
"""

from __future__ import annotations

import mimetypes
import os
import posixpath
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional
from urllib.parse import quote

import httpx


class StorageError(RuntimeError):
    """Raised when an object provider cannot complete an operation."""


def key_from_url(url: str) -> Optional[str]:
    """Return a safe object key from a stored /uploads URL."""
    prefix = "/uploads/"
    if not url or not url.startswith(prefix):
        return None
    key = url[len(prefix) :].replace("\\", "/").lstrip("/")
    normalised = posixpath.normpath(key)
    if not key or normalised in ("", ".", "..") or normalised.startswith("../"):
        return None
    return normalised


def url_for_key(key: str) -> str:
    normalised = key_from_url(f"/uploads/{key}")
    if normalised is None:
        raise StorageError("Refusing an unsafe object key.")
    return f"/uploads/{normalised}"


class LocalObjectStorage:
    def __init__(self, root: Optional[str] = None):
        configured = root or os.environ.get("EXAMAI_UPLOAD_DIR")
        self.root = Path(
            configured
            or os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads")
        ).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def path_for_key(self, key: str) -> Optional[Path]:
        safe = key_from_url(f"/uploads/{key}")
        if safe is None:
            return None
        candidate = (self.root / Path(*safe.split("/"))).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError:
            return None
        return candidate

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self.path_for_key(key)
        if path is None:
            raise StorageError("Refusing an unsafe object key.")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes:
        path = self.path_for_key(key)
        if path is None or not path.is_file():
            raise StorageError("Stored object was not found.")
        return path.read_bytes()

    def delete(self, key: str) -> bool:
        path = self.path_for_key(key)
        if path is None or not path.is_file():
            return False
        path.unlink()
        return True


class SupabaseObjectStorage:
    def __init__(self):
        self.base_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
        self.secret = (
            os.environ.get("SUPABASE_SECRET_KEY", "").strip()
            or os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        )
        self.bucket = os.environ.get("SUPABASE_STORAGE_BUCKET", "examai-uploads").strip()
        if not self.base_url or not self.secret or not self.bucket:
            raise StorageError(
                "Supabase storage requires SUPABASE_URL, SUPABASE_SECRET_KEY "
                "(or SUPABASE_SERVICE_ROLE_KEY), and SUPABASE_STORAGE_BUCKET."
            )

    @property
    def headers(self) -> dict[str, str]:
        return {
            "apikey": self.secret,
            "Authorization": f"Bearer {self.secret}",
        }

    def _object_url(self, key: str) -> str:
        safe = key_from_url(f"/uploads/{key}")
        if safe is None:
            raise StorageError("Refusing an unsafe object key.")
        encoded = quote(safe, safe="/")
        return f"{self.base_url}/storage/v1/object/{quote(self.bucket, safe='')}/{encoded}"

    def put(self, key: str, data: bytes, content_type: str) -> None:
        headers = {
            **self.headers,
            "Content-Type": content_type,
            "Cache-Control": "private, max-age=300",
            "x-upsert": "false",
        }
        try:
            response = httpx.request(
                "POST", self._object_url(key), headers=headers, content=data, timeout=30.0
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise StorageError(f"Supabase upload failed: {exc}") from exc

    def get(self, key: str) -> bytes:
        try:
            response = httpx.request(
                "GET", self._object_url(key), headers=self.headers, timeout=30.0
            )
            response.raise_for_status()
            return response.content
        except httpx.HTTPError as exc:
            raise StorageError(f"Supabase download failed: {exc}") from exc

    def delete(self, key: str) -> bool:
        safe = key_from_url(f"/uploads/{key}")
        if safe is None:
            return False
        endpoint = (
            f"{self.base_url}/storage/v1/object/{quote(self.bucket, safe='')}"
        )
        try:
            response = httpx.request(
                "DELETE",
                endpoint,
                headers={**self.headers, "Content-Type": "application/json"},
                json={"prefixes": [safe]},
                timeout=30.0,
            )
            response.raise_for_status()
            return True
        except httpx.HTTPError as exc:
            raise StorageError(f"Supabase delete failed: {exc}") from exc


def get_storage():
    provider = os.environ.get("OBJECT_STORAGE", "local").strip().lower()
    if provider == "local":
        return LocalObjectStorage()
    if provider == "supabase":
        return SupabaseObjectStorage()
    raise StorageError(f"Unsupported OBJECT_STORAGE provider: {provider}")


def read_url(url: str) -> bytes:
    key = key_from_url(url)
    if key is None:
        raise StorageError("Invalid stored object URL.")
    return get_storage().get(key)


def content_type_for_url(url: str) -> str:
    return mimetypes.guess_type(url)[0] or "application/octet-stream"


@contextmanager
def materialized_path(url: str) -> Iterator[Optional[str]]:
    """Yield a local path for OCR, downloading remote objects temporarily."""
    key = key_from_url(url)
    if key is None:
        yield None
        return

    storage = get_storage()
    if isinstance(storage, LocalObjectStorage):
        path = storage.path_for_key(key)
        yield str(path) if path and path.is_file() else None
        return

    suffix = Path(key).suffix
    temporary_path: Optional[str] = None
    try:
        raw = storage.get(key)
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as handle:
            handle.write(raw)
            temporary_path = handle.name
        yield temporary_path
    finally:
        if temporary_path:
            try:
                os.remove(temporary_path)
            except FileNotFoundError:
                pass
