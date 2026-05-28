from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import UUID

from mcp.server.fastmcp import FastMCP

from noteboker.config import settings
from noteboker.logging_setup import configure_logging
from noteboker.models import AttachmentInput
from noteboker.services.archive import Archive
from noteboker.services.embedder import Embedder
from noteboker.services.raw_store import RawStore
from noteboker.services.storage import VectorStore

configure_logging()

_archive: Archive | None = None
_init_lock = asyncio.Lock()


async def _get_archive() -> Archive:
    global _archive
    async with _init_lock:
        if _archive is None:
            store = VectorStore(settings.qdrant_url, settings.qdrant_collection)
            embedder = Embedder(
                settings.embedding_model,
                device=settings.embedding_device,
                batch_size=settings.embedding_batch_size,
                sparse_model_name=settings.embedding_sparse_model,
            )
            raw = RawStore(settings.raw_store_dir, settings.attachments_dir)
            archive = Archive(store, embedder, raw)
            await archive.initialise()
            _archive = archive
    return _archive


mcp = FastMCP(
    "noteboker",
    host=settings.mcp_host,
    port=settings.mcp_port,
)


@mcp.tool()
async def archive_save(
    section: str,
    title: str,
    summary: str,
    raw: str | None = None,
    tags: list[str] | None = None,
    attachments: list[AttachmentInput] | None = None,
) -> dict[str, Any]:
    """Save a memory to the personal archive.

    Call `archive_list_sections` first to avoid creating typo-duplicate sections.

    Args:
        section: section name, free-form (e.g. "объективы", "машины").
        title: short human-readable title.
        summary: structured summary — this is what gets embedded and searched.
                 Keep it dense with key facts, decisions, and open questions.
        raw: optional full transcript / raw notes; stored on disk, not embedded.
        tags: optional tags for later filtering.
        attachments: optional binary files associated with this memory.
                     Each item: {"filename": "book.pdf", "content_b64": "<base64>"}.
                     Files are stored under archive/attachments/<memory-folder>/.
                     Not embedded — search remains over `summary` only.
    """
    archive = await _get_archive()
    result = await archive.save(section, title, summary, raw, tags, attachments)
    return result.model_dump(mode="json")


@mcp.tool()
async def archive_search(
    query: str,
    section: str | None = None,
    tags: list[str] | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Search the archive via hybrid (dense + sparse) semantic similarity.

    Multilingual; works across RU/EN and any other language e5-large supports.

    Args:
        query: natural-language query.
        section: optional section filter; omit to search across all sections.
        tags: optional tag filter; all listed tags must be present.
        top_k: maximum number of hits (default 5).
    """
    archive = await _get_archive()
    hits = await archive.search(query, section, tags, top_k)
    return [h.model_dump(mode="json") for h in hits]


@mcp.tool()
async def archive_get(id: str) -> dict[str, Any] | None:
    """Retrieve full memory by id, including raw transcript content.

    Args:
        id: memory UUID as returned by `archive_save` / `archive_search`.
    """
    archive = await _get_archive()
    return await archive.get(UUID(id))


@mcp.tool()
async def archive_list_sections() -> list[dict[str, Any]]:
    """List all known sections with memory counts.

    Always call this before `archive_save` to check existing section names
    and avoid typo-duplicates (e.g. "объктивы" vs "объективы").
    """
    archive = await _get_archive()
    sections = await archive.list_sections()
    return [s.model_dump() for s in sections]


@mcp.tool()
async def archive_recent(
    section: str | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """List most recently added memories, newest first.

    Args:
        section: optional section filter.
        limit: maximum number of items (default 10).
    """
    archive = await _get_archive()
    items = await archive.recent(section, limit)
    return [i.model_dump(mode="json") for i in items]


@mcp.tool()
async def archive_delete(id: str) -> dict[str, bool]:
    """Delete a memory by id. Removes vector point, raw file, and attachment dir.

    Args:
        id: memory UUID.
    """
    archive = await _get_archive()
    deleted = await archive.delete(UUID(id))
    return {"deleted": deleted}


@mcp.tool()
async def archive_health() -> dict[str, Any]:
    """Check Qdrant connectivity, collection state, and embedding model status."""
    archive = await _get_archive()
    status = await archive.health()
    return status.model_dump()


@mcp.tool()
async def archive_update(
    id: str,
    title: str | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any] | None:
    """Partial update of a memory's lightweight metadata. Cheap (no re-embed).

    Use for: renaming, retagging. Only the provided fields are changed.

    Args:
        id: memory UUID.
        title: new title (optional).
        tags: new full tag list (optional, replaces existing).
    """
    archive = await _get_archive()
    memory = await archive.update(UUID(id), title=title, tags=tags)
    return memory.model_dump(mode="json") if memory else None


@mcp.tool()
async def archive_replace_summary(id: str, summary: str) -> dict[str, Any] | None:
    """Replace a memory's summary AND re-embed it. Heavier (~300 ms/record on CPU).

    Use for: updating the canonical understanding of a topic when it evolves
    (e.g. "the project decision changed", "I learned something new").

    Args:
        id: memory UUID.
        summary: new summary text (the embedded representation is recomputed).
    """
    archive = await _get_archive()
    memory = await archive.replace_summary(UUID(id), summary)
    return memory.model_dump(mode="json") if memory else None


@mcp.tool()
async def archive_add_attachments(
    id: str,
    attachments: list[AttachmentInput],
) -> dict[str, Any] | None:
    """Append binary files to an existing memory.

    Filenames must be unique within the memory; duplicates are rejected.

    Args:
        id: memory UUID.
        attachments: list of {"filename": "...", "content_b64": "..."}.
    """
    archive = await _get_archive()
    memory = await archive.add_attachments(UUID(id), attachments)
    return memory.model_dump(mode="json") if memory else None


@mcp.tool()
async def archive_remove_attachment(
    id: str,
    filename: str,
) -> dict[str, Any] | None:
    """Remove a single attachment file from a memory by its filename.

    Returns the updated memory, or null if memory/attachment not found.

    Args:
        id: memory UUID.
        filename: bare filename (e.g. "book.pdf"); path components are stripped.
    """
    archive = await _get_archive()
    memory = await archive.remove_attachment(UUID(id), filename)
    return memory.model_dump(mode="json") if memory else None


def _build_http_app() -> Any:
    """Compose FastAPI app: REST + MCP + static attachments + SPA."""
    from fastapi import FastAPI
    from fastapi.staticfiles import StaticFiles

    from noteboker.web import register_api_routes

    @asynccontextmanager
    async def lifespan(_: Any):
        async with mcp.session_manager.run():
            yield

    app = FastAPI(title="noteboker", lifespan=lifespan)

    register_api_routes(app, _get_archive)

    # MCP — merge FastMCP's routes (which have absolute path /mcp) into our router
    # so they don't go through Mount's prefix-stripping (which broke POST /mcp).
    mcp_inner = mcp.streamable_http_app()
    for route in mcp_inner.routes:
        app.router.routes.append(route)

    # Attachments — read-only static, served for the SPA download links
    attachments_path = Path(settings.attachments_dir)
    attachments_path.mkdir(parents=True, exist_ok=True)
    app.mount(
        "/attachments",
        StaticFiles(directory=str(attachments_path)),
        name="attachments",
    )

    # SPA — last, catch-all. If the bundle isn't present (dev without build), skip.
    spa_dir = Path("/app/frontend")
    if spa_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(spa_dir), html=True), name="spa")

    return app


def main() -> None:
    transport = settings.mcp_transport
    if transport == "stdio":
        mcp.run()
    elif transport == "streamable-http":
        import uvicorn

        uvicorn.run(
            _build_http_app(),
            host=settings.mcp_host,
            port=settings.mcp_port,
            log_config=None,
        )
    else:
        raise ValueError(f"Unsupported MCP_TRANSPORT: {transport!r}")


if __name__ == "__main__":
    main()
