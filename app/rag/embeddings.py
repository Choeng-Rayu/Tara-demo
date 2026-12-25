"""Embedding providers for the Tara Angkor Hotel RAG pipeline."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from app.config import Settings

logger = logging.getLogger(__name__)

E5_SMALL_MODEL = "intfloat/multilingual-e5-small"
E5_SMALL_DIMENSION = 384

# Friendly aliases accepted in EMBEDDING_MODEL.
_MODEL_ALIASES: dict[str, str] = {
    "multilingual-e5-small": E5_SMALL_MODEL,
}

_OPENAI_BATCH_SIZE = 96


@runtime_checkable
class Embedder(Protocol):
    """Common interface for query/passage embedding providers."""

    provider: str
    model_name: str
    dimension: int

    async def warmup(self) -> None: ...

    async def embed_query(self, text: str) -> list[float]: ...

    async def embed_passages(self, texts: list[str]) -> list[list[float]]: ...


def _fastembed_symbols() -> tuple[Any, Any, Any]:
    """Import fastembed lazily so the module is importable without the dependency."""
    from fastembed import TextEmbedding

    try:
        from fastembed.common.model_description import ModelSource, PoolingType
    except ImportError:  # pragma: no cover - older/newer fastembed layouts
        from fastembed import ModelSource, PoolingType  # type: ignore[attr-defined]

    return TextEmbedding, ModelSource, PoolingType


def _register_e5_small_custom_model(TextEmbedding: Any) -> None:
    """Register the quantized multilingual-e5-small ONNX model idempotently."""
    _, ModelSource, PoolingType = _fastembed_symbols()
    try:
        TextEmbedding.add_custom_model(
            model=E5_SMALL_MODEL,
            pooling=PoolingType.MEAN,
            normalization=True,
            sources=ModelSource(hf="Xenova/multilingual-e5-small"),
            dim=E5_SMALL_DIMENSION,
            model_file="onnx/model_quantized.onnx",
            license="mit",
            size_in_gb=0.12,
            description="Multilingual E5 Small (384-dim, ~100 languages including Khmer)",
        )
    except ValueError:
        # fastembed raises when the model is already registered; keep it idempotent.
        logger.debug("Embedding model %s was already registered.", E5_SMALL_MODEL)


class LocalFastEmbedProvider:
    """Local ONNX embeddings via ``fastembed.TextEmbedding``."""

    provider = "local"

    def __init__(self, model_name: str, dimension: int = E5_SMALL_DIMENSION) -> None:
        self.model_name = _MODEL_ALIASES.get(model_name, model_name)
        self.dimension = int(dimension)
        self._model: Any | None = None
        self._load_lock = asyncio.Lock()

    @property
    def _uses_e5_prefix(self) -> bool:
        return "e5" in self.model_name.lower()

    async def warmup(self) -> None:
        await self._ensure_model()
        await self.embed_query("warmup")

    async def embed_query(self, text: str) -> list[float]:
        prefixed = f"query: {text}" if self._uses_e5_prefix else text
        vectors = await self._embed([prefixed])
        return vectors[0]

    async def embed_passages(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        inputs = [f"passage: {text}" if self._uses_e5_prefix else text for text in texts]
        return await self._embed(inputs)

    async def _embed(self, texts: Sequence[str]) -> list[list[float]]:
        model = await self._ensure_model()
        raw_vectors = await asyncio.to_thread(self._embed_sync, model, list(texts))
        vectors = [[float(value) for value in vector] for vector in raw_vectors]
        for vector in vectors:
            self._validate_dimension(vector)
        return vectors

    async def _ensure_model(self) -> Any:
        if self._model is not None:
            return self._model
        async with self._load_lock:
            if self._model is None:
                self._model = await asyncio.to_thread(self._load_model)
        return self._model

    def _load_model(self) -> Any:
        TextEmbedding, _, _ = _fastembed_symbols()
        if self.model_name == E5_SMALL_MODEL:
            _register_e5_small_custom_model(TextEmbedding)
        logger.info("Loading local embedding model %s", self.model_name)
        return TextEmbedding(model_name=self.model_name)

    @staticmethod
    def _embed_sync(model: Any, texts: list[str]) -> list[Any]:
        return list(model.embed(texts))

    def _validate_dimension(self, vector: Sequence[float]) -> None:
        if len(vector) != self.dimension:
            raise RuntimeError(
                f"Embedding model {self.model_name!r} returned a {len(vector)}-dimensional "
                f"vector but EMBEDDING_DIMENSION is {self.dimension}. Update "
                "EMBEDDING_DIMENSION or rebuild the index with a matching model."
            )


class OpenAIEmbedderProvider:
    """OpenAI-compatible embeddings API provider."""

    provider = "openai"

    def __init__(self, settings: Settings) -> None:
        from openai import AsyncOpenAI

        self.model_name = settings.embedding_model
        self.dimension = int(settings.embedding_dimension)

        api_key = _secret_value(settings.embedding_api_key) or _secret_value(
            settings.rayucode_api_key
        )
        base_url = (settings.embedding_api_base_url or "").strip() or settings.rayucode_base_url
        if not api_key:
            raise ValueError(
                "EMBEDDING_PROVIDER=openai requires EMBEDDING_API_KEY or RAYUCODE_API_KEY."
            )

        self._client = AsyncOpenAI(api_key=api_key, base_url=base_url or None)

    async def warmup(self) -> None:
        await self.embed_query("warmup")

    async def embed_query(self, text: str) -> list[float]:
        vectors = await self._embed([text])
        return vectors[0]

    async def embed_passages(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        for start in range(0, len(texts), _OPENAI_BATCH_SIZE):
            batch = texts[start : start + _OPENAI_BATCH_SIZE]
            vectors.extend(await self._embed(batch))
        return vectors

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        response = await self._client.embeddings.create(model=self.model_name, input=texts)
        ordered = sorted(response.data, key=lambda item: item.index)
        vectors = [[float(value) for value in item.embedding] for item in ordered]
        for vector in vectors:
            self._validate_dimension(vector)
        return vectors

    def _validate_dimension(self, vector: Sequence[float]) -> None:
        if len(vector) != self.dimension:
            raise RuntimeError(
                f"Embedding model {self.model_name!r} returned a {len(vector)}-dimensional "
                f"vector but EMBEDDING_DIMENSION is {self.dimension}. Update "
                "EMBEDDING_DIMENSION or rebuild the index with a matching model."
            )

    async def aclose(self) -> None:
        await self._client.close()


def _secret_value(value: Any) -> str:
    if value is None:
        return ""
    if hasattr(value, "get_secret_value"):
        return str(value.get_secret_value())
    return str(value)


def create_embedder(settings: Settings) -> Embedder:
    """Build the configured embedding provider."""
    provider = (settings.embedding_provider or "local").strip().lower()
    if provider == "local":
        return LocalFastEmbedProvider(settings.embedding_model, settings.embedding_dimension)
    if provider == "openai":
        return OpenAIEmbedderProvider(settings)
    raise ValueError(
        f"Unsupported EMBEDDING_PROVIDER {settings.embedding_provider!r}; "
        "expected 'local' or 'openai'."
    )


async def verify_embedding_compatibility(
    repo: Any,
    embedder: Embedder,
    allow_reset: bool = False,
) -> None:
    """Ensure stored vectors were produced by the configured embedder.

    Raises a clear ``RuntimeError`` when the stored ``(provider, model_name,
    dimension)`` differs from the current embedder unless ``allow_reset`` is
    explicitly ``True`` (used by rebuild flows that re-embed every document).
    """
    meta = await repo.get_embedding_meta()
    if meta is None:
        return

    stored = (meta.provider, meta.model_name, int(meta.dimension))
    current = (embedder.provider, embedder.model_name, int(embedder.dimension))
    if stored == current:
        return

    if allow_reset is True:
        logger.warning(
            "Embedding metadata mismatch (%s vs %s); continuing because allow_reset=True.",
            stored,
            current,
        )
        return

    raise RuntimeError(
        "Embedding configuration changed: the knowledge base was ingested with "
        f"provider={stored[0]!r}, model={stored[1]!r}, dimension={stored[2]}, but the "
        f"current embedder is provider={current[0]!r}, model={current[1]!r}, "
        f"dimension={current[2]}. Re-ingest with `python -m scripts.ingest --rebuild` "
        "or restore the previous embedding settings."
    )
