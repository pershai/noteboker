from collections import Counter
from datetime import datetime
from uuid import UUID

from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qm

from noteboker.models import Attachment, Memory, RecentItem, SearchHit, SectionInfo
from noteboker.services.embedder import Embeddings

DENSE = "dense"
SPARSE = "sparse"
DENSE_DIM = 1024  # multilingual-e5-large dense dimension


class VectorStore:
    def __init__(self, url: str, collection: str) -> None:
        self._client = AsyncQdrantClient(url=url)
        self._collection = collection

    async def ensure_collection(self) -> None:
        if await self._client.collection_exists(self._collection):
            return

        await self._client.create_collection(
            collection_name=self._collection,
            vectors_config={
                DENSE: qm.VectorParams(size=DENSE_DIM, distance=qm.Distance.COSINE),
            },
            sparse_vectors_config={
                SPARSE: qm.SparseVectorParams(),
            },
        )

        for field, schema in (
            ("section", qm.PayloadSchemaType.KEYWORD),
            ("tags", qm.PayloadSchemaType.KEYWORD),
            ("created_at", qm.PayloadSchemaType.DATETIME),
        ):
            await self._client.create_payload_index(
                collection_name=self._collection,
                field_name=field,
                field_schema=schema,
            )

    async def upsert(self, memory: Memory, embeddings: Embeddings) -> None:
        point = qm.PointStruct(
            id=str(memory.id),
            vector={
                DENSE: embeddings.dense,
                SPARSE: qm.SparseVector(
                    indices=embeddings.sparse_indices,
                    values=embeddings.sparse_values,
                ),
            },
            payload={
                "section": memory.section,
                "title": memory.title,
                "summary": memory.summary,
                "tags": memory.tags,
                "raw_path": memory.raw_path,
                "attachments": [a.model_dump() for a in memory.attachments],
                "created_at": memory.created_at.isoformat(),
                "updated_at": (
                    memory.updated_at.isoformat() if memory.updated_at else None
                ),
            },
        )
        await self._client.upsert(collection_name=self._collection, points=[point])

    async def search(
        self,
        embeddings: Embeddings,
        section: str | None,
        tags: list[str] | None,
        top_k: int,
    ) -> list[SearchHit]:
        query_filter = _build_filter(section, tags)
        prefetch_limit = max(top_k * 4, 20)

        response = await self._client.query_points(
            collection_name=self._collection,
            prefetch=[
                qm.Prefetch(
                    query=embeddings.dense,
                    using=DENSE,
                    limit=prefetch_limit,
                ),
                qm.Prefetch(
                    query=qm.SparseVector(
                        indices=embeddings.sparse_indices,
                        values=embeddings.sparse_values,
                    ),
                    using=SPARSE,
                    limit=prefetch_limit,
                ),
            ],
            query=qm.FusionQuery(fusion=qm.Fusion.RRF),
            limit=top_k,
            query_filter=query_filter,
            with_payload=True,
        )
        return [
            SearchHit(
                id=UUID(str(p.id)),
                title=p.payload["title"],
                summary_snippet=_snippet(p.payload["summary"]),
                score=p.score,
                section=p.payload["section"],
                tags=p.payload.get("tags", []),
                attachment_count=len(p.payload.get("attachments", []) or []),
            )
            for p in response.points
        ]

    async def get(self, memory_id: UUID) -> Memory | None:
        points = await self._client.retrieve(
            collection_name=self._collection,
            ids=[str(memory_id)],
            with_payload=True,
        )
        if not points:
            return None
        p = points[0].payload
        updated_at_str = p.get("updated_at")
        return Memory(
            id=memory_id,
            section=p["section"],
            title=p["title"],
            summary=p["summary"],
            tags=p.get("tags", []),
            raw_path=p["raw_path"],
            attachments=[
                Attachment(**a) for a in (p.get("attachments") or [])
            ],
            created_at=datetime.fromisoformat(p["created_at"]),
            updated_at=(
                datetime.fromisoformat(updated_at_str) if updated_at_str else None
            ),
        )

    async def list_sections(self) -> list[SectionInfo]:
        counts: Counter[str] = Counter()
        offset = None
        while True:
            points, offset = await self._client.scroll(
                collection_name=self._collection,
                limit=256,
                with_payload=["section"],
                with_vectors=False,
                offset=offset,
            )
            for p in points:
                section = p.payload.get("section")
                if section:
                    counts[section] += 1
            if offset is None:
                break
        return [
            SectionInfo(name=name, count=count) for name, count in counts.most_common()
        ]

    async def recent(
        self,
        section: str | None,
        limit: int,
    ) -> list[RecentItem]:
        scroll_filter = _build_filter(section, tags=None)
        points, _ = await self._client.scroll(
            collection_name=self._collection,
            scroll_filter=scroll_filter,
            order_by=qm.OrderBy(key="created_at", direction=qm.Direction.DESC),
            limit=limit,
            with_payload=True,
            with_vectors=False,
        )
        return [
            RecentItem(
                id=UUID(str(p.id)),
                title=p.payload["title"],
                section=p.payload["section"],
                created_at=datetime.fromisoformat(p.payload["created_at"]),
                attachment_count=len(p.payload.get("attachments", []) or []),
            )
            for p in points
        ]

    async def update_payload(self, memory_id: UUID, partial: dict) -> bool:
        existing = await self._client.retrieve(
            collection_name=self._collection,
            ids=[str(memory_id)],
            with_payload=False,
            with_vectors=False,
        )
        if not existing:
            return False
        await self._client.set_payload(
            collection_name=self._collection,
            payload=partial,
            points=[str(memory_id)],
        )
        return True

    async def delete(self, memory_id: UUID) -> bool:
        existing = await self._client.retrieve(
            collection_name=self._collection,
            ids=[str(memory_id)],
            with_payload=False,
            with_vectors=False,
        )
        if not existing:
            return False
        await self._client.delete(
            collection_name=self._collection,
            points_selector=qm.PointIdsList(points=[str(memory_id)]),
        )
        return True

    async def health(self) -> tuple[bool, int]:
        collections = await self._client.get_collections()
        names = {c.name for c in collections.collections}
        if self._collection not in names:
            return False, 0
        info = await self._client.get_collection(self._collection)
        return True, info.points_count or 0


def _build_filter(
    section: str | None,
    tags: list[str] | None,
) -> qm.Filter | None:
    must: list[qm.FieldCondition] = []
    if section:
        must.append(
            qm.FieldCondition(key="section", match=qm.MatchValue(value=section))
        )
    if tags:
        for tag in tags:
            must.append(
                qm.FieldCondition(key="tags", match=qm.MatchValue(value=tag))
            )
    return qm.Filter(must=must) if must else None


def _snippet(text: str, length: int = 200) -> str:
    if len(text) <= length:
        return text
    return text[:length].rstrip() + "…"
