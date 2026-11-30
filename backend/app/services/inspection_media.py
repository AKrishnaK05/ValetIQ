"""Validate and normalize inspection images before writing to private storage."""

from io import BytesIO
from pathlib import Path
import re
from uuid import UUID

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.core.exceptions import BadRequestError, NotFoundError

FORMATS = {"image/jpeg": ("JPEG", ".jpg"), "image/png": ("PNG", ".png"), "image/webp": ("WEBP", ".webp")}
FILE_NAME = re.compile(r"[a-f0-9]{32}\.(?:jpe?g|png|webp)\Z")


def photo_path(session_id: str, filename: str) -> Path:
    try:
        canonical = str(UUID(session_id))
    except ValueError:
        canonical = ""
    if canonical != session_id or not FILE_NAME.fullmatch(filename):
        raise NotFoundError("PHOTO_NOT_FOUND", "Inspection photo not found")
    root = get_settings().ensure_media_dir().resolve()
    target = root / session_id / filename
    if target.is_symlink() or target.parent.is_symlink() or not target.resolve().is_relative_to(root):
        raise NotFoundError("PHOTO_NOT_FOUND", "Inspection photo not found")
    return target


def normalize_photo(content: bytes, content_type: str | None) -> tuple[bytes, str]:
    required = FORMATS.get(content_type or "")
    if required is None:
        raise BadRequestError("INVALID_FILE_TYPE", "Only JPEG, PNG and WebP are permitted")
    image_format, extension = required
    try:
        with Image.open(BytesIO(content), formats=[image_format]) as source:
            if source.width * source.height > 20_000_000 or getattr(source, "n_frames", 1) != 1:
                raise BadRequestError("IMAGE_DIMENSIONS", "Image must be a single frame of at most 20 megapixels")
            source.load()
            rotated = ImageOps.exif_transpose(source)
            mode = "RGBA" if image_format != "JPEG" and ("A" in source.getbands() or "transparency" in source.info) else "RGB"
            clean = Image.new(mode, rotated.size)
            clean.paste(rotated.convert(mode))
            output = BytesIO()
            clean.save(output, format=image_format)
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise BadRequestError("INVALID_IMAGE", "Image data does not match the declared supported type") from None
    if output.tell() > get_settings().MAX_PHOTO_SIZE_BYTES:
        raise BadRequestError("FILE_TOO_LARGE", "Normalized image exceeds the file limit")
    return output.getvalue(), extension
