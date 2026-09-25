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
import os
import secrets
from dataclasses import dataclass
from typing import Optional, Tuple

logger = logging.getLogger(__name__)

UPLOAD_DIR = os.environ.get(
    "EXAMAI_UPLOAD_DIR",
    os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads"),
)
ANSWERS_SUBDIR = "answers"
THUMBS_SUBDIR = "thumbs"

# Longest edge of a generated thumbnail, in pixels. Large enough to tell
# whether a page is legible before opening it, small enough that a queue of
# forty loads at once.
THUMBNAIL_MAX_EDGE = 420

MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 MB; a phone photo of one page fits easily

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


def _ensure_dirs() -> Tuple[str, str]:
    answers = os.path.join(UPLOAD_DIR, ANSWERS_SUBDIR)
    thumbs = os.path.join(UPLOAD_DIR, THUMBS_SUBDIR)
    os.makedirs(answers, exist_ok=True)
    os.makedirs(thumbs, exist_ok=True)
    return answers, thumbs


def _load_pillow():
    try:
        from PIL import Image  # noqa: PLC0415 - optional dependency, see module docstring
        return Image
    except ImportError:
        return None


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

    answers_dir, thumbs_dir = _ensure_dirs()
    # Collision-proof without leaking how many uploads exist or who sent them.
    stem = f"s{session_id}_q{question_id}_{secrets.token_hex(8)}"

    Image = _load_pillow()
    if Image is None:
        logger.warning("Pillow not installed: storing upload without validation or thumbnail.")
        path = os.path.join(answers_dir, f"{stem}.bin")
        with open(path, "wb") as handle:
            handle.write(raw)
        return StoredImage(
            url=f"/uploads/{ANSWERS_SUBDIR}/{stem}.bin",
            thumbnail_url=None,
            width=0,
            height=0,
            byte_size=len(raw),
        )

    try:
        image = Image.open(io.BytesIO(raw))
        image.verify()  # cheap structural check; consumes the handle
        image = Image.open(io.BytesIO(raw))  # so it must be reopened to use
    except Exception as exc:  # noqa: BLE001 - Pillow raises many types here
        raise UploadRejected("That file is not a readable image.") from exc

    image_format = (image.format or "").upper()
    if image_format not in ALLOWED_FORMATS:
        raise UploadRejected(
            f"{image_format or 'That format'} is not supported. Upload a JPEG, PNG or WEBP."
        )

    extension = ALLOWED_FORMATS[image_format]
    filename = f"{stem}{extension}"
    with open(os.path.join(answers_dir, filename), "wb") as handle:
        handle.write(raw)

    thumbnail_url = None
    try:
        thumb = image.convert("RGB")
        # EXIF orientation: phone cameras record rotation as metadata, so a
        # page photographed in portrait arrives sideways unless it is applied.
        from PIL import ImageOps

        thumb = ImageOps.exif_transpose(thumb)
        thumb.thumbnail((THUMBNAIL_MAX_EDGE, THUMBNAIL_MAX_EDGE))
        thumb_name = f"{stem}.jpg"
        thumb.save(os.path.join(thumbs_dir, thumb_name), "JPEG", quality=82, optimize=True)
        thumbnail_url = f"/uploads/{THUMBS_SUBDIR}/{thumb_name}"
    except Exception:  # noqa: BLE001
        logger.exception("Thumbnail generation failed for %s; original kept.", filename)

    return StoredImage(
        url=f"/uploads/{ANSWERS_SUBDIR}/{filename}",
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
    if not url or not url.startswith("/uploads/"):
        return None
    candidate = os.path.realpath(os.path.join(UPLOAD_DIR, url[len("/uploads/"):]))
    if not candidate.startswith(os.path.realpath(UPLOAD_DIR) + os.sep):
        logger.warning("Rejected upload path outside the upload directory: %s", url)
        return None
    return candidate if os.path.exists(candidate) else None


def delete_stored_images(*urls: Optional[str]) -> int:
    """Remove answer originals/thumbnails without ever escaping UPLOAD_DIR."""
    removed = 0
    for url in urls:
        if not url:
            continue
        path = absolute_path(url)
        if path is None:
            continue
        try:
            os.remove(path)
            removed += 1
        except FileNotFoundError:
            continue
        except OSError:
            # A storage cleanup failure must not undo an otherwise valid
            # answer replacement. The generated names make stale files inert.
            logger.exception("Could not remove stored answer image %s", path)
    return removed
