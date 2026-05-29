"""Rebuild Qdrant collection from `archive/raw/*.md`.

Use cases:
- Phase 1 → Phase 2 schema migration (dense-only → dense+sparse).
- Disaster recovery when Qdrant data is lost (raw markdown is the source of truth).

Usage:
    poetry run python scripts/reindex.py
"""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime
from pathlib import Path
from uuid import UUID

# Make `noteboker` importable without an installed package.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import frontmatter  # noqa: E402

from noteboker.config import settings  # noqa: E402
from noteboker.logging_setup import configure_logging  # noqa: E402
from noteboker.models import Attachment, Memory  # noqa: E402
from noteboker.services.embedder import Embedder  # noqa: E402
from noteboker.services.storage import VectorStore  # noqa: E402


def _extract_summary(body: str) -> str:
    lines = body.splitlines()
    summary_lines: list[str] = []
    in_summary = False
    for line in lines:
        stripped = line.strip()
        if stripped == "## Summary":
            in_summary = True
            continue
        if in_summary and stripped.startswith("## "):
            break
        if in_summary:
            summary_lines.append(line)
    return "\n".join(summary_lines).strip()


async def main() -> int:
    configure_logging()

    raw_dir = Path(settings.raw_store_dir).resolve()
    files = sorted(raw_dir.glob("*.md"))
    if not files:
        print(f"No raw files in {raw_dir} — nothing to reindex.", file=sys.stderr)
        return 0

    print(f"Reindexing {len(files)} file(s) from {raw_dir}", file=sys.stderr)

    store = VectorStore(settings.qdrant_url, settings.qdrant_collection)
    embedder = Embedder(
        settings.embedding_model,
        device=settings.embedding_device,
        batch_size=settings.embedding_batch_size,
    )
    await store.ensure_collection()

    for path in files:
        post = frontmatter.load(path)
        summary = _extract_summary(post.content)
        updated_at_str = post.get("updated_at")
        memory = Memory(
            id=UUID(str(post["id"])),
            section=str(post["section"]),
            title=str(post["title"]),
            summary=summary,
            tags=list(post.get("tags") or []),
            raw_path=str(path.resolve()),
            attachments=[Attachment(**a) for a in (post.get("attachments") or [])],
            created_at=datetime.fromisoformat(str(post["created_at"])),
            updated_at=(
                datetime.fromisoformat(str(updated_at_str))
                if updated_at_str
                else None
            ),
        )
        embeddings = embedder.encode_one(summary)
        await store.upsert(memory, embeddings)
        print(
            f"  [{memory.section}] {memory.title}  ({path.name})",
            file=sys.stderr,
        )

    print("Done.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
