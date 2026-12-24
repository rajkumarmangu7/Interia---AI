"""Hugging Face CLIP service for generating normalized image embeddings."""

from pathlib import Path
from typing import Any, List, Optional

import numpy as np
from PIL import Image

from app.config.settings import get_settings
from app.utils.exceptions import ExternalServiceError
from app.utils.logger import get_logger

logger = get_logger(__name__)


class CLIPService:
    """Lazy-loading Hugging Face CLIP image embedding generator."""

    def __init__(self) -> None:
        self._model: Optional[Any] = None
        self._processor: Optional[Any] = None
        self._device: Optional[str] = None
        self._model_name: Optional[str] = None

    @property
    def model_name(self) -> str:
        return get_settings().clip_model_name

    def _resolve_device(self) -> str:
        import torch

        configured = get_settings().clip_device
        if configured == "cuda" and torch.cuda.is_available():
            return "cuda"
        if configured == "auto":
            return "cuda" if torch.cuda.is_available() else "cpu"
        return "cpu"

    def _ensure_loaded(self) -> None:
        target_model = self.model_name
        if self._model is not None and self._processor is not None and self._model_name == target_model:
            return

        try:
            # Use OS certificate store (e.g. Windows Root CA) without disabling TLS verification
            try:
                import truststore

                truststore.inject_into_ssl()
            except Exception:
                pass

            from transformers import CLIPModel, CLIPProcessor

            self._device = self._resolve_device()
            logger.info("Loading CLIP model '%s' on device '%s'...", target_model, self._device)
            self._processor = CLIPProcessor.from_pretrained(target_model)
            self._model = CLIPModel.from_pretrained(target_model).to(self._device)
            self._model.eval()
            self._model_name = target_model
            logger.info("CLIP model '%s' loaded successfully.", target_model)
        except Exception as exc:
            logger.error("Failed to load CLIP model '%s': %s", target_model, exc)
            raise ExternalServiceError(
                f"Failed to load Hugging Face CLIP model '{target_model}'.",
                error_code="CLIP_MODEL_LOAD_FAILED",
            ) from exc

    def embed_image(self, image_path: Path) -> np.ndarray:
        """Generate an L2-normalized float32 CLIP embedding vector for a single image."""
        return self.embed_images([image_path])[0]

    def embed_images(self, image_paths: List[Path]) -> np.ndarray:
        """Generate L2-normalized float32 CLIP embedding vectors for a batch of images."""
        if not image_paths:
            return np.empty((0, 0), dtype=np.float32)

        import torch

        self._ensure_loaded()
        images: List[Image.Image] = []
        for path in image_paths:
            with Image.open(path) as img:
                images.append(img.convert("RGB"))

        try:
            inputs = self._processor(images=images, return_tensors="pt")
            inputs = {k: v.to(self._device) for k, v in inputs.items()}
            with torch.no_grad():
                features = self._model.get_image_features(**inputs)
                # Handle newer transformers returning BaseModelOutputWithPooling or tensor
                if not isinstance(features, torch.Tensor):
                    features = getattr(features, "pooler_output", features[0])
                features = features / features.norm(p=2, dim=-1, keepdim=True).clamp(min=1e-12)
            return features.detach().cpu().numpy().astype(np.float32)
        except Exception as exc:
            logger.error("CLIP embedding computation failed: %s", exc)
            raise ExternalServiceError(
                "Failed to compute CLIP image embeddings.",
                error_code="CLIP_EMBEDDING_FAILED",
            ) from exc


clip_service = CLIPService()
