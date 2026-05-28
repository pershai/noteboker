from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from noteboker.models import Memory
from noteboker.services.embedder import Embeddings
from noteboker.services.storage import VectorStore

pytestmark = pytest.mark.integration


def _emb(seed: int = 0) -> Embeddings:
    dense = [(seed + i % 7) * 0.01 for i in range(1024)]
    norm = sum(x * x for x in dense) ** 0.5 or 1.0
    return Embeddings(
        dense=[x / norm for x in dense],
        sparse_indices=[seed, seed + 1, seed + 2],
        sparse_values=[0.6, 0.3, 0.1],
    )


def _memory(
    section: str = "s",
    title: str = "t",
    tags: list[str] | None = None,
    created_at: datetime | None = None,
) -> Memory:
    return Memory(
        section=section,
        title=title,
        summary=f"summary {title}",
        tags=tags or [],
        raw_path="/tmp/x.md",
        created_at=created_at or datetime.now(timezone.utc),
    )


@pytest.fixture
async def store(qdrant_url: str) -> AsyncIterator[VectorStore]:
    collection = f"test_{uuid4().hex[:8]}"
    s = VectorStore(qdrant_url, collection)
    await s.ensure_collection()
    try:
        yield s
    finally:
        try:
            await s._client.delete_collection(collection)
        except Exception:
            pass


async def test_ensure_collection_is_idempotent(store: VectorStore) -> None:
    await store.ensure_collection()


async def test_upsert_and_get_roundtrip(store: VectorStore) -> None:
    m = _memory()
    await store.upsert(m, _emb(1))

    got = await store.get(m.id)

    assert got is not None
    assert got.section == m.section
    assert got.title == m.title


async def test_get_missing_returns_none(store: VectorStore) -> None:
    assert await store.get(uuid4()) is None


async def test_search_finds_upserted(store: VectorStore) -> None:
    m = _memory(title="findme")
    e = _emb(42)
    await store.upsert(m, e)

    hits = await store.search(e, section=None, tags=None, top_k=5)

    assert any(h.id == m.id for h in hits)


async def test_search_filters_by_section(store: VectorStore) -> None:
    m1 = _memory(section="lenses", title="a")
    m2 = _memory(section="cars", title="b")
    e = _emb(7)
    await store.upsert(m1, e)
    await store.upsert(m2, e)

    hits = await store.search(e, section="lenses", tags=None, top_k=10)

    assert {h.id for h in hits} == {m1.id}


async def test_search_filters_by_tags(store: VectorStore) -> None:
    m1 = _memory(title="x", tags=["foo", "bar"])
    m2 = _memory(title="y", tags=["bar"])
    e = _emb(7)
    await store.upsert(m1, e)
    await store.upsert(m2, e)

    hits = await store.search(e, section=None, tags=["foo"], top_k=10)

    assert {h.id for h in hits} == {m1.id}


async def test_list_sections_counts(store: VectorStore) -> None:
    for _ in range(3):
        await store.upsert(_memory(section="x"), _emb(1))
    await store.upsert(_memory(section="y"), _emb(2))

    sections = await store.list_sections()
    by_name = {s.name: s.count for s in sections}

    assert by_name == {"x": 3, "y": 1}


async def test_recent_orders_desc(store: VectorStore) -> None:
    base = datetime(2026, 5, 27, 10, 0, tzinfo=timezone.utc)
    for i in range(3):
        m = _memory(title=f"m{i}", created_at=base + timedelta(hours=i))
        await store.upsert(m, _emb(i + 1))

    recent = await store.recent(section=None, limit=10)

    assert [r.title for r in recent] == ["m2", "m1", "m0"]


async def test_recent_filters_by_section(store: VectorStore) -> None:
    await store.upsert(_memory(section="a", title="a1"), _emb(1))
    await store.upsert(_memory(section="b", title="b1"), _emb(2))

    recent = await store.recent(section="a", limit=10)

    assert {r.title for r in recent} == {"a1"}


async def test_delete_removes_point(store: VectorStore) -> None:
    m = _memory()
    await store.upsert(m, _emb(1))
    assert await store.get(m.id) is not None

    deleted = await store.delete(m.id)

    assert deleted is True
    assert await store.get(m.id) is None


async def test_delete_missing_returns_false(store: VectorStore) -> None:
    assert await store.delete(uuid4()) is False


async def test_health_reports_collection_state(store: VectorStore) -> None:
    await store.upsert(_memory(), _emb(1))

    exists, count = await store.health()

    assert exists is True
    assert count >= 1
