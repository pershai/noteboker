from __future__ import annotations

import base64
import shutil
from pathlib import Path

import frontmatter

from noteboker.models import Attachment, AttachmentInput, Memory


class RawStore:
    def __init__(self, root: Path, attachments_root: Path | None = None) -> None:
        self._root = Path(root).resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        self._attachments_root = (
            Path(attachments_root).resolve()
            if attachments_root is not None
            else self._root.parent / "attachments"
        )
        self._attachments_root.mkdir(parents=True, exist_ok=True)

    def write(self, memory: Memory, raw: str | None) -> str:
        path = self._raw_path_for(memory)
        body = f"## Summary\n\n{memory.summary}\n"
        if raw:
            body += f"\n## Raw discussion\n\n{raw}\n"

        post = frontmatter.Post(
            body,
            id=str(memory.id),
            section=memory.section,
            title=memory.title,
            tags=memory.tags,
            created_at=memory.created_at.isoformat(),
            updated_at=(
                memory.updated_at.isoformat() if memory.updated_at else None
            ),
            attachments=[a.model_dump() for a in memory.attachments],
        )
        path.write_text(frontmatter.dumps(post), encoding="utf-8")
        return str(path)

    def read(self, raw_path: str) -> str:
        return Path(raw_path).read_text(encoding="utf-8")

    def update_frontmatter(self, memory: Memory) -> None:
        """Rewrite the raw .md preserving its body, replacing only frontmatter."""
        path = Path(memory.raw_path)
        if not path.exists():
            return
        existing = frontmatter.load(path)
        existing["id"] = str(memory.id)
        existing["section"] = memory.section
        existing["title"] = memory.title
        existing["tags"] = memory.tags
        existing["created_at"] = memory.created_at.isoformat()
        existing["updated_at"] = (
            memory.updated_at.isoformat() if memory.updated_at else None
        )
        existing["attachments"] = [a.model_dump() for a in memory.attachments]
        path.write_text(frontmatter.dumps(existing), encoding="utf-8")

    def rewrite_summary(self, memory: Memory) -> None:
        """Replace the ## Summary section in the raw .md, keep ## Raw discussion."""
        path = Path(memory.raw_path)
        if not path.exists():
            return
        existing = frontmatter.load(path)
        body = existing.content
        parts = body.split("## Raw discussion", 1)
        raw_tail = ("## Raw discussion" + parts[1]) if len(parts) > 1 else None

        new_body = f"## Summary\n\n{memory.summary}\n"
        if raw_tail:
            new_body += f"\n{raw_tail}"

        existing.content = new_body
        existing["title"] = memory.title
        existing["tags"] = memory.tags
        existing["updated_at"] = (
            memory.updated_at.isoformat() if memory.updated_at else None
        )
        existing["attachments"] = [a.model_dump() for a in memory.attachments]
        path.write_text(frontmatter.dumps(existing), encoding="utf-8")

    def remove_attachment_file(self, memory: Memory, filename: str) -> bool:
        target = self._attachments_dir_for(memory) / filename
        if not target.exists():
            return False
        target.unlink()
        return True

    def write_attachments(
        self,
        memory: Memory,
        attachments: list[AttachmentInput],
    ) -> list[Attachment]:
        if not attachments:
            return []

        seen: set[str] = set()
        result: list[Attachment] = []
        subdir = self._attachments_dir_for(memory)
        subdir.mkdir(parents=True, exist_ok=True)

        for att in attachments:
            filename = Path(att.filename).name  # strip any path traversal
            if not filename or filename in (".", ".."):
                raise ValueError(f"Invalid attachment filename: {att.filename!r}")
            if filename in seen:
                raise ValueError(f"Duplicate attachment filename: {filename!r}")
            seen.add(filename)

            try:
                data = base64.b64decode(att.content_b64, validate=True)
            except ValueError as e:
                raise ValueError(
                    f"Invalid base64 content for attachment {filename!r}: {e}"
                ) from e

            target = subdir / filename
            target.write_bytes(data)

            result.append(
                Attachment(
                    filename=filename,
                    size_bytes=len(data),
                    relative_path=f"{subdir.name}/{filename}",
                )
            )

        return result

    def delete_attachments(self, memory: Memory) -> None:
        subdir = self._attachments_dir_for(memory)
        if subdir.exists():
            shutil.rmtree(subdir, ignore_errors=True)

    def attachment_absolute_path(self, attachment: Attachment) -> Path:
        return self._attachments_root / attachment.relative_path

    def _raw_path_for(self, memory: Memory) -> Path:
        return self._root / f"{self._stem_for(memory)}.md"

    def _attachments_dir_for(self, memory: Memory) -> Path:
        return self._attachments_root / self._stem_for(memory)

    def _stem_for(self, memory: Memory) -> str:
        date = memory.created_at.strftime("%Y-%m-%d")
        short = str(memory.id)[:8]
        return f"{date}-{short}"
