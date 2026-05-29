from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from noteboker.models import (
    Attachment,
    AttachmentInput,
    HealthStatus,
    RecentItem,
    SaveResult,
    SearchHit,
    SectionInfo,
)
from noteboker.services.archive import Archive


@pytest.fixture
def deps(tmp_path: Any, fake_embeddings: Any) -> tuple[AsyncMock, MagicMock, MagicMock]:
    store = AsyncMock()
    embedder = MagicMock()
    embedder.model_name = "test-model"
    embedder.is_loaded.return_value = True
    embedder.encode_one.return_value = fake_embeddings
    embedder.encode_query.return_value = fake_embeddings
    raw = MagicMock()
    raw.write.return_value = str(tmp_path / "fake.md")
    raw.read.return_value = "raw content"
    raw.write_attachments.return_value = []
    return store, embedder, raw


@pytest.fixture
def archive(deps: tuple[AsyncMock, MagicMock, MagicMock]) -> Archive:
    store, embedder, raw = deps
    return Archive(store, embedder, raw)


async def test_save_writes_raw_embeds_and_upserts(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
    fake_embeddings: Any,
) -> None:
    store, embedder, raw = deps

    result = await archive.save(
        section="lenses",
        title="Sony 50mm",
        summary="some summary",
        raw="full transcript",
        tags=["camera"],
    )

    assert isinstance(result, SaveResult)
    assert result.section == "lenses"
    raw.write.assert_called_once()
    embedder.encode_one.assert_called_once_with("some summary")
    store.upsert.assert_awaited_once()

    memory_arg, embeddings_arg = store.upsert.await_args.args
    assert memory_arg.title == "Sony 50mm"
    assert memory_arg.tags == ["camera"]
    # save() should NOT set updated_at — only edits do
    assert memory_arg.updated_at is None
    assert embeddings_arg == fake_embeddings


async def test_save_strips_whitespace(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
) -> None:
    store, _, _ = deps

    result = await archive.save(section="  lenses  ", title="  title  ", summary="s")

    assert result.section == "lenses"
    memory_arg, _ = store.upsert.await_args.args
    assert memory_arg.title == "title"


async def test_search_delegates_with_embeddings(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
    fake_embeddings: Any,
) -> None:
    store, embedder, _ = deps
    hit = SearchHit(
        id=uuid4(),
        title="hit",
        summary_snippet="snip",
        score=0.9,
        section="lenses",
    )
    store.search.return_value = [hit]

    hits = await archive.search("query", section="lenses", tags=["a"], top_k=3)

    assert hits == [hit]
    embedder.encode_query.assert_called_once_with("query")
    store.search.assert_awaited_once_with(fake_embeddings, "lenses", ["a"], 3)


async def test_get_returns_combined_dict(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
    make_memory: Any,
) -> None:
    store, _, raw = deps
    memory = make_memory(raw_path="/tmp/x.md")
    store.get.return_value = memory

    result = await archive.get(memory.id)

    assert result is not None
    assert result["id"] == str(memory.id)
    assert result["raw_content"] == "raw content"
    raw.read.assert_called_once_with("/tmp/x.md")


async def test_get_returns_none_for_missing(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
) -> None:
    store, _, _ = deps
    store.get.return_value = None

    assert await archive.get(uuid4()) is None


async def test_delete_removes_vector_and_file(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
    make_memory: Any,
    tmp_path: Any,
) -> None:
    store, _, raw = deps
    raw_file = tmp_path / "to-delete.md"
    raw_file.write_text("data", encoding="utf-8")
    memory = make_memory(raw_path=str(raw_file))
    store.get.return_value = memory
    store.delete.return_value = True

    result = await archive.delete(memory.id)

    assert result is True
    assert not raw_file.exists()
    store.delete.assert_awaited_once_with(memory.id)
    raw.delete_attachments.assert_called_once_with(memory)


async def test_save_passes_attachments_through(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
) -> None:
    store, _, raw = deps
    stored = [
        Attachment(filename="book.pdf", size_bytes=100, relative_path="x/book.pdf")
    ]
    raw.write_attachments.return_value = stored

    inputs = [AttachmentInput(filename="book.pdf", content_b64="aGVsbG8=")]
    result = await archive.save(
        section="books",
        title="t",
        summary="s",
        attachments=inputs,
    )

    raw.write_attachments.assert_called_once()
    call_memory, call_atts = raw.write_attachments.call_args.args
    assert call_atts == inputs
    assert result.attachments == stored
    memory_arg, _ = store.upsert.await_args.args
    assert memory_arg.attachments == stored


async def test_save_without_attachments_passes_empty_list(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
) -> None:
    _, _, raw = deps

    await archive.save(section="s", title="t", summary="su")

    _, atts = raw.write_attachments.call_args.args
    assert atts == []


async def test_update_changes_title_and_tags(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
    make_memory: Any,
) -> None:
    store, _, raw = deps
    memory = make_memory(title="old", tags=["a"])
    store.get.return_value = memory

    updated = await archive.update(memory.id, title="new", tags=["b", "c"])

    assert updated is not None
    assert updated.title == "new"
    assert updated.tags == ["b", "c"]
    assert updated.updated_at is not None
    payload = store.update_payload.await_args.args[1]
    assert payload["title"] == "new"
    assert payload["tags"] == ["b", "c"]
    assert "updated_at" in payload
    raw.update_frontmatter.assert_called_once()


async def test_update_strips_title_whitespace(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
    make_memory: Any,
) -> None:
    store, _, _ = deps
    memory = make_memory()
    store.get.return_value = memory

    updated = await archive.update(memory.id, title="  trimmed  ")

    assert updated is not None
    assert updated.title == "trimmed"


async def test_update_missing_returns_none(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
) -> None:
    store, _, _ = deps
    store.get.return_value = None

    result = await archive.update(uuid4(), title="x")

    assert result is None
    store.update_payload.assert_not_awaited()


async def test_update_no_fields_skips_persist(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
    make_memory: Any,
) -> None:
    store, _, raw = deps
    memory = make_memory()
    store.get.return_value = memory

    await archive.update(memory.id)

    store.update_payload.assert_not_awaited()
    raw.update_frontmatter.assert_not_called()


async def test_add_attachments_appends(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
    make_memory: Any,
) -> None:
    store, _, raw = deps
    existing = Attachment(
        filename="old.pdf", size_bytes=100, relative_path="x/old.pdf"
    )
    memory = make_memory()
    memory.attachments = [existing]
    store.get.return_value = memory

    new_one = Attachment(
        filename="new.pdf", size_bytes=50, relative_path="x/new.pdf"
    )
    raw.write_attachments.return_value = [new_one]

    inputs = [AttachmentInput(filename="new.pdf", content_b64="aGVsbG8=")]
    result = await archive.add_attachments(memory.id, inputs)

    assert result is not None
    assert result.attachments == [existing, new_one]
    assert result.updated_at is not None
    store.update_payload.assert_awaited_once()
    payload_arg = store.update_payload.await_args.args[1]
    assert len(payload_arg["attachments"]) == 2
    assert "updated_at" in payload_arg


async def test_replace_summary_reembeds_and_upserts(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
    make_memory: Any,
    fake_embeddings: Any,
) -> None:
    store, embedder, raw = deps
    memory = make_memory(summary="old summary")
    store.get.return_value = memory

    updated = await archive.replace_summary(memory.id, "new summary")

    assert updated is not None
    assert updated.summary == "new summary"
    assert updated.updated_at is not None
    embedder.encode_one.assert_called_once_with("new summary")
    store.upsert.assert_awaited_once()
    upserted_memory, upserted_embeddings = store.upsert.await_args.args
    assert upserted_memory.summary == "new summary"
    assert upserted_memory.updated_at is not None
    assert upserted_embeddings == fake_embeddings
    raw.rewrite_summary.assert_called_once_with(memory)


async def test_replace_summary_missing_returns_none(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
) -> None:
    store, _, _ = deps
    store.get.return_value = None

    result = await archive.replace_summary(uuid4(), "x")

    assert result is None
    store.upsert.assert_not_awaited()


async def test_remove_attachment_removes_file_and_updates_payload(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
    make_memory: Any,
) -> None:
    store, _, raw = deps
    keep = Attachment(filename="keep.pdf", size_bytes=10, relative_path="x/keep.pdf")
    drop = Attachment(filename="drop.pdf", size_bytes=20, relative_path="x/drop.pdf")
    memory = make_memory()
    memory.attachments = [keep, drop]
    store.get.return_value = memory

    result = await archive.remove_attachment(memory.id, "drop.pdf")

    assert result is not None
    assert [a.filename for a in result.attachments] == ["keep.pdf"]
    assert result.updated_at is not None
    raw.remove_attachment_file.assert_called_once_with(memory, "drop.pdf")
    store.update_payload.assert_awaited_once()
    payload_arg = store.update_payload.await_args.args[1]
    assert payload_arg["attachments"][0]["filename"] == "keep.pdf"
    assert "updated_at" in payload_arg


async def test_remove_attachment_strips_path_traversal(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
    make_memory: Any,
) -> None:
    store, _, _ = deps
    target = Attachment(filename="ok.bin", size_bytes=1, relative_path="x/ok.bin")
    memory = make_memory()
    memory.attachments = [target]
    store.get.return_value = memory

    result = await archive.remove_attachment(memory.id, "../../ok.bin")

    assert result is not None
    assert result.attachments == []


async def test_remove_attachment_not_found_returns_none(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
    make_memory: Any,
) -> None:
    store, _, _ = deps
    memory = make_memory()
    memory.attachments = [
        Attachment(filename="x.bin", size_bytes=1, relative_path="x/x.bin")
    ]
    store.get.return_value = memory

    result = await archive.remove_attachment(memory.id, "nope.bin")

    assert result is None
    store.update_payload.assert_not_awaited()


async def test_add_attachments_rejects_duplicate_filename(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
    make_memory: Any,
) -> None:
    store, _, _ = deps
    existing = Attachment(filename="dup.pdf", size_bytes=1, relative_path="x/dup.pdf")
    memory = make_memory()
    memory.attachments = [existing]
    store.get.return_value = memory

    import pytest as _pytest

    with _pytest.raises(ValueError, match="already exists"):
        await archive.add_attachments(
            memory.id,
            [AttachmentInput(filename="dup.pdf", content_b64="aGVsbG8=")],
        )


async def test_delete_tolerates_missing_raw_file(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
    make_memory: Any,
) -> None:
    store, _, _ = deps
    memory = make_memory(raw_path="/nonexistent/path.md")
    store.get.return_value = memory
    store.delete.return_value = True

    result = await archive.delete(memory.id)
    assert result is True


async def test_delete_missing_returns_false(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
) -> None:
    store, _, _ = deps
    store.get.return_value = None

    result = await archive.delete(uuid4())

    assert result is False
    store.delete.assert_not_awaited()


async def test_list_sections_delegates(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
) -> None:
    store, _, _ = deps
    sections = [SectionInfo(name="a", count=2)]
    store.list_sections.return_value = sections

    assert await archive.list_sections() == sections


async def test_recent_delegates(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
) -> None:
    store, _, _ = deps
    items = [
        RecentItem(
            id=uuid4(),
            title="t",
            section="s",
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
    ]
    store.recent.return_value = items

    assert await archive.recent(section="s", limit=3) == items
    store.recent.assert_awaited_once_with("s", 3)


async def test_health_returns_status(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
) -> None:
    store, _, _ = deps
    store.health.return_value = (True, 7)

    status = await archive.health()

    assert isinstance(status, HealthStatus)
    assert status.qdrant == "ok"
    assert status.collection_exists is True
    assert status.memory_count == 7
    assert status.model == "test-model"
    assert status.model_loaded is True


async def test_health_handles_qdrant_failure(
    archive: Archive,
    deps: tuple[AsyncMock, MagicMock, MagicMock],
) -> None:
    store, _, _ = deps
    store.health.side_effect = ConnectionError("nope")

    status = await archive.health()

    assert status.qdrant.startswith("error:")
    assert status.collection_exists is False
    assert status.memory_count == 0
