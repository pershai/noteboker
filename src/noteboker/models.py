from datetime import datetime, timezone
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Attachment(BaseModel):
    filename: str
    size_bytes: int
    relative_path: str  # relative to the attachments root (e.g. "<date>-<short>/book.pdf")


class AttachmentInput(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_b64: str = Field(min_length=1)


class Memory(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    section: str
    title: str
    summary: str
    tags: list[str] = []
    raw_path: str
    attachments: list[Attachment] = []
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime | None = None


class SaveResult(BaseModel):
    id: UUID
    section: str
    raw_path: str
    attachments: list[Attachment] = []


class SearchHit(BaseModel):
    id: UUID
    title: str
    summary_snippet: str
    score: float
    section: str
    tags: list[str] = []
    attachment_count: int = 0


class SectionInfo(BaseModel):
    name: str
    count: int


class RecentItem(BaseModel):
    id: UUID
    title: str
    section: str
    created_at: datetime
    attachment_count: int = 0


class HealthStatus(BaseModel):
    qdrant: str
    collection_exists: bool
    memory_count: int
    model: str
    model_loaded: bool
