from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from uuid import uuid4

import pytest

from noteboker.services.archive import Archive
from noteboker.services.embedder import Embeddings
from noteboker.services.raw_store import RawStore
from noteboker.services.storage import VectorStore

pytestmark = pytest.mark.integration


class _FakeEmbedder:
    model_name = "fake"

    def is_loaded(self) -> bool:
        return True

    def _encode(self, text: str) -> Embeddings:
        seed = (hash(text) % 1000) + 1
        dense = [((seed + i) % 100) * 0.01 for i in range(1024)]
        norm = sum(x * x for x in dense) ** 0.5 or 1.0
        return Embeddings(
            dense=[x / norm for x in dense],
            sparse_indices=[seed % 100, (seed + 1) % 100],
            sparse_values=[0.6, 0.3],
        )

    def encode_one(self, text: str) -> Embeddings:
        return self._encode(text)

    def encode_query(self, text: str) -> Embeddings:
        return self._encode(text)


@pytest.fixture
async def archive(qdrant_url: str, tmp_path: Path) -> AsyncIterator[Archive]:
    collection = f"test_{uuid4().hex[:8]}"
    store = VectorStore(qdrant_url, collection)
    embedder = _FakeEmbedder()
    raw = RawStore(tmp_path / "raw", tmp_path / "att")
    a = Archive(store, embedder, raw)  # type: ignore[arg-type]
    await a.initialise()
    try:
        yield a
    finally:
        try:
            await store._client.delete_collection(collection)
        except Exception:
            pass


async def test_save_then_get_returns_full_memory(archive: Archive) -> None:
    saved = await archive.save(
        section="s",
        title="title",
        summary="summary text",
        raw="full transcript",
    )

    got = await archive.get(saved.id)

    assert got is not None
    assert got["title"] == "title"
    assert "full transcript" in got["raw_content"]
    assert Path(saved.raw_path).exists()


async def test_search_respects_section_filter(archive: Archive) -> None:
    in_section = await archive.save(
        section="lenses",
        title="Sony 50mm",
        summary="Sony FE 50mm f1.4 GM for portraits",
        tags=["camera"],
    )
    await archive.save(
        section="cars",
        title="Mazda CX-5",
        summary="Mazda CX-5 SUV comparison",
    )

    hits = await archive.search("Sony lens", section="lenses")
    hit_ids = {h.id for h in hits}

    assert in_section.id in hit_ids
    assert all(h.section == "lenses" for h in hits)


async def test_delete_removes_vector_and_raw_file(archive: Archive) -> None:
    saved = await archive.save(section="s", title="t", summary="su", raw="raw")
    raw_path = Path(saved.raw_path)
    assert raw_path.exists()

    deleted = await archive.delete(saved.id)

    assert deleted is True
    assert await archive.get(saved.id) is None
    assert not raw_path.exists()


async def test_list_sections_aggregates(archive: Archive) -> None:
    await archive.save(section="a", title="t1", summary="s1")
    await archive.save(section="a", title="t2", summary="s2")
    await archive.save(section="b", title="t3", summary="s3")

    sections = await archive.list_sections()
    by_name = {s.name: s.count for s in sections}

    assert by_name == {"a": 2, "b": 1}


async def test_health_reports_ok(archive: Archive) -> None:
    await archive.save(section="s", title="t", summary="su")

    status = await archive.health()

    assert status.qdrant == "ok"
    assert status.collection_exists is True
    assert status.memory_count >= 1
    assert status.model == "fake"


async def test_save_with_attachment_round_trip(archive: Archive) -> None:
    import base64

    from noteboker.models import AttachmentInput

    payload = b"BOOK CONTENT"
    saved = await archive.save(
        section="books",
        title="Atomic Habits",
        summary="Book about building habits.",
        attachments=[
            AttachmentInput(
                filename="atomic-habits.pdf",
                content_b64=base64.b64encode(payload).decode("ascii"),
            )
        ],
    )

    assert len(saved.attachments) == 1
    assert saved.attachments[0].filename == "atomic-habits.pdf"
    assert saved.attachments[0].size_bytes == len(payload)

    got = await archive.get(saved.id)
    assert got is not None
    assert len(got["attachments"]) == 1
    assert got["attachments"][0]["filename"] == "atomic-habits.pdf"

    hits = await archive.search("habits")
    target = next(h for h in hits if h.id == saved.id)
    assert target.attachment_count == 1

    await archive.delete(saved.id)


async def test_delete_removes_attachment_files(
    archive: Archive, tmp_path: Path
) -> None:
    import base64

    from noteboker.models import AttachmentInput

    saved = await archive.save(
        section="books",
        title="Test",
        summary="t",
        attachments=[
            AttachmentInput(
                filename="file.bin",
                content_b64=base64.b64encode(b"data").decode("ascii"),
            )
        ],
    )

    attachment_file = tmp_path / "att" / f"2026-05-27-{str(saved.id)[:8]}" / "file.bin"
    # Path depends on fixture's tmp_path/att location — find by walking instead:
    found = list((tmp_path / "att").rglob("file.bin"))
    assert len(found) == 1
    attachment_file = found[0]
    assert attachment_file.exists()

    deleted = await archive.delete(saved.id)

    assert deleted is True
    assert not attachment_file.exists()
    assert not attachment_file.parent.exists()
