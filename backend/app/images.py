"""
Storage for uploaded answer images, and the thumbnails the review grid loads.

Uploads are the one place a candidate hands the server a file, so the rules
here are deliberately narrow: the extension is derived from the sniffed image
type and never from the client's filename, the bytes are decoded before
anything is written, and the stored name is generated rather than taken from
the request. A filename from a browser is user input and is treated as such.
"""

from __future__ import annotations

import io
import logging
import secrets
from dataclasses import dataclass
from typing import Optional

from .object_storage import (
    LocalObjectStorage,
    StorageError,
    get_storage,
    key_from_url,
    url_for_key,
)

logger = logging.getLogger(__name__)

ANSWERS_SUBDIR = "answers"
THUMBS_SUBDIR = "thumbs"

# Longest edge of a generated thumbnail, in pixels. Large enough to tell
# whether a page is legible before opening it, small enough that a queue of
# forty loads at once.
THUMBNAIL_MAX_EDGE = 420

MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 MB; a phone photo of one page fits easily
MAX_QUESTION_IMAGE_BYTES = 5 * 1024 * 1024

# Only formats the pipeline can actually decode and OCR. HEIC is excluded on
# purpose: Safari will happily send it and Pillow cannot read it without an
# extra system library, so it is rejected at the door with a clear message
# rather than failing later inside the OCR worker.
ALLOWED_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


class UploadRejected(Exception):
    """Raised for anything the router should turn into a 4xx, with the reason."""


@dataclass
class StoredImage:
    url: str
    thumbnail_url: Optional[str]
    width: int
    height: int
    byte_size: int


def _load_pillow():
    try:
        from PIL import Image  # noqa: PLC0415 - optional dependency, see module docstring
        return Image
    except ImportError:
        return None


def _validated_image(raw: bytes, *, max_bytes: int):
    if not raw:
        raise UploadRejected("The uploaded file is empty.")
    if len(raw) > max_bytes:
        raise UploadRejected(
            f"Image is {len(raw) // 1024}KB; the limit is {max_bytes // 1024}KB."
        )

    Image = _load_pillow()
    if Image is None:
        raise UploadRejected("Image validation is temporarily unavailable.")
    try:
        image = Image.open(io.BytesIO(raw))
        image.verify()
        image = Image.open(io.BytesIO(raw))
    except Exception as exc:  # noqa: BLE001 - Pillow raises many types here
        raise UploadRejected("That file is not a readable image.") from exc

    image_format = (image.format or "").upper()
    if image_format not in ALLOWED_FORMATS:
        raise UploadRejected(
            f"{image_format or 'That format'} is not supported. Upload a JPEG, PNG or WEBP."
        )
    return image, image_format


def store_question_image(raw: bytes) -> str:
    """Validate and store reference art for a question prompt."""
    _, image_format = _validated_image(raw, max_bytes=MAX_QUESTION_IMAGE_BYTES)
    extension = ALLOWED_FORMATS[image_format]
    key = f"questions/{secrets.token_hex(16)}{extension}"
    content_type = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}[extension]
    try:
        get_storage().put(key, raw, content_type)
    except StorageError as exc:
        raise UploadRejected("The image could not be stored. Please retry.") from exc
    return url_for_key(key)


def store_answer_image(
    raw: bytes,
    *,
    session_id: int,
    question_id: int,
) -> StoredImage:
    """
    Validate, store and thumbnail one uploaded answer image.

    Without Pillow installed the original is still stored — losing a
    candidate's submitted work because an optional imaging library is missing
    would be the worse failure — but no thumbnail is produced and the review
    grid falls back to the full image.
    """
    if not raw:
        raise UploadRejected("The uploaded file is empty.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise UploadRejected(
            f"Image is {len(raw) // 1024}KB; the limit is {MAX_UPLOAD_BYTES // 1024}KB."
        )

    storage = get_storage()
    # Collision-proof without leaking how many uploads exist or who sent them.
    stem = f"s{session_id}_q{question_id}_{secrets.token_hex(8)}"

    Image = _load_pillow()
    if Image is None:
        logger.warning("Pillow not installed: storing upload without validation or thumbnail.")
        key = f"{ANSWERS_SUBDIR}/{stem}.bin"
        storage.put(key, raw, "application/octet-stream")
        return StoredImage(
            url=url_for_key(key),
            thumbnail_url=None,
            width=0,
            height=0,
            byte_size=len(raw),
        )

    image, image_format = _validated_image(raw, max_bytes=MAX_UPLOAD_BYTES)

    extension = ALLOWED_FORMATS[image_format]
    filename = f"{stem}{extension}"
    original_key = f"{ANSWERS_SUBDIR}/{filename}"
    content_type = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}[extension]
    try:
        storage.put(original_key, raw, content_type)
    except StorageError as exc:
        raise UploadRejected("The image could not be stored. Please retry.") from exc

    thumbnail_url = None
    try:
        thumb = image.convert("RGB")
        # EXIF orientation: phone cameras record rotation as metadata, so a
        # page photographed in portrait arrives sideways unless it is applied.
        from PIL import ImageOps

        thumb = ImageOps.exif_transpose(thumb)
        thumb.thumbnail((THUMBNAIL_MAX_EDGE, THUMBNAIL_MAX_EDGE))
        thumb_name = f"{stem}.jpg"
        buffer = io.BytesIO()
        thumb.save(buffer, "JPEG", quality=82, optimize=True)
        thumb_key = f"{THUMBS_SUBDIR}/{thumb_name}"
        storage.put(thumb_key, buffer.getvalue(), "image/jpeg")
        thumbnail_url = url_for_key(thumb_key)
    except Exception:  # noqa: BLE001
        logger.exception("Thumbnail generation failed for %s; original kept.", filename)

    return StoredImage(
        url=url_for_key(original_key),
        thumbnail_url=thumbnail_url,
        width=image.width,
        height=image.height,
        byte_size=len(raw),
    )


def absolute_path(url: str) -> Optional[str]:
    """
    Map a stored /uploads/... URL back to a path on disk.

    Refuses anything that escapes the upload directory, so a crafted url column
    cannot make the OCR worker read /etc/passwd.
    """
    key = key_from_url(url)
    storage = get_storage()
    if key is None or not isinstance(storage, LocalObjectStorage):
        return None
    candidate = storage.path_for_key(key)
    return str(candidate) if candidate and candidate.is_file() else None


def delete_stored_images(*urls: Optional[str]) -> int:
    """Remove answer originals/thumbnails without ever escaping UPLOAD_DIR."""
    removed = 0
    for url in urls:
        if not url:
            continue
        key = key_from_url(url)
        if key is None:
            continue
        try:
            removed += int(get_storage().delete(key))
        except StorageError:
            # A storage cleanup failure must not undo an otherwise valid
            # answer replacement. The generated names make stale files inert.
            logger.exception("Could not remove stored answer image %s", url)
    return removed
