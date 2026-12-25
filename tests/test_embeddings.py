"""Tests for embedding providers and embedding-configuration compatibility."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.rag.embeddings import (
    E5_SMALL_DIMENSION,
    E5_SMALL_MODEL,
    LocalFastEmbedProvider,
    OpenAIEmbedderProvider,
    create_embedder,
    verify_embedding_compatibility,
)


class _FakeModel:
    pass


def _patch_embeddings(
    monkeypatch: pytest.MonkeyPatch,
    provider: LocalFastEmbedProvider,
    *,
    vector_size: int,
) -> list[str]:
    """Stub the ONNX model so tests capture the exact input texts."""
    captured: list[str] = []

    async def fake_ensure_model() -> _FakeModel:
        return _FakeModel()

    def fake_embed_sync(model: object, texts: list[str]) -> list[list[float]]:
        captured.extend(texts)
        return [[0.0] * vector_size for _ in texts]

    monkeypatch.setattr(provider, "_ensure_model", fake_ensure_model)
    monkeypatch.setattr(provider, "_embed_sync", fake_embed_sync)
    return captured


async def test_e5_provider_prefixes_query_and_passages(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = LocalFastEmbedProvider("multilingual-e5-small", E5_SMALL_DIMENSION)
    captured = _patch_embeddings(monkeypatch, provider, vector_size=E5_SMALL_DIMENSION)

    query_vector = await provider.embed_query("What time is breakfast?")
    passage_vectors = await provider.embed_passages(["Tong Tara 6:00-10:00", "Pool 119 m²"])

    assert captured == [
        "query: What time is breakfast?",
        "passage: Tong Tara 6:00-10:00",
        "passage: Pool 119 m²",
    ]
    assert len(query_vector) == E5_SMALL_DIMENSION
    assert len(passage_vectors) == 2


async def test_non_e5_model_is_not_prefixed(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = LocalFastEmbedProvider("sentence-transformers/all-MiniLM-L6-v2", 384)
    captured = _patch_embeddings(monkeypatch, provider, vector_size=384)

    await provider.embed_query("hello")
    await provider.embed_passages(["world"])

    assert captured == ["hello", "world"]


async def test_embed_passages_short_circuits_empty_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = LocalFastEmbedProvider("multilingual-e5-small", E5_SMALL_DIMENSION)
    captured = _patch_embeddings(monkeypatch, provider, vector_size=E5_SMALL_DIMENSION)

    assert await provider.embed_passages([]) == []
    assert captured == []


async def test_dimension_mismatch_raises_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = LocalFastEmbedProvider("multilingual-e5-small", E5_SMALL_DIMENSION)
    _patch_embeddings(monkeypatch, provider, vector_size=8)

    with pytest.raises(RuntimeError, match="8-dimensional"):
        await provider.embed_query("wrong size")


def test_create_embedder_selects_local_provider() -> None:
    settings = SimpleNamespace(
        embedding_provider="local",
        embedding_model="multilingual-e5-small",
        embedding_dimension=E5_SMALL_DIMENSION,
    )

    embedder = create_embedder(settings)

    assert isinstance(embedder, LocalFastEmbedProvider)
    assert embedder.provider == "local"
    assert embedder.model_name == E5_SMALL_MODEL
    assert embedder.dimension == E5_SMALL_DIMENSION


async def test_create_embedder_selects_openai_provider() -> None:
    pytest.importorskip("openai")
    settings = SimpleNamespace(
        embedding_provider="openai",
        embedding_model="text-embedding-3-small",
        embedding_dimension=1536,
        embedding_api_key="test-embedding-key",
        embedding_api_base_url="",
        rayucode_api_key="test-rayucode-key",
        rayucode_base_url="https://api.rayucode.com/v1",
    )

    embedder = create_embedder(settings)

    try:
        assert isinstance(embedder, OpenAIEmbedderProvider)
        assert embedder.provider == "openai"
        assert embedder.model_name == "text-embedding-3-small"
        assert embedder.dimension == 1536
    finally:
        await embedder.aclose()


def test_create_embedder_rejects_unknown_provider() -> None:
    settings = SimpleNamespace(
        embedding_provider="bogus",
        embedding_model="whatever",
        embedding_dimension=384,
    )

    with pytest.raises(ValueError, match="Unsupported EMBEDDING_PROVIDER"):
        create_embedder(settings)


class _FakeRepo:
    def __init__(self, meta: object | None) -> None:
        self._meta = meta

    async def get_embedding_meta(self) -> object | None:
        return self._meta


def _fake_embedder(provider: str, model_name: str, dimension: int) -> SimpleNamespace:
    return SimpleNamespace(provider=provider, model_name=model_name, dimension=dimension)


async def test_verify_compatibility_passes_when_no_meta_stored() -> None:
    repo = _FakeRepo(None)
    await verify_embedding_compatibility(repo, _fake_embedder("local", E5_SMALL_MODEL, 384))


async def test_verify_compatibility_passes_for_matching_meta() -> None:
    meta = SimpleNamespace(provider="local", model_name=E5_SMALL_MODEL, dimension=384)
    repo = _FakeRepo(meta)

    await verify_embedding_compatibility(repo, _fake_embedder("local", E5_SMALL_MODEL, 384))


async def test_verify_compatibility_rejects_mismatch_without_reset() -> None:
    meta = SimpleNamespace(provider="local", model_name=E5_SMALL_MODEL, dimension=384)
    repo = _FakeRepo(meta)

    with pytest.raises(RuntimeError, match="Embedding configuration changed"):
        await verify_embedding_compatibility(
            repo, _fake_embedder("openai", "text-embedding-3-small", 1536)
        )


async def test_verify_compatibility_allows_reset_when_requested() -> None:
    meta = SimpleNamespace(provider="local", model_name=E5_SMALL_MODEL, dimension=384)
    repo = _FakeRepo(meta)

    await verify_embedding_compatibility(
        repo,
        _fake_embedder("openai", "text-embedding-3-small", 1536),
        allow_reset=True,
    )
