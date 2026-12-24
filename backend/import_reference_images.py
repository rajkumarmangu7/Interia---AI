"""Safe, idempotent importer for original Indian home reference images into MongoDB.

Usage:
    python import_reference_images.py           # Import & register metadata only
    python import_reference_images.py --index   # Also compute real CLIP embeddings + FAISS index

Data Protection Guarantees:
- Never drops collections or deletes existing MongoDB records.
- Never modifies or overwrites existing users, designs, or uploaded images.
- Never moves, renames, compresses, or overwrites original image files.
- Uses existing `uploaded_images` collection with `user_id="system_reference"`.
- Skips duplicates by SHA-256 hash and relative path for safe repeated execution.
"""

import argparse
import hashlib
import json
import sys
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, UnidentifiedImageError

BACKEND_ROOT = Path(__file__).resolve().parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config.settings import get_settings
from app.database.mongodb import UPLOADED_IMAGES_COLLECTION, mongo_manager
from app.utils.file_handler import ALLOWED_EXTENSIONS, PIL_FORMAT_TO_MIME
from app.utils.logger import get_logger, setup_logging

setup_logging("INFO")
logger = get_logger("import_reference_images")

SYSTEM_REFERENCE_USER_ID = "system_reference"

FOLDER_CATEGORY_MAP: Dict[str, str] = {
    "bedrooms": "Bedroom",
    "bedroom": "Bedroom",
    "living_rooms": "Living Room",
    "living rooms": "Living Room",
    "living room": "Living Room",
    "kitchens": "Kitchen",
    "kitchen": "Kitchen",
    "dining_rooms": "Dining Room",
    "dining rooms": "Dining Room",
    "dining room": "Dining Room",
    "study_rooms": "Study Room",
    "study rooms": "Study Room",
    "study room": "Study Room",
    "other": "Other",
}

FILENAME_KEYWORDS: List[Tuple[str, str]] = [
    ("bedroom", "Bedroom"),
    ("living", "Living Room"),
    ("kitchen", "Kitchen"),
    ("dining", "Dining Room"),
    ("study", "Study Room"),
]

REDESIGNED_SUBFOLDERS = (
    "bedrooms",
    "living_rooms",
    "kitchens",
    "dining_rooms",
    "study_rooms",
)


def ensure_reference_directories(ref_dir: Path) -> List[Path]:
    """Create missing redesigned/* and thumbnails/ folders without altering originals/."""
    created: List[Path] = []
    targets = [ref_dir / "thumbnails"] + [ref_dir / "redesigned" / sub for sub in REDESIGNED_SUBFOLDERS]
    for target in targets:
        if not target.exists():
            target.mkdir(parents=True, exist_ok=True)
            created.append(target)
    return created


def classify_image(path: Path, originals_dir: Path) -> Tuple[str, str]:
    """Classify an image using its folder name first, then filename hints.

    Returns (room_category, source_folder_relative_to_reference_images).
    """
    rel_to_orig = path.relative_to(originals_dir)
    if len(rel_to_orig.parts) > 1:
        folder_name = rel_to_orig.parts[0]
        source_folder = f"originals/{folder_name}"
        key = folder_name.strip().lower()
        if key in FOLDER_CATEGORY_MAP:
            return FOLDER_CATEGORY_MAP[key], source_folder
        return "Pending Classification", source_folder

    # File is directly inside originals/: attempt filename hint, else Pending Classification
    stem_lower = path.stem.lower()
    for keyword, category in FILENAME_KEYWORDS:
        if keyword in stem_lower:
            return category, "originals"
    return "Pending Classification", "originals"


def validate_image_file(path: Path) -> Tuple[str, str, int, int, int, str]:
    """Validate image integrity and compute metadata + SHA-256 hash.

    Returns (pil_format, mime_type, width, height, size_bytes, sha256).
    """
    if path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported extension '{path.suffix}'")

    raw_bytes = path.read_bytes()
    if not raw_bytes:
        raise ValueError("File is empty")

    sha256 = hashlib.sha256(raw_bytes).hexdigest()

    try:
        with Image.open(path) as img:
            img.verify()
        with Image.open(path) as img:
            pil_format = (img.format or "").upper()
            width, height = img.size
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise ValueError(f"Unreadable or corrupt image: {exc}") from exc

    if pil_format not in PIL_FORMAT_TO_MIME:
        raise ValueError(f"Unsupported image format '{pil_format}'")

    return pil_format, PIL_FORMAT_TO_MIME[pil_format], width, height, len(raw_bytes), sha256


def _load_existing_metadata(meta_path: Path) -> Dict[str, Any]:
    if not meta_path.is_file():
        return {"description": "Metadata registry for interior design reference images.", "items": {}}
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("items"), dict):
            return data
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not parse existing metadata.json (%s); rebuilding items map.", exc)
    return {"description": "Metadata registry for interior design reference images.", "items": {}}


def _save_metadata(meta_path: Path, data: Dict[str, Any]) -> None:
    meta_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _ai_service_statuses() -> Dict[str, str]:
    settings = get_settings()
    groq_ok = bool(settings.groq_api_key)
    provider = settings.image_gen_provider
    if provider == "stability":
        img_gen_ok = bool(settings.stability_api_key)
    elif provider == "huggingface":
        img_gen_ok = bool(settings.huggingface_api_token and settings.huggingface_img2img_model)
    elif provider == "replicate":
        img_gen_ok = bool(settings.replicate_api_token and settings.replicate_img2img_model_version)
    else:
        img_gen_ok = False

    return {
        "ai_analysis_status": "ready" if groq_ok else "pending_configuration",
        "recommendations_status": "ready" if groq_ok else "pending_configuration",
        "redesign_status": "ready" if img_gen_ok else "pending_configuration",
    }


def import_reference_images(build_faiss_index: bool = False) -> Dict[str, Any]:
    settings = get_settings()
    ref_dir = settings.reference_images_path
    originals_dir = ref_dir / "originals"

    if not originals_dir.is_dir():
        raise FileNotFoundError(f"Originals directory not found: {originals_dir}")

    created_dirs = ensure_reference_directories(ref_dir)
    for d in created_dirs:
        logger.info("Created directory: %s", d)

    db = mongo_manager.connect()
    uploads_col = db[UPLOADED_IMAGES_COLLECTION]

    # Collect existing SHA-256 hashes and relative paths for strict idempotency
    existing_hashes = set()
    existing_paths = set()
    for doc in uploads_col.find({}, {"sha256": 1, "relative_path": 1}):
        if doc.get("sha256"):
            existing_hashes.add(doc["sha256"])
        if doc.get("relative_path"):
            existing_paths.add(doc["relative_path"])

    meta_data = _load_existing_metadata(settings.reference_metadata_path)
    meta_items: Dict[str, Dict[str, Any]] = meta_data["items"]
    service_statuses = _ai_service_statuses()

    stats = {
        "discovered": 0,
        "valid": 0,
        "imported": 0,
        "duplicates_skipped": 0,
        "invalid_skipped": 0,
        "categories": defaultdict(int),
        "errors": [],
    }

    seen_run_hashes = set()
    all_files = [p for p in sorted(originals_dir.rglob("*")) if p.is_file()]
    stats["discovered"] = len(all_files)
    logger.info("Scanning %s — discovered %d file(s).", originals_dir, len(all_files))

    for path in all_files:
        sub_rel = path.relative_to(ref_dir).as_posix()
        rel_path = f"reference_images/{sub_rel}"
        category, source_folder = classify_image(path, originals_dir)

        try:
            pil_format, mime_type, width, height, size_bytes, sha256 = validate_image_file(path)
        except Exception as exc:
            stats["invalid_skipped"] += 1
            stats["errors"].append(f"{rel_path}: {exc}")
            logger.warning("SKIPPED (invalid) %s — %s", rel_path, exc)
            continue

        stats["valid"] += 1
        stats["categories"][category] += 1

        if sha256 in seen_run_hashes or sha256 in existing_hashes or rel_path in existing_paths:
            stats["duplicates_skipped"] += 1
            logger.info("SKIPPED (duplicate/already imported) %s [%s]", rel_path, sha256[:12])
            continue

        seen_run_hashes.add(sha256)
        now = datetime.now(timezone.utc)
        image_id = f"ref_{uuid.uuid4().hex[:16]}"
        clean_title = f"{category} – {path.stem.replace('_', ' ').replace('-', ' ').strip().title()}"

        doc: Dict[str, Any] = {
            # Existing uploaded_images schema fields
            "user_id": SYSTEM_REFERENCE_USER_ID,
            "original_filename": path.name,
            "stored_filename": path.name,
            "relative_path": rel_path,
            "mime_type": mime_type,
            "size_bytes": size_bytes,
            "width": width,
            "height": height,
            "created_at": now,
            # Compatible reference-image metadata fields
            "updated_at": now,
            "image_id": image_id,
            "absolute_path": str(path.resolve()),
            "image_format": pil_format,
            "sha256": sha256,
            "room_category": category,
            "source_folder": source_folder,
            "is_reference_image": True,
            "processing_status": "imported",
            "clip_embedding_status": "pending",
            "faiss_index_id": None,
            "redesigned_images": [],
            **service_statuses,
        }

        try:
            uploads_col.insert_one(doc)
            existing_hashes.add(sha256)
            existing_paths.add(rel_path)
            stats["imported"] += 1

            meta_items[sub_rel] = {
                "id": image_id,
                "title": clean_title,
                "room_type": category.lower(),
                "room_category": category,
                "source_folder": source_folder,
                "sha256": sha256,
                "tags": ["indian home", "original reference", category.lower()],
            }
            logger.info(
                "IMPORTED %s | category=%s | %dx%d | %s | sha256=%s",
                rel_path,
                category,
                width,
                height,
                pil_format,
                sha256[:12],
            )
        except Exception as exc:
            stats["errors"].append(f"{rel_path}: DB insert failed: {exc}")
            logger.error("FAILED DB insert for %s: %s", rel_path, exc)

    _save_metadata(settings.reference_metadata_path, meta_data)
    logger.info("Updated metadata registry: %s (%d items)", settings.reference_metadata_path, len(meta_items))

    reindex_result: Optional[Dict[str, Any]] = None
    if build_faiss_index:
        from app.services.faiss_service import faiss_service

        logger.info("Starting real CLIP embedding generation and FAISS indexing...")
        reindex = faiss_service.build_index()
        reindex_result = reindex.model_dump()

        # Sync faiss_index_id & clip_embedding_status back to MongoDB reference documents
        manifest_file = settings.faiss_index_path / "manifest.json"
        if manifest_file.is_file():
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            now = datetime.now(timezone.utc)
            indexed_paths = set()
            for entry in manifest:
                rpath = entry.get("relative_path")
                if not rpath:
                    continue
                indexed_paths.add(rpath)
                uploads_col.update_one(
                    {"relative_path": rpath, "is_reference_image": True},
                    {
                        "$set": {
                            "clip_embedding_status": "indexed",
                            "clip_model": reindex.clip_model,
                            "faiss_index_id": entry.get("index_position"),
                            "processing_status": "indexed",
                            "updated_at": now,
                        }
                    },
                )
            for skipped_name in reindex.skipped_files:
                logger.warning("CLIP/FAISS skipped file: %s", skipped_name)
        logger.info(
            "CLIP + FAISS complete: total_indexed=%d skipped=%d",
            reindex.total_indexed,
            len(reindex.skipped_files),
        )

    mongo_manager.disconnect()

    summary = {
        "discovered": stats["discovered"],
        "valid": stats["valid"],
        "imported": stats["imported"],
        "duplicates_skipped": stats["duplicates_skipped"],
        "invalid_skipped": stats["invalid_skipped"],
        "categories": dict(stats["categories"]),
        "errors": stats["errors"],
        "created_dirs": [str(d) for d in created_dirs],
        "reindex": reindex_result,
    }
    print("\n=== IMPORT SUMMARY ===")
    print(json.dumps(summary, indent=2))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Interia AI reference room images into MongoDB.")
    parser.add_argument(
        "--index",
        action="store_true",
        help="Also generate real Hugging Face CLIP embeddings and build the FAISS index.",
    )
    args = parser.parse_args()
    import_reference_images(build_faiss_index=args.index)


if __name__ == "__main__":
    main()
