"""Local camera-roll image decoding and metadata-free JPEG normalization.

Merged & upgraded from HSE_DEMO-main/src/hse_ai/images.py:
- Validates JPEG, PNG, WebP, HEIF/HEIC, and MPO container formats.
- Escalates Pillow DecompressionBombWarning to PhotoValidationError.
- Applies EXIF orientation, caps dimensions at 2000x2000, converts to RGB,
  clears all EXIF/GPS/XMP metadata, and outputs clean JPEG bytes + SHA-256.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from io import BytesIO
import logging
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

try:
    from pillow_heif import register_heif_opener

    register_heif_opener(thumbnails=False)
    HEIF_SUPPORTED = True
except ImportError:
    HEIF_SUPPORTED = False

logger = logging.getLogger(__name__)

ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP", "HEIF", "MPO"}
DEFAULT_MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_DIMENSION_PX = (2000, 2000)


class PhotoValidationError(ValueError):
    """Raised when an uploaded image fails decoding, format, or size safety checks."""


@dataclass(frozen=True)
class NormalizedPhoto:
    jpeg_bytes: bytes
    sha256: str
    width: int
    height: int
    original_format: str


def normalize_photo(
    raw: bytes,
    max_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
) -> NormalizedPhoto:
    """Validate, strip all EXIF/GPS/XMP metadata, and re-encode an uploaded image as JPEG."""
    if not raw:
        raise PhotoValidationError("Uploaded image file is empty.")
    if len(raw) > max_bytes:
        raise PhotoValidationError(
            f"Image exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB)."
        )

    detected_format = None
    dimensions = None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as image:
                detected_format = image.format
                dimensions = image.size
                if image.format not in ALLOWED_IMAGE_FORMATS:
                    raise PhotoValidationError(
                        f"Unsupported photo encoding ({image.format}). "
                        "Use JPEG, PNG, WebP, or HEIC/HEIF."
                    )
                # MPO is a JPEG container with multiple frames; inspect only primary frame.
                if image.format == "MPO":
                    image.seek(0)
                transposed = ImageOps.exif_transpose(image)
                transposed.thumbnail(MAX_DIMENSION_PX)
                rgb_image = transposed.convert("RGB")
                # Remove all inherited metadata (including EXIF/GPS and XMP).
                rgb_image.info.clear()
                clean_buffer = BytesIO()
                rgb_image.save(clean_buffer, format="JPEG", quality=88)
                jpeg_bytes = clean_buffer.getvalue()
                width, height = rgb_image.size
                return NormalizedPhoto(
                    jpeg_bytes=jpeg_bytes,
                    sha256=hashlib.sha256(jpeg_bytes).hexdigest(),
                    width=width,
                    height=height,
                    original_format=detected_format or "UNKNOWN",
                )
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise PhotoValidationError(
            "Photo dimensions are too large to process safely. "
            "Export a smaller-resolution copy and try again."
        ) from exc
    except PhotoValidationError:
        raise
    except (UnidentifiedImageError, ModuleNotFoundError, ValueError, OSError, SyntaxError, EOFError) as exc:
        logger.warning(
            "Photo decode failed: error=%s format=%s dimensions=%s bytes=%d",
            type(exc).__name__,
            detected_format,
            dimensions,
            len(raw),
        )
        raise PhotoValidationError(
            "The photo could not be decoded. Use a valid JPEG, PNG, WebP, or HEIC/HEIF file."
        ) from exc
