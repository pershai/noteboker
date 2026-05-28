from __future__ import annotations

from typing import Awaitable, Callable
from uuid import UUID

from fastapi import APIRouter, FastAPI, HTTPException, Query
from pydantic import BaseModel

from noteboker.models import AttachmentInput
from noteboker.services.archive import Archive


ArchiveGetter = Callable[[], Awaitable[Archive]]


class SearchRequest(BaseModel):
    query: str
    section: str | None = None
    tags: list[str] | None = None
    top_k: int = 10


class CreateMemoryRequest(BaseModel):
    section: str
    title: str
    summary: str
    raw: str | None = None
    tags: list[str] | None = None
    attachments: list[AttachmentInput] | None = None


class UpdateMemoryRequest(BaseModel):
    title: str | None = None
    tags: list[str] | None = None


class AddAttachmentsRequest(BaseModel):
    attachments: list[AttachmentInput]


class ReplaceSummaryRequest(BaseModel):
    summary: str


def register_api_routes(app: FastAPI, get_archive: ArchiveGetter) -> None:
    router = APIRouter(prefix="/api")

    @router.get("/health")
    async def health() -> dict:
        archive = await get_archive()
        return (await archive.health()).model_dump()

    @router.get("/sections")
    async def sections() -> list[dict]:
        archive = await get_archive()
        return [s.model_dump() for s in await archive.list_sections()]

    @router.get("/memories/recent")
    async def recent(
        section: str | None = Query(default=None),
        limit: int = Query(default=20, ge=1, le=200),
    ) -> list[dict]:
        archive = await get_archive()
        items = await archive.recent(section, limit)
        return [i.model_dump(mode="json") for i in items]

    @router.post("/memories/search")
    async def search(req: SearchRequest) -> list[dict]:
        archive = await get_archive()
        hits = await archive.search(req.query, req.section, req.tags, req.top_k)
        return [h.model_dump(mode="json") for h in hits]

    @router.get("/memories/{memory_id}")
    async def get_memory(memory_id: UUID) -> dict:
        archive = await get_archive()
        result = await archive.get(memory_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Memory not found")
        return result

    @router.post("/memories", status_code=201)
    async def create_memory(req: CreateMemoryRequest) -> dict:
        archive = await get_archive()
        result = await archive.save(
            req.section,
            req.title,
            req.summary,
            req.raw,
            req.tags,
            req.attachments,
        )
        return result.model_dump(mode="json")

    @router.patch("/memories/{memory_id}")
    async def update_memory(memory_id: UUID, req: UpdateMemoryRequest) -> dict:
        archive = await get_archive()
        memory = await archive.update(memory_id, title=req.title, tags=req.tags)
        if memory is None:
            raise HTTPException(status_code=404, detail="Memory not found")
        return memory.model_dump(mode="json")

    @router.post("/memories/{memory_id}/attachments")
    async def add_attachments(
        memory_id: UUID,
        req: AddAttachmentsRequest,
    ) -> dict:
        archive = await get_archive()
        try:
            memory = await archive.add_attachments(memory_id, req.attachments)
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e
        if memory is None:
            raise HTTPException(status_code=404, detail="Memory not found")
        return memory.model_dump(mode="json")

    @router.delete("/memories/{memory_id}", status_code=204)
    async def delete_memory(memory_id: UUID) -> None:
        archive = await get_archive()
        deleted = await archive.delete(memory_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Memory not found")

    @router.put("/memories/{memory_id}/summary")
    async def replace_summary(
        memory_id: UUID, req: ReplaceSummaryRequest
    ) -> dict:
        archive = await get_archive()
        memory = await archive.replace_summary(memory_id, req.summary)
        if memory is None:
            raise HTTPException(status_code=404, detail="Memory not found")
        return memory.model_dump(mode="json")

    @router.delete(
        "/memories/{memory_id}/attachments/{filename}", status_code=204
    )
    async def remove_attachment(memory_id: UUID, filename: str) -> None:
        archive = await get_archive()
        memory = await archive.remove_attachment(memory_id, filename)
        if memory is None:
            raise HTTPException(
                status_code=404,
                detail="Memory or attachment not found",
            )

    app.include_router(router)
