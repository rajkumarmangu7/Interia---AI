"""File validation, safe storage, and image encoding helpers."""

import base64
import io
import uuid
from pathlib import Path
from typing import Dict, Set, Tuple

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError

from app.config.settings import get_settings
from app.utils.exceptions import BadRequestError, NotFoundError, PayloadTooLargeError

ALLOWED_EXTENSIONS: Set[str] = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_MIME_TYPES: Set[str] = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
PIL_FORMAT_TO_MIME: Dict[str, str] = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}
PIL_FORMAT_TO_EXT: Dict[str, str] = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
}


def ensure_storage_directories() -> None:
    """Ensure upload, generated image, reference image, and FAISS directories exist."""
    settings = get_settings()
    for directory in (
        settings.upload_path,
        settings.generated_images_path,
        settings.reference_images_path,
        settings.faiss_index_path,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def validate_and_read_image(file: UploadFile, content: bytes) -> Tuple[str, str, int, int]:
    """Validate uploaded image extension, MIME type, size, and actual image bytes.

    Returns (normalized_extension, verified_mime_type, width, height).
    """
    settings = get_settings()

    if not file.filename:
        raise BadRequestError("Uploaded file must include a filename.", error_code="MISSING_FILENAME")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise BadRequestError(
            f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}.",
            error_code="INVALID_FILE_EXTENSION",
        )

    content_type = (file.content_type or "").lower().split(";")[0].strip()
    if content_type not in ALLOWED_MIME_TYPES:
        raise BadRequestError(
            f"Unsupported MIME type '{content_type}'. Allowed: image/jpeg, image/png, image/webp.",
            error_code="INVALID_MIME_TYPE",
        )

    if not content:
        raise BadRequestError("Uploaded file is empty.", error_code="EMPTY_FILE")

    if len(content) > settings.max_upload_size_bytes:
        raise PayloadTooLargeError(
            f"File exceeds maximum allowed size of {settings.max_upload_size_mb} MB.",
            error_code="FILE_TOO_LARGE",
        )

    # Verify image content integrity with Pillow
    try:
        with Image.open(io.BytesIO(content)) as img:
            img.verify()
        with Image.open(io.BytesIO(content)) as img:
            img_format = (img.format or "").upper()
            width, height = img.size
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise BadRequestError(
            "Uploaded file is not a valid or readable image.",
            error_code="CORRUPT_IMAGE",
        ) from exc

    if img_format not in PIL_FORMAT_TO_MIME:
        raise BadRequestError(
            f"Unsupported image format '{img_format}'. Allowed: JPEG, PNG, WEBP.",
            error_code="INVALID_IMAGE_FORMAT",
        )

    # Ensure claimed MIME type matches actual format family
    verified_mime = PIL_FORMAT_TO_MIME[img_format]
    claimed_normalized = "image/jpeg" if content_type == "image/jpg" else content_type
    if verified_mime != claimed_normalized:
        raise BadRequestError(
            f"File content ({verified_mime}) does not match declared MIME type ({content_type}).",
            error_code="MIME_CONTENT_MISMATCH",
        )

    normalized_ext = PIL_FORMAT_TO_EXT[img_format]
    return normalized_ext, verified_mime, width, height


def save_uploaded_room_image(content: bytes, extension: str) -> Tuple[str, str, Path]:
    """Save room image bytes with a UUID filename inside the configured upload directory.

    Returns (stored_filename, relative_path_posix, absolute_path).
    """
    ensure_storage_directories()
    settings = get_settings()
    stored_filename = f"{uuid.uuid4().hex}{extension}"
    absolute_path = (settings.upload_path / stored_filename).resolve()
    if settings.upload_path not in absolute_path.parents:
        raise BadRequestError("Invalid target storage path.", error_code="INVALID_PATH")
    absolute_path.write_bytes(content)
    relative_path = f"uploads/{stored_filename}"
    return stored_filename, relative_path, absolute_path


def save_generated_image(content: bytes, extension: str = ".png") -> Tuple[str, str, Path]:
    """Save a generated image under uploads/generated/.

    Returns (stored_filename, relative_path_posix, absolute_path).
    """
    ensure_storage_directories()
    settings = get_settings()
    ext = extension if extension.startswith(".") else f".{extension}"
    stored_filename = f"gen_{uuid.uuid4().hex}{ext}"
    absolute_path = (settings.generated_images_path / stored_filename).resolve()
    if settings.generated_images_path not in absolute_path.parents:
        raise BadRequestError("Invalid generated image path.", error_code="INVALID_PATH")
    absolute_path.write_bytes(content)
    relative_path = f"uploads/generated/{stored_filename}"
    return stored_filename, relative_path, absolute_path


def build_media_url(relative_path: str) -> str:
    """Build an accessible backend URL for a stored media file."""
    settings = get_settings()
    clean_rel = relative_path.lstrip("/").replace("\\", "/")
    if clean_rel.startswith("uploads/"):
        route_path = clean_rel[len("uploads/") :]
        return f"{settings.public_base_url}/media/uploads/{route_path}"
    if clean_rel.startswith("reference_images/"):
        route_path = clean_rel[len("reference_images/") :]
        return f"{settings.public_base_url}/media/reference_images/{route_path}"
    return f"{settings.public_base_url}/media/{clean_rel}"


def resolve_stored_file(relative_path: str) -> Path:
    """Safely resolve a stored file path within backend/uploads or backend/reference_images."""
    settings = get_settings()
    clean_rel = relative_path.lstrip("/").replace("\\", "/")

    if clean_rel.startswith("uploads/"):
        base_dir = settings.upload_path
        sub = clean_rel[len("uploads/") :]
    elif clean_rel.startswith("reference_images/"):
        base_dir = settings.reference_images_path
        sub = clean_rel[len("reference_images/") :]
    else:
        raise BadRequestError("Invalid stored file path.", error_code="INVALID_PATH")

    candidate = (base_dir / sub).resolve()
    if base_dir not in candidate.parents:
        raise BadRequestError("Path traversal detected.", error_code="INVALID_PATH")
    if not candidate.is_file():
        raise NotFoundError(f"Stored image file not found: {relative_path}", error_code="FILE_NOT_FOUND")
    return candidate


def delete_stored_upload_file(relative_path: str) -> bool:
    """Safely delete a user-uploaded file strictly under backend/uploads/.

    Returns True if a file was removed, False if missing (e.g. ephemeral cloud disk).
    Never deletes files outside uploads/ (such as reference_images/).
    """
    if not relative_path:
        return False
    settings = get_settings()
    clean_rel = relative_path.lstrip("/").replace("\\", "/")
    if not clean_rel.startswith("uploads/"):
        return False
    sub = clean_rel[len("uploads/") :]
    candidate = (settings.upload_path / sub).resolve()
    if settings.upload_path not in candidate.parents:
        raise BadRequestError("Path traversal detected.", error_code="INVALID_PATH")
    if candidate.is_file():
        candidate.unlink(missing_ok=True)
        return True
    return False


def image_file_to_data_url(
    path: Path,
    mime_type: str = "image/jpeg",
    max_dimension: int | None = None,
    quality: int = 82,
) -> str:
    """Encode an image file as a base64 data URL for multimodal APIs.

    When ``max_dimension`` is set, large images are resized with aspect ratio
    preserved and re-encoded as JPEG to cut Vision payload size and token load.
    """
    raw_bytes = path.read_bytes()
    out_mime = mime_type
    out_bytes = raw_bytes
    if max_dimension and max_dimension > 0:
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                needs_resize = max(img.size) > max_dimension
                is_large = len(raw_bytes) > 400 * 1024
                if needs_resize or is_large:
                    if img.mode in ("RGBA", "LA", "P"):
                        rgb = Image.new("RGB", img.size, (255, 255, 255))
                        alpha = img.convert("RGBA").split()[-1]
                        rgb.paste(img.convert("RGBA"), mask=alpha)
                        img = rgb
                    elif img.mode != "RGB":
                        img = img.convert("RGB")
                    if needs_resize:
                        img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
                    buf = io.BytesIO()
                    img.save(buf, format="JPEG", quality=quality, optimize=True)
                    encoded_bytes = buf.getvalue()
                    if needs_resize or len(encoded_bytes) < len(raw_bytes):
                        out_bytes = encoded_bytes
                        out_mime = "image/jpeg"
        except Exception:
            # Fall back to original image bytes if Pillow cannot process the input.
            pass
    encoded = base64.b64encode(out_bytes).decode("ascii")
    return f"data:{out_mime};base64,{encoded}"
