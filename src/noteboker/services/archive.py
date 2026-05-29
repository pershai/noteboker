from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

import structlog

from noteboker.models import (
    AttachmentInput,
    HealthStatus,
    Memory,
    RecentItem,
    SaveResult,
    SearchHit,
    SectionInfo,
)
from noteboker.services.embedder import Embedder
from noteboker.services.raw_store import RawStore
from noteboker.services.storage import VectorStore

logger = structlog.get_logger(__name__)


class Archive:
    def __init__(
        self,
        store: VectorStore,
        embedder: Embedder,
        raw: RawStore,
    ) -> None:
        self._store = store
        self._embedder = embedder
        self._raw = raw

    async def initialise(self) -> None:
        await self._store.ensure_collection()

    def _touch(self, memory: Memory) -> dict[str, str]:
        memory.updated_at = datetime.now(timezone.utc)
        return {"updated_at": memory.updated_at.isoformat()}

    async def save(
        self,
        section: str,
        title: str,
        summary: str,
        raw: str | None = None,
        tags: list[str] | None = None,
        attachments: list[AttachmentInput] | None = None,
    ) -> SaveResult:
        memory = Memory(
            section=section.strip(),
            title=title.strip(),
            summary=summary,
            tags=tags or [],
            raw_path="",
        )

        # Write attachments first so they're listed in the markdown frontmatter.
        memory.attachments = self._raw.write_attachments(memory, attachments or [])
        memory.raw_path = self._raw.write(memory, raw)

        embeddings = self._embedder.encode_one(summary)
        await self._store.upsert(memory, embeddings)

        logger.info(
            "memory_saved",
            id=str(memory.id),
            section=memory.section,
            title=memory.title,
            attachments=len(memory.attachments),
        )
        return SaveResult(
            id=memory.id,
            section=memory.section,
            raw_path=memory.raw_path,
            attachments=memory.attachments,
        )

    async def search(
        self,
        query: str,
        section: str | None = None,
        tags: list[str] | None = None,
        top_k: int = 5,
    ) -> list[SearchHit]:
        embeddings = self._embedder.encode_query(query)
        hits = await self._store.search(embeddings, section, tags, top_k)
        logger.info(
            "memory_search",
            query_len=len(query),
            section=section,
            tags=tags,
            hits=len(hits),
        )
        return hits

    async def get(self, memory_id: UUID) -> dict[str, Any] | None:
        memory = await self._store.get(memory_id)
        if memory is None:
            return None
        raw_text = self._raw.read(memory.raw_path)
        return {
            "id": str(memory.id),
            "section": memory.section,
            "title": memory.title,
            "summary": memory.summary,
            "tags": memory.tags,
            "created_at": memory.created_at.isoformat(),
            "updated_at": (
                memory.updated_at.isoformat() if memory.updated_at else None
            ),
            "raw_path": memory.raw_path,
            "raw_content": raw_text,
            "attachments": [a.model_dump() for a in memory.attachments],
        }

    async def update(
        self,
        memory_id: UUID,
        *,
        title: str | None = None,
        tags: list[str] | None = None,
    ) -> Memory | None:
        memory = await self._store.get(memory_id)
        if memory is None:
            return None

        partial: dict = {}
        if title is not None:
            memory.title = title.strip()
            partial["title"] = memory.title
        if tags is not None:
            memory.tags = tags
            partial["tags"] = memory.tags

        if not partial:
            return memory

        partial.update(self._touch(memory))
        await self._store.update_payload(memory_id, partial)
        self._raw.update_frontmatter(memory)
        logger.info("memory_updated", id=str(memory_id), fields=list(partial))
        return memory

    async def replace_summary(
        self,
        memory_id: UUID,
        summary: str,
    ) -> Memory | None:
        memory = await self._store.get(memory_id)
        if memory is None:
            return None

        memory.summary = summary
        self._touch(memory)
        embeddings = self._embedder.encode_one(summary)
        await self._store.upsert(memory, embeddings)
        self._raw.rewrite_summary(memory)

        logger.info("memory_summary_replaced", id=str(memory_id))
        return memory

    async def remove_attachment(
        self,
        memory_id: UUID,
        filename: str,
    ) -> Memory | None:
        memory = await self._store.get(memory_id)
        if memory is None:
            return None

        clean = Path(filename).name
        before = len(memory.attachments)
        memory.attachments = [a for a in memory.attachments if a.filename != clean]
        if len(memory.attachments) == before:
            return None  # not found

        self._raw.remove_attachment_file(memory, clean)
        partial = {"attachments": [a.model_dump() for a in memory.attachments]}
        partial.update(self._touch(memory))
        await self._store.update_payload(memory_id, partial)
        self._raw.update_frontmatter(memory)
        logger.info(
            "memory_attachment_removed",
            id=str(memory_id),
            filename=clean,
        )
        return memory

    async def add_attachments(
        self,
        memory_id: UUID,
        attachments: list[AttachmentInput],
    ) -> Memory | None:
        if not attachments:
            return await self._store.get(memory_id)

        memory = await self._store.get(memory_id)
        if memory is None:
            return None

        existing_names = {a.filename for a in memory.attachments}
        for att in attachments:
            from pathlib import Path as _P
            if _P(att.filename).name in existing_names:
                raise ValueError(
                    f"Attachment {att.filename!r} already exists for this memory"
                )

        new_attachments = self._raw.write_attachments(memory, attachments)
        memory.attachments = memory.attachments + new_attachments
        partial = {"attachments": [a.model_dump() for a in memory.attachments]}
        partial.update(self._touch(memory))
        await self._store.update_payload(memory_id, partial)
        self._raw.update_frontmatter(memory)
        logger.info(
            "memory_attachments_added",
            id=str(memory_id),
            added=len(new_attachments),
        )
        return memory

    async def list_sections(self) -> list[SectionInfo]:
        return await self._store.list_sections()

    async def recent(
        self,
        section: str | None = None,
        limit: int = 10,
    ) -> list[RecentItem]:
        return await self._store.recent(section, limit)

    async def delete(self, memory_id: UUID) -> bool:
        memory = await self._store.get(memory_id)
        if memory is None:
            return False

        deleted = await self._store.delete(memory_id)
        if deleted:
            if memory.raw_path:
                try:
                    Path(memory.raw_path).unlink(missing_ok=True)
                except OSError as e:
                    logger.warning(
                        "raw_file_delete_failed",
                        path=memory.raw_path,
                        error=str(e),
                    )
            self._raw.delete_attachments(memory)

        logger.info("memory_deleted", id=str(memory_id), deleted=deleted)
        return deleted

    async def health(self) -> HealthStatus:
        try:
            collection_exists, count = await self._store.health()
            qdrant_status = "ok"
        except Exception as e:
            logger.error("health_check_failed", component="qdrant", error=str(e))
            collection_exists, count = False, 0
            qdrant_status = f"error: {e}"

        return HealthStatus(
            qdrant=qdrant_status,
            collection_exists=collection_exists,
            memory_count=count,
            model=self._embedder.model_name,
            model_loaded=self._embedder.is_loaded(),
        )
