"""Image preprocessing: shrink meal photos before they hit the vision LLM.

Modern phone photos are 3–12 MB; vision models neither need nor benefit from
that resolution for food recognition. Downscaling to ``VISION_MAX_IMAGE_DIM``
and re-encoding as JPEG cuts upload+inference latency and per-scan token cost
dramatically (typically 5–20x smaller payloads) with no accuracy loss.

Preprocessing is strictly best-effort: if Pillow cannot decode the upload
(e.g. HEIC without a codec, or a corrupt file), the original bytes pass
through untouched and the provider gets to try anyway.
"""

from __future__ import annotations

import io
import logging

from PIL import Image, ImageOps

from app.config import settings

logger = logging.getLogger("vitalens.services.image")


def optimize_for_vision(
    image_bytes: bytes, mime_type: str = "image/jpeg"
) -> tuple[bytes, str]:
    """Return ``(bytes, mime_type)`` optimized for the vision provider.

    Downscales so the longest edge is at most ``settings.VISION_MAX_IMAGE_DIM``
    and re-encodes as JPEG. Falls back to the original payload on any decode
    or encode failure, and keeps the original if it is already smaller.
    """
    max_dim = settings.VISION_MAX_IMAGE_DIM
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            # Apply EXIF orientation so rotated phone photos stay upright.
            img = ImageOps.exif_transpose(img)
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            if max(img.size) > max_dim:
                img.thumbnail((max_dim, max_dim), Image.LANCZOS)
            buffer = io.BytesIO()
            img.save(
                buffer,
                format="JPEG",
                quality=settings.VISION_JPEG_QUALITY,
                optimize=True,
            )
    except Exception:  # noqa: BLE001 - preprocessing must never fail a scan
        logger.info(
            "Image preprocessing skipped (undecodable %s payload, %d bytes)",
            mime_type,
            len(image_bytes),
        )
        return image_bytes, mime_type

    optimized = buffer.getvalue()
    if len(optimized) >= len(image_bytes):
        return image_bytes, mime_type
    logger.debug(
        "Optimized vision image %d -> %d bytes", len(image_bytes), len(optimized)
    )
    return optimized, "image/jpeg"
