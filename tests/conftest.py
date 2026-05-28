from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import pytest

from noteboker.models import Memory
from noteboker.services.embedder import Embeddings


@pytest.fixture
def make_memory() -> Callable[..., Memory]:
    def _make(**overrides: Any) -> Memory:
        defaults: dict[str, Any] = dict(
            id=uuid4(),
            section="test-section",
            title="Test Title",
            summary="Test summary content",
            tags=["t1"],
            raw_path="",
            created_at=datetime(2026, 5, 27, 14, 30, tzinfo=timezone.utc),
        )
        defaults.update(overrides)
        return Memory(**defaults)

    return _make


@pytest.fixture
def fake_embeddings() -> Embeddings:
    return Embeddings(
        dense=[0.01] * 1024,
        sparse_indices=[1, 5, 9],
        sparse_values=[0.5, 0.3, 0.2],
    )


@pytest.fixture(scope="session")
def qdrant_url() -> Iterator[str]:
    from testcontainers.qdrant import QdrantContainer

    with QdrantContainer("qdrant/qdrant:v1.11.0") as container:
        host = container.get_container_host_ip()
        port = container.get_exposed_port(6333)
        yield f"http://{host}:{port}"
