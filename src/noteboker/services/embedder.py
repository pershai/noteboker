from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    TextEmbedding = Any
    SparseTextEmbedding = Any


@dataclass(frozen=True)
class Embeddings:
    dense: list[float]
    sparse_indices: list[int]
    sparse_values: list[float]


class Embedder:
    def __init__(
        self,
        model_name: str,
        device: str = "cpu",
        batch_size: int = 8,
        sparse_model_name: str = "Qdrant/bm25",
    ) -> None:
        self._model_name = model_name
        self._device = device
        self._batch_size = batch_size
        self._sparse_model_name = sparse_model_name
        self._dense_model: TextEmbedding | None = None
        self._sparse_model: SparseTextEmbedding | None = None

    @property
    def model_name(self) -> str:
        return self._model_name

    def is_loaded(self) -> bool:
        return self._dense_model is not None and self._sparse_model is not None

    def _ensure_loaded(self) -> None:
        if self._dense_model is not None and self._sparse_model is not None:
            return

        from fastembed import SparseTextEmbedding, TextEmbedding

        providers = (
            ["CUDAExecutionProvider", "CPUExecutionProvider"]
            if self._device == "cuda"
            else None
        )
        self._dense_model = TextEmbedding(
            model_name=self._model_name,
            providers=providers,
        )
        self._sparse_model = SparseTextEmbedding(
            model_name=self._sparse_model_name,
            providers=providers,
        )

    def encode_one(self, text: str) -> Embeddings:
        """Encode a document. fastembed adds doc-side prefixes (e.g. 'passage: ')."""
        self._ensure_loaded()
        assert self._dense_model is not None and self._sparse_model is not None

        dense_vec = next(iter(self._dense_model.embed([text], batch_size=1)))
        sparse_vec = next(iter(self._sparse_model.embed([text], batch_size=1)))

        return Embeddings(
            dense=dense_vec.tolist(),
            sparse_indices=sparse_vec.indices.tolist(),
            sparse_values=sparse_vec.values.tolist(),
        )

    def encode_query(self, text: str) -> Embeddings:
        """Encode a search query. fastembed adds query-side prefixes (e.g. 'query: ')."""
        self._ensure_loaded()
        assert self._dense_model is not None and self._sparse_model is not None

        dense_vec = next(iter(self._dense_model.query_embed([text])))
        sparse_vec = next(iter(self._sparse_model.query_embed([text])))

        return Embeddings(
            dense=dense_vec.tolist(),
            sparse_indices=sparse_vec.indices.tolist(),
            sparse_values=sparse_vec.values.tolist(),
        )
