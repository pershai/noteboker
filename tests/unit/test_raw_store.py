import base64
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from noteboker.models import AttachmentInput, Memory
from noteboker.services.raw_store import RawStore


def _make_memory(**overrides: object) -> Memory:
    defaults: dict[str, object] = dict(
        id=uuid4(),
        section="объективы",
        title="Test memory",
        summary="Краткое саммари обсуждения",
        tags=["lens"],
        raw_path="",
        created_at=datetime(2026, 5, 27, 14, 30, tzinfo=timezone.utc),
    )
    defaults.update(overrides)
    return Memory(**defaults)  # type: ignore[arg-type]


def test_write_includes_summary_and_raw(tmp_path: Path) -> None:
    store = RawStore(tmp_path / "raw")
    memory = _make_memory()

    raw_path = store.write(memory, raw="Полный диалог о выборе объектива.")

    assert Path(raw_path).exists()
    content = store.read(raw_path)
    assert "Краткое саммари" in content
    assert "Полный диалог" in content
    assert str(memory.id) in content
    assert "section: " in content


def test_write_without_raw_omits_section(tmp_path: Path) -> None:
    store = RawStore(tmp_path / "raw")
    memory = _make_memory(summary="summary only")

    raw_path = store.write(memory, raw=None)

    content = store.read(raw_path)
    assert "summary only" in content
    assert "Raw discussion" not in content


def test_path_includes_date_and_short_id(tmp_path: Path) -> None:
    store = RawStore(tmp_path / "raw")
    memory = _make_memory()

    raw_path = store.write(memory, raw=None)

    filename = Path(raw_path).name
    assert filename.startswith("2026-05-27-")
    assert filename.endswith(".md")
    assert str(memory.id)[:8] in filename


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def test_write_attachments_creates_files(tmp_path: Path) -> None:
    store = RawStore(tmp_path / "raw", tmp_path / "att")
    memory = _make_memory()

    result = store.write_attachments(
        memory,
        [
            AttachmentInput(filename="book.pdf", content_b64=_b64(b"PDFDATA")),
            AttachmentInput(filename="cover.jpg", content_b64=_b64(b"\xff\xd8\xff")),
        ],
    )

    assert len(result) == 2
    assert result[0].filename == "book.pdf"
    assert result[0].size_bytes == 7
    assert result[1].filename == "cover.jpg"
    assert result[1].size_bytes == 3

    short = str(memory.id)[:8]
    subdir = tmp_path / "att" / f"2026-05-27-{short}"
    assert (subdir / "book.pdf").read_bytes() == b"PDFDATA"
    assert (subdir / "cover.jpg").read_bytes() == b"\xff\xd8\xff"


def test_write_attachments_empty_returns_empty(tmp_path: Path) -> None:
    store = RawStore(tmp_path / "raw", tmp_path / "att")
    memory = _make_memory()

    result = store.write_attachments(memory, [])

    assert result == []


def test_write_attachments_strips_path_traversal(tmp_path: Path) -> None:
    store = RawStore(tmp_path / "raw", tmp_path / "att")
    memory = _make_memory()

    result = store.write_attachments(
        memory,
        [AttachmentInput(filename="../../evil.txt", content_b64=_b64(b"x"))],
    )

    assert result[0].filename == "evil.txt"
    subdir = tmp_path / "att" / f"2026-05-27-{str(memory.id)[:8]}"
    assert (subdir / "evil.txt").exists()
    # No file was written outside the subdir.
    assert not (tmp_path / "evil.txt").exists()


def test_write_attachments_rejects_duplicate_filenames(tmp_path: Path) -> None:
    store = RawStore(tmp_path / "raw", tmp_path / "att")
    memory = _make_memory()

    with pytest.raises(ValueError, match="Duplicate"):
        store.write_attachments(
            memory,
            [
                AttachmentInput(filename="a.txt", content_b64=_b64(b"1")),
                AttachmentInput(filename="a.txt", content_b64=_b64(b"2")),
            ],
        )


def test_write_attachments_rejects_invalid_base64(tmp_path: Path) -> None:
    store = RawStore(tmp_path / "raw", tmp_path / "att")
    memory = _make_memory()

    with pytest.raises(ValueError, match="Invalid base64"):
        store.write_attachments(
            memory,
            [AttachmentInput(filename="x.bin", content_b64="not-valid-base64!!!")],
        )


def test_delete_attachments_removes_subdir(tmp_path: Path) -> None:
    store = RawStore(tmp_path / "raw", tmp_path / "att")
    memory = _make_memory()
    store.write_attachments(
        memory, [AttachmentInput(filename="x.bin", content_b64=_b64(b"data"))]
    )

    subdir = tmp_path / "att" / f"2026-05-27-{str(memory.id)[:8]}"
    assert subdir.exists()

    store.delete_attachments(memory)
    assert not subdir.exists()


def test_delete_attachments_tolerates_missing(tmp_path: Path) -> None:
    store = RawStore(tmp_path / "raw", tmp_path / "att")
    memory = _make_memory()
    store.delete_attachments(memory)  # no exception


def test_write_records_attachments_in_frontmatter(tmp_path: Path) -> None:
    store = RawStore(tmp_path / "raw", tmp_path / "att")
    memory = _make_memory()
    memory.attachments = store.write_attachments(
        memory, [AttachmentInput(filename="book.pdf", content_b64=_b64(b"PDF"))]
    )

    raw_path = store.write(memory, raw=None)

    content = store.read(raw_path)
    assert "attachments:" in content
    assert "filename: book.pdf" in content
    assert "size_bytes: 3" in content
