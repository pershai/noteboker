# noteboker

Local MCP server that turns Claude Code into a personal RAG knowledge base over your own conversations. You name a section (e.g. `lenses`, `cars`, `books`); the assistant summarises the discussion and stores it; later searches retrieve the relevant prior context.

- **Single-user, local-only.** No cloud, no auth.
- **Three interfaces:**
  - **Claude Code in VS Code** (MCP HTTP) — primary, agent talks to 11 tools
  - **Web UI** at `http://localhost:8765/` — browse, search, edit, delete, manual save with attachments
  - **`scripts/call.py`** — CLI for quick poking from the shell
- **Content:** multilingual (RU/EN/etc.) via `intfloat/multilingual-e5-large` embeddings.
- **Source of truth:** markdown files in `archive/raw/`. Qdrant is a derived index that can be rebuilt at any time.

## Stack

| Layer | Choice |
|---|---|
| Language | Python 3.11+ |
| MCP framework | `mcp` (FastMCP), streamable-http transport |
| Vector DB | Qdrant (Docker), hybrid search (dense + sparse, RRF fusion) |
| Dense embeddings | `intfloat/multilingual-e5-large` via [`fastembed`](https://github.com/qdrant/fastembed) (ONNX runtime, **no torch**) |
| Sparse embeddings | `Qdrant/bm25` via `fastembed` |
| Deployment | `docker compose` — Qdrant + noteboker on a shared compose network |
| Raw storage | Markdown files with YAML frontmatter |
| Web UI | React 19 + TypeScript + Vite + PrimeReact + TanStack Query + React Router |
| REST API | FastAPI (mounted alongside MCP on port 8765) |

## How it works

```mermaid
flowchart LR
    user(("You"))

    claude["Claude Code in VS Code<br/>(MCP HTTP)"]
    ui["Web UI<br/>http://localhost:8765/"]
    cli["scripts/call.py<br/>(shell)"]

    user -->|"talk naturally"| claude
    user -->|"browse / edit"| ui
    user -->|"poke / debug"| cli

    subgraph container["noteboker container :8765"]
        direction TB
        arch["Archive service<br/>save · search · update · delete"]
        emb["fastembed<br/>e5-large + bm25"]
        arch <-->|encode_one / encode_query| emb
    end

    claude -->|11 MCP tools| arch
    ui -->|REST /api/*| arch
    cli -->|MCP| arch

    arch <-->|named vectors<br/>+ payload + filters| qdrant[("Qdrant<br/>vector index")]
    arch ==>|"writes .md<br/>(source of truth)"| raw[("archive/raw/")]
    arch -->|"binary files"| att[("archive/attachments/<br/>per-memory folders")]

    raw -.->|"disaster recovery<br/>scripts/reindex.py"| qdrant
```

**What lives where:**

- **`archive/raw/*.md`** — source of truth. One file per memory, with YAML frontmatter (id, section, title, tags, attachments) and a body containing `## Summary` and optional `## Raw discussion`. Visible from your IDE, grep-able, git-friendly.
- **Qdrant** — derived vector index. Lost? Run `scripts/reindex.py` and it rebuilds from the markdown files.
- **`archive/attachments/<memory-folder>/`** — binary files (PDFs, scans, images). Linked to a memory via filename; not indexed.
- **fastembed cache** (Docker volume) — ONNX model weights, downloaded once on first use.

**What each interface gives you:**

| Interface | Best for | Read | Edit | Create with attachments |
|---|---|---|---|---|
| Claude in VS Code (MCP) | conversational save/recall; cross-record Q&A («projects with AWS») | ✓ all tools | ✓ all fields | ✓ rich, with attachments |
| Web UI | browsing, manual inline edit, deletion, drag-drop attachment upload | ✓ search + filter | ✓ title / tags / summary inline | ✓ `/new` form, multi-file |
| `scripts/call.py` | one-off debug from shell, scripting | ✓ all read tools | ✓ light edits | awkward (base64 on shell line) |

**Typical flow:**

1. You discuss something with Claude. At a natural stopping point: *"save this to `infra`, tags noteboker, mcp."*
2. Claude condenses the conversation into a structured summary → calls `archive_save`.
3. The summary is embedded into a 1024-dim dense vector + a sparse vector (BM25 tokens). Both go into Qdrant under the memory's UUID.
4. The full markdown (summary + raw transcript + frontmatter) lands in `archive/raw/<date>-<id>.md`. Attachments, if any, in `archive/attachments/<date>-<id>/`.
5. Weeks later: *"what did we decide about MCP transport?"* → Claude calls `archive_search`, hybrid retrieval (RRF fusion) returns top hits → Claude reads `archive_get`(s) → answers.
6. Want to tweak something? Web UI inline edit or *"rename `<id>` to ..., add tag `wip`"* — Claude updates payload and frontmatter.

## Requirements

- Docker (Desktop on Windows/macOS, engine on Linux)
- ~1.5 GB free disk: image ~400 MB + model cache ~1 GB (e5-large + bm25 tokenizer) + Qdrant data

Local development without Docker also works — see [Local dev (stdio)](#local-dev-stdio).

## Setup (Docker — recommended)

```bash
docker compose up -d --build
```

First build takes ~2 minutes (image bakes `fastembed` + `qdrant-client` + `mcp` + friends — no torch). After that:

- Qdrant listens on `localhost:6333`.
- noteboker MCP server listens on `localhost:8765/mcp`.
- The repo's `.mcp.json` already points there — no path edits needed.

The embedding model is **not** baked into the image. It downloads to a named Docker volume (`fastembed_cache`) on first save call — see [Embedding model cache](#embedding-model-cache) below.

## Wire to Claude Code

The repo ships with `.mcp.json`:

```json
{
  "mcpServers": {
    "noteboker": {
      "type": "http",
      "url": "http://localhost:8765/mcp"
    }
  }
}
```

URL form — no absolute paths, safe to commit, works from any clone location. Restart Claude Code / Reload Window after `docker compose up -d`. Claude Code will prompt to allow the new MCP server on first launch. Type `/mcp` to confirm `noteboker` is connected and shows 11 tools.

### Other MCP hosts (Antigravity, Gemini, etc.)

If your MCP host is **Antigravity** (Gemini's product) and it's not picking up the noteboker server from its global config at `~/.gemini/antigravity/mcp_config.json` — drop a project-level `.mcp.json` into the workspace root and reload. Antigravity reads project-local config in addition to the global one, and the local file overrides / supplements it. The format differs slightly from Claude Code:

```json
{
  "mcpServers": {
    "noteboker": {
      "serverUrl": "http://localhost:8765/mcp"
    }
  }
}
```

Key differences: Antigravity uses `serverUrl` (not `url`), and there's no `type` field. Other MCP-supporting clients have their own dialects — when in doubt, check the host's own example for an HTTP MCP server and replace the URL.

In general, if a host ignores the global config, the **workspace-root `.mcp.json` is a reliable fallback** because almost every MCP client auto-discovers it from the active workspace.

## Web UI

Open `http://localhost:8765/` in a browser. Same port as MCP; same container. Built-in pages:

- **Library** (`/`) — sidebar with sections (counts), search bar (query + comma-separated tags), recent / hit list. Click any entry → detail page.
- **Memory detail** (`/m/:id`) — full record with markdown-rendered Summary, raw transcript (collapsible), attachments (download / delete per file). All fields editable inline:
  - Click **title** to rename
  - `edit tags` chip to retag
  - `edit` on Summary panel → textarea → **Save (re-embed)** triggers vector recomputation
  - Drop files into the attachment uploader to append
  - 🗑 **Delete** in header removes everything (vector, raw .md, attachments folder)
- **Compose** (`/new`) — form with section autocomplete (from existing), title, summary, optional raw, tags, drag-drop file inputs. Submit → POST → redirects to detail page.

Anything done through the UI hits the same `Archive` service as MCP — the storage layer doesn't know which interface called.

For hot-reload frontend development without rebuilding the image:

```bash
cd frontend
npm install
npm run dev    # Vite on http://localhost:5173, proxies /api /mcp /attachments to :8765
```

## Usage (talk to Claude, not to the tools)

Don't call MCP tools by hand. Just speak naturally:

| You say | Claude calls |
|---|---|
| "save this discussion to section `lenses`, tags: Canon, 85mm" | `archive_list_sections` → `archive_save` |
| "what did we decide about a portrait lens?" | `archive_search` → `archive_get` |
| "tell me about projects where I had to work with AWS" | `archive_search` → review hits → synthesize answer |
| "show recent entries in `lenses`" | `archive_recent(section="lenses")` |
| "delete entry `<id>`" | `archive_delete(id)` |
| "rename `<id>` to 'Better title' and retag" | `archive_update(id, title=..., tags=...)` |
| "update the Acme project — here's the new state" | `archive_search` → `archive_replace_summary` (re-embed) |
| "attach this PDF to `<id>`" | `archive_add_attachments` |
| "remove old-spec.pdf from `<id>`" | `archive_remove_attachment` |
| "is noteboker healthy?" | `archive_health()` |
| "what sections do I have?" | `archive_list_sections()` |

Before saving, Claude condenses the conversation into a structured summary (key points / decisions / open questions). The disk keeps **both** the summary (what gets embedded and searched) and the full raw transcript (`archive/raw/<date>-<short-id>.md`).

## MCP tools (11)

**Read:**

| Tool | Purpose |
|---|---|
| `archive_search(query, section?, tags?, top_k=5)` | Hybrid (dense + sparse) semantic search across all stored summaries. |
| `archive_get(id)` | Retrieve full memory by UUID, including the raw transcript and attachments. |
| `archive_list_sections()` | List all sections with memory counts (useful before save to avoid typo dupes). |
| `archive_recent(section?, limit=10)` | Newest memories, optionally filtered by section. |
| `archive_health()` | Qdrant connectivity, collection state, embedding model load status. |

**Write:**

| Tool | Purpose |
|---|---|
| `archive_save(section, title, summary, raw?, tags?, attachments?)` | Create a new memory. `summary` is embedded; `raw` and `attachments` are stored on disk only. |
| `archive_update(id, title?, tags?)` | Partial update of lightweight metadata. No re-embed. |
| `archive_replace_summary(id, summary)` | Replace summary **and re-embed** (~300 ms on CPU). Use when understanding evolves. |
| `archive_add_attachments(id, attachments)` | Append files. Filenames must be unique within the memory. |
| `archive_remove_attachment(id, filename)` | Delete one attachment by filename. |
| `archive_delete(id)` | Remove vector point + raw markdown file + attachments folder. |

## Attachments

Memories can carry binary files alongside the text summary — useful for books (PDF), photos, scans, etc.

- Files are passed in `archive_save` as base64 (no host path needed; works in Docker mode).
- Stored per-memory in `archive/attachments/<date>-<short-id>/`.
- Recorded in the markdown frontmatter so `scripts/reindex.py` can rebuild Qdrant from disk without losing them.
- **Not indexed.** Search remains over `summary` only; attachments are just blobs. Full-content search (PDF text extraction, chunking) is a separate feature; not implemented.
- `archive_search` and `archive_recent` return `attachment_count` so Claude knows an entry has files.
- `archive_get` returns the attachment list with `filename`, `size_bytes`, and `relative_path` (relative to `attachments_dir`).
- `archive_delete` removes the per-memory subfolder.

Typical usage from Claude Code:

> *"Save this book to `books`: title 'Atomic Habits', summary about building habits one percent better daily, tags productivity, self-help, and attach the PDF I have open."*

Claude (this assistant) base64-encodes the file via your local context and calls:

```python
archive_save(
    section="books",
    title="Atomic Habits — James Clear",
    summary="...",
    tags=["productivity", "self-help"],
    attachments=[{"filename": "atomic-habits.pdf", "content_b64": "<...>"}],
)
```

## Calling from the console (debugging)

You normally interact with noteboker via Claude Code. For debugging / poking, two paths:

### Qdrant directly (HTTP)

Qdrant exposes a plain JSON REST API on `localhost:6333` — easy with `curl`:

```bash
# health
curl http://localhost:6333/healthz

# list collections
curl http://localhost:6333/collections

# inspect the noteboker collection
curl http://localhost:6333/collections/memories | jq

# count points
curl http://localhost:6333/collections/memories/points/count -X POST \
  -H "Content-Type: application/json" -d '{"exact": true}'

# scroll first 5 points (peek at payloads)
curl http://localhost:6333/collections/memories/points/scroll -X POST \
  -H "Content-Type: application/json" \
  -d '{"limit": 5, "with_payload": true, "with_vector": false}' | jq
```

### MCP tools (via `scripts/call.py`)

Streamable-http MCP needs an `initialize` handshake + session-id header, so pure curl is awkward. The repo ships a tiny CLI wrapper: `scripts/call.py`.

```bash
# read
.venv/Scripts/python scripts/call.py archive_health
.venv/Scripts/python scripts/call.py archive_list_sections
.venv/Scripts/python scripts/call.py archive_recent '{"limit": 3}'
.venv/Scripts/python scripts/call.py archive_search '{"query": "AWS lambda", "top_k": 5}'
.venv/Scripts/python scripts/call.py archive_get '{"id": "<uuid>"}'

# write
.venv/Scripts/python scripts/call.py archive_update '{"id": "<uuid>", "tags": ["wip"]}'
.venv/Scripts/python scripts/call.py archive_replace_summary '{"id": "<uuid>", "summary": "new text"}'
.venv/Scripts/python scripts/call.py archive_remove_attachment '{"id": "<uuid>", "filename": "old.pdf"}'
.venv/Scripts/python scripts/call.py archive_delete '{"id": "<uuid>"}'

# list tool names
.venv/Scripts/python scripts/call.py list_tools
```

`archive_save` and `archive_add_attachments` are technically callable via CLI but get awkward fast because of base64-encoded `content_b64` on one shell line. For real saves with attachments use Claude in VS Code or the `/new` page in the Web UI.

On Linux/macOS replace `.venv/Scripts/` with `.venv/bin/`. The endpoint defaults to `http://localhost:8765/mcp`; override with `MCP_URL=...`.

### REST API (used by the Web UI)

All on port 8765, JSON in/out. Useful for one-off curl scripts or any non-Claude/non-shell client.

| Endpoint | Method | Body / params |
|---|---|---|
| `/api/health` | GET | — |
| `/api/sections` | GET | — |
| `/api/memories/recent?section=&limit=` | GET | — |
| `/api/memories/search` | POST | `{query, section?, tags?, top_k}` |
| `/api/memories/{id}` | GET | — |
| `/api/memories` | POST | `{section, title, summary, raw?, tags?, attachments?}` |
| `/api/memories/{id}` | PATCH | `{title?, tags?}` |
| `/api/memories/{id}/summary` | PUT | `{summary}` (re-embed) |
| `/api/memories/{id}/attachments` | POST | `{attachments: [{filename, content_b64}]}` |
| `/api/memories/{id}/attachments/{filename}` | DELETE | — |
| `/api/memories/{id}` | DELETE | — |

### Inside the container

```bash
# tail logs (uvicorn + structlog)
docker compose logs -f noteboker

# poke around inside
docker compose exec noteboker python -c "from noteboker.config import settings; print(settings.model_dump_json(indent=2))"

# manually trigger reindex
docker compose exec noteboker python scripts/reindex.py
```

## Data layout

```
./archive/raw/                     # markdown files — source of truth (bind-mounted into noteboker container)
  2026-05-27-b28dbdb1.md           # frontmatter (id, section, title, tags, created_at)
                                   # + ## Summary  (the embedded text)
                                   # + ## Raw discussion  (full transcript, if provided)

./archive/attachments/             # binary attachments — also bind-mounted to the host
  2026-05-27-b28dbdb1/             # per-memory folder
    book.pdf
    cover.jpg

Docker volumes:
  qdrant_data                      # vector index — derived, can be rebuilt from raw
  fastembed_cache                  # ONNX model cache (e5-large + bm25 tokenizer, ~1 GB)
```

Why split: `archive/raw/` lives in the repo so you can browse, grep, and back it up with your normal tools; vector & model caches stay in Docker volumes (fast, cross-platform, no Windows-path issues).

## Embedding model cache

The dense model (`intfloat/multilingual-e5-large`, ~1 GB) and the sparse model (`Qdrant/bm25`, tiny) are downloaded from Hugging Face on the first `archive_save` or `archive_search` call. They're stored in the `fastembed_cache` named volume.

- **First save (cold)**: ~1–3 minutes — downloads the ONNX model from HF plus ~5–15 s to load weights into memory.
- **First save after `docker compose restart`**: ~10–15 s — model is on disk but needs to be loaded into the process.
- **Subsequent saves / searches**: ~100–300 ms on CPU.

The models stay in memory while the container is alive. To force a re-download (e.g. corrupted file):

```bash
docker compose down
docker volume rm noteboker_fastembed_cache
docker compose up -d
```

To use a different embedding model, set `EMBEDDING_MODEL` (and optionally `EMBEDDING_SPARSE_MODEL`) in `.env`, then `docker compose up -d` again — the new model downloads on first use. Supported dense models: see `TextEmbedding.list_supported_models()` in fastembed; supported sparse: `SparseTextEmbedding.list_supported_models()`.

## Configuration

Copy `.env.example` to `.env` and edit as needed. Compose reads it automatically.

| Variable | Default | Notes |
|---|---|---|
| `APP_ENV` | `development` (local) / `production` (compose) | `production` switches structlog to JSON renderer |
| `LOG_LEVEL` | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR` |
| `QDRANT_URL` | `http://localhost:6333` (local) / `http://qdrant:6333` (compose) | |
| `QDRANT_COLLECTION` | `memories` | |
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-large` | dense model — any model in `fastembed.TextEmbedding` |
| `EMBEDDING_SPARSE_MODEL` | `Qdrant/bm25` | sparse model — any in `fastembed.SparseTextEmbedding` |
| `EMBEDDING_DEVICE` | `cpu` | set to `cuda` if you wire GPU into the container |
| `EMBEDDING_BATCH_SIZE` | `8` | |
| `RAW_STORE_DIR` | `./archive/raw` (local) / `/app/archive/raw` (compose) | |
| `ATTACHMENTS_DIR` | `./archive/attachments` (local) / `/app/archive/attachments` (compose) | bind-mounted to the host |
| `MCP_TRANSPORT` | `stdio` (local) / `streamable-http` (compose) | |
| `MCP_HOST` | `127.0.0.1` (local) / `0.0.0.0` (compose) | |
| `MCP_PORT` | `8765` | |
| `FASTEMBED_CACHE_PATH` | `~/.cache/fastembed` (local) / `/cache/fastembed` (compose) | where ONNX models are cached |

## Local dev (stdio)

For development, offline use, or running without Docker for the MCP server itself (you still need Qdrant — easiest via `docker compose up -d qdrant`):

```bash
# create venv
python -m venv .venv
.venv/Scripts/pip install -r requirements-dev.txt    # Windows
# .venv/bin/pip install -r requirements-dev.txt      # Linux/macOS

# qdrant only (skip the noteboker service)
docker compose up -d qdrant

# run the server in stdio mode (set MCP_TRANSPORT=stdio in .env first)
.venv/Scripts/python -m noteboker
```

In stdio mode `.mcp.json` must point at the venv Python with absolute paths (see git history for an example). Tests don't depend on transport at all and always run via the in-process Archive.

## Tests

```bash
# everything (needs Docker — uses a Qdrant testcontainer)
.venv/Scripts/pytest

# unit only (fast, no Docker)
.venv/Scripts/pytest tests/unit --no-cov

# integration only
.venv/Scripts/pytest -m integration

# skip integration entirely
.venv/Scripts/pytest -m "not integration"
```

Coverage gates business logic (`services/*.py`, `models.py`) at ≥80%; infrastructure glue (`mcp_server.py`, `config.py`, `logging_setup.py`) is excluded from coverage on purpose.

## Disaster recovery

If the Qdrant volume is lost (or the embedding model was changed and you want to re-embed everything), rebuild the index from the markdown files:

```bash
# from inside the noteboker container
docker compose exec noteboker python scripts/reindex.py

# or from the host (needs local venv)
.venv/Scripts/python scripts/reindex.py
```

The script walks `archive/raw/*.md`, re-embeds each summary, and upserts into Qdrant.

## Notes & caveats

- **First save in a fresh container is slow** because of the model download (~1–3 min) and load (~5–15 s). Subsequent operations are fast (<300 ms). See [Embedding model cache](#embedding-model-cache).
- **e5-large requires prefix conventions** — `passage: ` for documents, `query: ` for queries. `fastembed` adds them automatically via separate `embed` and `query_embed` methods; the `Embedder` class wraps both as `encode_one` (document-side) and `encode_query` (query-side).
- **The MCP server never auto-saves.** Memories are only created when you explicitly ask Claude to save. The archive fills up consciously.
- **`archive/raw/*.md` is gitignored** by default (personal content); the directory itself stays via `.gitkeep`. Remove the line from `.gitignore` if you want git as the backup.
- **No multi-user support.** This is a personal tool. Don't expose port 8765 outside `localhost`.
- **Qdrant client vs server minor version drift** logs a warning at startup. Harmless — bump the Qdrant image in `docker-compose.yml` to silence it.
- **RRF score is rank-based**, not cosine. The top hit always reports `score: 1.0`; the number is a relative rank, not a similarity. If you need true cosine semantics, switch `Fusion.RRF` → `Fusion.DBSF` in `services/storage.py`.
- **`section` and `created_at` are immutable.** The update API only touches `title`, `tags`, `summary` and attachments. To change section, recreate the memory.
- **`archive_replace_summary` loses the old vector** (it's an in-place upsert with the same id). Use `archive_save` instead if you want to keep an audit trail of summary changes.
- **Web UI ≠ Q&A.** The search bar returns a hit list with snippets; cross-record synthesis ("tell me about projects with AWS") is something only Claude in VS Code does today, via MCP.

## Project layout

```
noteboker/
├── Dockerfile                       # multi-stage: node (frontend build) → python (~420 MB, no torch)
├── docker-compose.yml               # qdrant + noteboker
├── requirements.txt                 # prod deps (fastapi + uvicorn + mcp + qdrant + fastembed + …)
├── requirements-dev.txt             # + pytest, mypy, ruff, testcontainers
├── pyproject.toml                   # tool configs only (black, ruff, mypy, pytest, coverage)
├── .mcp.json                        # URL form, committed, machine-agnostic
├── .env.example
├── src/noteboker/
│   ├── mcp_server.py                # FastMCP + FastAPI compositor (stdio | streamable-http)
│   ├── web.py                       # REST routes for the UI
│   ├── config.py
│   ├── models.py
│   ├── logging_setup.py             # structlog → stderr, UTF-8 forced
│   └── services/
│       ├── archive.py               # orchestration: save/update/replace_summary/recent/get/delete/health
│       ├── embedder.py              # fastembed: e5-large dense + bm25 sparse, lazy load
│       ├── storage.py               # Qdrant: named vectors, RRF, payload filters, set_payload
│       └── raw_store.py             # markdown frontmatter + attachment I/O
├── frontend/                        # React 19 + TS + Vite + PrimeReact UI
│   ├── package.json
│   ├── vite.config.ts               # dev proxy to :8765 for /api /mcp /attachments
│   └── src/{api,components,layouts,pages}/
├── archive/raw/                     # personal notes (gitignored)
├── archive/attachments/             # per-memory binary files (gitignored)
├── scripts/
│   ├── reindex.py                   # rebuild Qdrant from raw/
│   └── call.py                      # CLI wrapper for MCP tool calls
└── tests/
    ├── unit/                        # mocked Archive/Embedder, no Docker
    └── integration/                 # real Qdrant via testcontainers
```
