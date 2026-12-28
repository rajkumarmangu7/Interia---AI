"""FAISS similarity index backed by CLIP embeddings for interior reference images."""

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import faiss
import numpy as np

from app.config.settings import get_settings
from app.schemas.similarity_schema import (
    ReindexResponse,
    SimilarReferenceItem,
    SimilaritySearchResponse,
)
from app.services.clip_service import CLIPService, clip_service
from app.utils.file_handler import ALLOWED_EXTENSIONS, build_media_url, ensure_storage_directories
from app.utils.logger import get_logger
from app.utils.metrics import record_retrieval_metrics

logger = get_logger(__name__)

INDEX_FILENAME = "references.faiss"
MANIFEST_FILENAME = "manifest.json"


class FAISSService:
    """Manages building, persisting, and querying a FAISS cosine similarity index."""

    def __init__(self, embedder: CLIPService = clip_service) -> None:
        self._embedder = embedder
        self._index: Optional[faiss.Index] = None
        self._manifest: List[Dict[str, Any]] = []

    @property
    def _index_file(self) -> Path:
        return get_settings().faiss_index_path / INDEX_FILENAME

    @property
    def _manifest_file(self) -> Path:
        return get_settings().faiss_index_path / MANIFEST_FILENAME

    def _load_reference_metadata(self) -> Dict[str, Dict[str, Any]]:
        meta_path = get_settings().reference_metadata_path
        if not meta_path.is_file():
            return {}
        try:
            raw = json.loads(meta_path.read_text(encoding="utf-8"))
            items = raw.get("items", raw) if isinstance(raw, dict) else {}
            return items if isinstance(items, dict) else {}
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not parse reference metadata.json: %s", exc)
            return {}

    def _discover_reference_images(self) -> List[Path]:
        ref_dir = get_settings().reference_images_path
        if not ref_dir.is_dir():
            return []
        excluded_roots = {"redesigned", "thumbnails"}
        files: List[Path] = []
        seen_resolved = set()
        for p in sorted(ref_dir.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in ALLOWED_EXTENSIONS:
                continue
            rel_parts = p.relative_to(ref_dir).parts
            if rel_parts and rel_parts[0].lower() in excluded_roots:
                continue
            resolved = p.resolve()
            if resolved in seen_resolved:
                continue
            seen_resolved.add(resolved)
            files.append(p)
        return files

    def _load_persisted_index(self) -> bool:
        if self._index_file.is_file() and self._manifest_file.is_file():
            try:
                index = faiss.read_index(str(self._index_file))
                manifest = json.loads(self._manifest_file.read_text(encoding="utf-8"))
                if isinstance(manifest, list) and index.ntotal == len(manifest):
                    self._index = index
                    self._manifest = manifest
                    return True
            except Exception as exc:
                logger.warning("Failed to load persisted FAISS index; will rebuild if needed: %s", exc)
        return False

    def build_index(self) -> ReindexResponse:
        """Scan reference_images/, compute CLIP embeddings, and persist the FAISS index."""
        ensure_storage_directories()
        settings = get_settings()
        image_paths = self._discover_reference_images()
        metadata_map = self._load_reference_metadata()

        valid_paths: List[Path] = []
        manifest: List[Dict[str, Any]] = []
        skipped: List[str] = []

        if not image_paths:
            self._index = None
            self._manifest = []
            if self._index_file.is_file():
                self._index_file.unlink()
            self._manifest_file.write_text("[]", encoding="utf-8")
            logger.info("No reference images found in %s; index cleared.", settings.reference_images_path)
            return ReindexResponse(
                clip_model=self._embedder.model_name,
                total_indexed=0,
                reference_dir=str(settings.reference_images_path),
                index_path=str(self._index_file),
                skipped_files=[],
            )

        vectors: List[np.ndarray] = []
        for path in image_paths:
            try:
                vec = self._embedder.embed_image(path)
                vectors.append(vec)
                valid_paths.append(path)
            except Exception as exc:
                logger.warning("Skipping reference image '%s': %s", path.name, exc)
                skipped.append(path.name)

        if not vectors:
            self._index = None
            self._manifest = []
            return ReindexResponse(
                clip_model=self._embedder.model_name,
                total_indexed=0,
                reference_dir=str(settings.reference_images_path),
                index_path=str(self._index_file),
                skipped_files=skipped,
            )

        matrix = np.vstack(vectors).astype(np.float32)
        faiss.normalize_L2(matrix)
        dimension = matrix.shape[1]
        index = faiss.IndexFlatIP(dimension)
        index.add(matrix)

        for idx, path in enumerate(valid_paths):
            sub_rel = path.relative_to(settings.reference_images_path).as_posix()
            rel_path = f"reference_images/{sub_rel}"
            meta = metadata_map.get(sub_rel) or metadata_map.get(rel_path) or metadata_map.get(path.name) or {}
            manifest.append(
                {
                    "reference_id": str(meta.get("id") or path.stem),
                    "filename": path.name,
                    "title": str(meta.get("title") or path.stem.replace("_", " ").replace("-", " ").title()),
                    "style": meta.get("style"),
                    "room_category": meta.get("room_category") or (
                        str(meta["room_type"]).title() if meta.get("room_type") else None
                    ),
                    "room_type": meta.get("room_type") or (
                        str(meta["room_category"]).lower() if meta.get("room_category") else None
                    ),
                    "colors": list(meta.get("colors", [])),
                    "tags": list(meta.get("tags", [])),
                    "description": meta.get("description"),
                    "relative_path": rel_path,
                    "index_position": idx,
                    "faiss_index_id": idx,
                    "sha256": meta.get("sha256"),
                }
            )

        faiss.write_index(index, str(self._index_file))
        self._manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        self._index = index
        self._manifest = manifest

        logger.info("Built FAISS index with %d reference image(s).", len(manifest))
        return ReindexResponse(
            clip_model=self._embedder.model_name,
            total_indexed=len(manifest),
            reference_dir=str(settings.reference_images_path),
            index_path=str(self._index_file),
            skipped_files=skipped,
        )

    def _ensure_index_ready(self) -> Tuple[Optional[faiss.Index], List[Dict[str, Any]]]:
        if self._index is not None and self._manifest:
            return self._index, self._manifest
        if self._load_persisted_index():
            return self._index, self._manifest
        if self._discover_reference_images():
            self.build_index()
            return self._index, self._manifest
        return None, []

    def search_similar(
        self,
        query_image_id: str,
        query_image_path: Path,
        top_k: int = 5,
        style_filter: Optional[str] = None,
        room_type_filter: Optional[str] = None,
    ) -> SimilaritySearchResponse:
        """Search indexed interior reference images using CLIP embeddings + FAISS."""
        search_start = time.perf_counter()
        index, manifest = self._ensure_index_ready()
        if index is None or not manifest:
            record_retrieval_metrics(
                duration_seconds=time.perf_counter() - search_start,
                status="empty",
                result_count=0,
                total_indexed=0,
            )
            return SimilaritySearchResponse(
                query_image_id=query_image_id,
                clip_model=self._embedder.model_name,
                total_indexed=0,
                results=[],
                message=(
                    "No reference images are indexed yet. Add JPG/JPEG/PNG/WEBP interior images "
                    "to backend/reference_images/ and call POST /api/similarity/reindex."
                ),
            )

        try:
            query_vector = self._embedder.embed_image(query_image_path).astype(np.float32)
            if query_vector.ndim == 1:
                query_vector = query_vector.reshape(1, -1)
            faiss.normalize_L2(query_vector)

            search_k = min(len(manifest), max(top_k, len(manifest) if (style_filter or room_type_filter) else top_k))
            scores, indices = index.search(query_vector, search_k)
        except Exception:
            record_retrieval_metrics(
                duration_seconds=time.perf_counter() - search_start,
                status="error",
                result_count=0,
                total_indexed=len(manifest),
            )
            raise

        style_norm = style_filter.strip().lower() if style_filter else None
        room_norm = room_type_filter.strip().lower() if room_type_filter else None

        results: List[SimilarReferenceItem] = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(manifest):
                continue
            item = manifest[idx]
            if style_norm and (item.get("style") or "").strip().lower() != style_norm:
                continue
            if room_norm and (item.get("room_type") or "").strip().lower() != room_norm:
                continue

            room_type_val = item.get("room_type")
            room_cat_val = item.get("room_category") or (room_type_val.title() if room_type_val else None)
            results.append(
                SimilarReferenceItem(
                    reference_id=item["reference_id"],
                    faiss_index_id=item.get("faiss_index_id", item.get("index_position", int(idx))),
                    filename=item["filename"],
                    title=item["title"],
                    room_category=room_cat_val,
                    style=item.get("style"),
                    room_type=room_type_val,
                    colors=item.get("colors", []),
                    tags=item.get("tags", []),
                    description=item.get("description"),
                    image_url=build_media_url(item["relative_path"]),
                    relative_path=item["relative_path"],
                    similarity_score=round(float(score), 4),
                )
            )
            if len(results) >= top_k:
                break

        record_retrieval_metrics(
            duration_seconds=time.perf_counter() - search_start,
            status="hit" if results else "empty",
            result_count=len(results),
            top_score=results[0].similarity_score if results else None,
            total_indexed=len(manifest),
        )
        return SimilaritySearchResponse(
            query_image_id=query_image_id,
            clip_model=self._embedder.model_name,
            total_indexed=len(manifest),
            results=results,
        )


faiss_service = FAISSService()
