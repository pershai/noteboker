from __future__ import annotations

import sys
from typing import Any
from unittest.mock import MagicMock

import numpy as np

from noteboker.services.embedder import Embedder, Embeddings


class _FakeSparse:
    def __init__(self, indices: list[int], values: list[float]) -> None:
        self.indices = np.array(indices, dtype=np.int64)
        self.values = np.array(values, dtype=np.float32)


def _install_fake_fastembed(monkeypatch: Any) -> MagicMock:
    """Install a fake `fastembed` module returning configurable per-call outputs."""
    fake_dense = MagicMock()
    fake_sparse = MagicMock()
    fake_module = MagicMock()
    fake_module.TextEmbedding.return_value = fake_dense
    fake_module.SparseTextEmbedding.return_value = fake_sparse
    monkeypatch.setitem(sys.modules, "fastembed", fake_module)
    return fake_module


def _set_doc_outputs(
    module: MagicMock,
    dense: list[float],
    sparse_indices: list[int],
    sparse_values: list[float],
) -> None:
    module.TextEmbedding.return_value.embed.return_value = iter(
        [np.array(dense, dtype=np.float32)]
    )
    module.SparseTextEmbedding.return_value.embed.return_value = iter(
        [_FakeSparse(sparse_indices, sparse_values)]
    )


def _set_query_outputs(
    module: MagicMock,
    dense: list[float],
    sparse_indices: list[int],
    sparse_values: list[float],
) -> None:
    module.TextEmbedding.return_value.query_embed.return_value = iter(
        [np.array(dense, dtype=np.float32)]
    )
    module.SparseTextEmbedding.return_value.query_embed.return_value = iter(
        [_FakeSparse(sparse_indices, sparse_values)]
    )


def test_encode_one_uses_document_embed_path(monkeypatch: Any) -> None:
    module = _install_fake_fastembed(monkeypatch)
    _set_doc_outputs(module, [0.1, 0.2, 0.3], [101, 202], [0.5, 0.3])

    embedder = Embedder("intfloat/multilingual-e5-large")
    assert embedder.is_loaded() is False

    result = embedder.encode_one("some document")

    assert isinstance(result, Embeddings)
    assert result.sparse_indices == [101, 202]
    assert embedder.is_loaded() is True
    # encode_one must go through document-side embed, not query_embed
    module.TextEmbedding.return_value.embed.assert_called_once()
    module.TextEmbedding.return_value.query_embed.assert_not_called()


def test_encode_query_uses_query_embed_path(monkeypatch: Any) -> None:
    module = _install_fake_fastembed(monkeypatch)
    _set_query_outputs(module, [0.9, 0.8], [303], [0.7])

    embedder = Embedder("intfloat/multilingual-e5-large")
    result = embedder.encode_query("some query")

    assert result.dense[0] > 0.5
    assert result.sparse_indices == [303]
    module.TextEmbedding.return_value.query_embed.assert_called_once()
    module.TextEmbedding.return_value.embed.assert_not_called()


def test_models_are_loaded_only_once(monkeypatch: Any) -> None:
    module = _install_fake_fastembed(monkeypatch)
    _set_doc_outputs(module, [0.1], [1], [0.5])

    embedder = Embedder("intfloat/multilingual-e5-large")
    embedder._ensure_loaded()
    embedder._ensure_loaded()

    assert module.TextEmbedding.call_count == 1
    assert module.SparseTextEmbedding.call_count == 1


def test_model_name_exposed(monkeypatch: Any) -> None:
    _install_fake_fastembed(monkeypatch)
    embedder = Embedder("custom/model-name")
    assert embedder.model_name == "custom/model-name"


def test_cuda_device_sets_providers(monkeypatch: Any) -> None:
    module = _install_fake_fastembed(monkeypatch)

    embedder = Embedder("intfloat/multilingual-e5-large", device="cuda")
    embedder._ensure_loaded()

    _, kwargs = module.TextEmbedding.call_args
    assert kwargs["providers"] == [
        "CUDAExecutionProvider",
        "CPUExecutionProvider",
    ]


def test_cpu_device_passes_default_providers(monkeypatch: Any) -> None:
    module = _install_fake_fastembed(monkeypatch)

    embedder = Embedder("intfloat/multilingual-e5-large", device="cpu")
    embedder._ensure_loaded()

    _, kwargs = module.TextEmbedding.call_args
    assert kwargs["providers"] is None
