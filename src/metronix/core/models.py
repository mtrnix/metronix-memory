"""Pure data models — no ORM, no Pydantic models, no business logic.

These dataclasses define the shapes that flow between layers.
Every layer speaks the same language.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4


class SourceRole(StrEnum):
    """Role of a document source in the knowledge system."""

    KNOWLEDGE_BASE = "knowledge_base"
    TASK_TRACKER = "task_tracker"
    COMMUNICATION = "communication"
    USER_UPLOAD = "user_upload"


class ChunkType(StrEnum):
    """Chunk role within a document (OpenMemory root-child pattern)."""

    ROOT = "root"
    CHILD = "child"
    STANDALONE = "standalone"


class Role(StrEnum):
    """Authorization roles — ordered by privilege."""

    VIEWER = "viewer"
    EDITOR = "editor"
    ADMIN = "admin"


class ConnectionStatus(StrEnum):
    """Lifecycle of a data-source connection."""

    ACTIVE = "active"
    SYNCING = "syncing"
    ERROR = "error"
    DISABLED = "disabled"


class LifecycleStatus(StrEnum):
    """Lifecycle status shared by MemoryRecord (agent memory) and RawDocument (KB).

    Promoted from ``MemoryStatus`` in Phase B (PROJ-313). Both dataclasses
    carry the same seven states; an alias ``MemoryStatus`` is kept for Phase A
    call sites and enterprise plugin imports.
    """

    CANDIDATE = "candidate"
    ACTIVE = "active"
    STALE = "stale"
    SUPERSEDED = "superseded"
    ARCHIVED = "archived"
    CONFLICTED = "conflicted"
    REVIEW_NEEDED = "review_needed"


# Backward compatibility — existing imports ``from metronix.core.models import
# MemoryStatus`` keep working. Do NOT remove; used by Phase A call sites and
# the enterprise plugin.
MemoryStatus = LifecycleStatus


# Statuses that mark a source as "expired" for display purposes (MTRNIX-181).
# CANDIDATE/CONFLICTED/REVIEW_NEEDED are workflow states for agent memory, not
# a freshness judgment on KB content, so they are deliberately excluded here.
_EXPIRED_STATUSES = frozenset(
    {LifecycleStatus.STALE, LifecycleStatus.SUPERSEDED, LifecycleStatus.ARCHIVED}
)


def is_expired_status(status: LifecycleStatus | str | None) -> bool:
    """Return True if ``status`` marks a source as expired (stale/superseded/archived).

    A missing or unrecognized status is ALWAYS treated as not expired — chunks
    written before the freshness pipeline (MTRNIX-313) existed, or by sources
    the pipeline doesn't cover, carry no ``status`` field at all and must
    default to "active", never to a false-positive expired badge.
    """
    if not status:
        return False
    try:
        return LifecycleStatus(status) in _EXPIRED_STATUSES
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# Documents & chunks
# ---------------------------------------------------------------------------


@dataclass
class RawDocument:
    """A raw document persisted in PostgreSQL as source of truth."""

    id: str = field(default_factory=lambda: uuid4().hex)
    workspace_id: str = ""
    connector_type: str = ""
    connection_id: str | None = None
    source_id: str = ""
    title: str = ""
    content: str = ""
    url: str = ""
    author: str = ""
    content_hash: str = ""
    metadata: dict = field(default_factory=dict)
    source_role: str = "knowledge_base"
    qdrant_synced: bool = False
    graph_synced: bool = False
    fetched_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # --- Freshness lifecycle (PROJ-313, Phase B) ---
    # Defaults mirror Alembic 018's server-side defaults so pre-migration rows
    # "look active" with a neutral freshness score and zero evidence.
    status: LifecycleStatus = LifecycleStatus.ACTIVE
    freshness_score: float = 0.5
    superseded_by: str | None = None
    valid_until: datetime | None = None
    evidence_count: int = 0
    verification_state: str | None = None
    last_freshness_run_at: datetime | None = None


@dataclass
class Document:
    """A document fetched from a connector, before chunking."""

    id: str = field(default_factory=lambda: uuid4().hex)
    workspace_id: str = ""
    source_type: str = ""  # e.g. "confluence", "jira", "github"
    source_id: str = ""  # connector-specific unique ID
    title: str = ""
    content: str = ""
    url: str = ""
    author: str = ""
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)
    source_role: str = ""  # e.g. "knowledge_base", "task_tracker", "communication", "user_upload"
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class Chunk:
    """A piece of a document ready for embedding + vector storage."""

    id: str = field(default_factory=lambda: uuid4().hex)
    document_id: str = ""
    workspace_id: str = ""
    chunk_type: ChunkType = ChunkType.STANDALONE
    parent_id: str | None = None  # points to ROOT chunk if this is CHILD
    content: str = ""
    token_count: int = 0
    simhash: int = 0
    embedding: list[float] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass
class DocumentVersion:
    """Represents a specific version of a document for temporal tracking."""

    id: str = field(default_factory=lambda: uuid4().hex)
    document_id: str = ""
    version_number: int = 1
    content: str = ""
    content_hash: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    changed_fields: dict[str, list[str]] = field(default_factory=dict)
    sync_source: str = "manual"


# ---------------------------------------------------------------------------
# Messaging
# ---------------------------------------------------------------------------


@dataclass
class IncomingMessage:
    """A message received from a channel (Telegram, Slack, etc.)."""

    channel: str = ""  # "telegram", "slack"
    channel_user_id: str = ""  # platform-specific user ID
    workspace_id: str = ""
    text: str = ""
    thread_id: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass
class OutgoingMessage:
    """A response to be sent back through a channel."""

    text: str = ""
    channel: str = ""
    channel_user_id: str = ""
    thread_id: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Skills & connections
# ---------------------------------------------------------------------------


@dataclass
class Skill:
    """A skill definition stored in PostgreSQL.

    Skills are Markdown documents that teach the LLM how to use a tool.
    Builtins ship as .md files and get loaded on first migration.
    """

    id: str = field(default_factory=lambda: uuid4().hex)
    name: str = ""
    description: str = ""
    content: str = ""  # full Markdown body
    tags: list[str] = field(default_factory=list)
    triggers: list[str] = field(default_factory=list)
    enabled: bool = True
    builtin: bool = False
    workspace_id: str | None = None  # None = global


@dataclass
class Connection:
    """A configured data-source connection for a workspace."""

    id: str = field(default_factory=lambda: uuid4().hex)
    workspace_id: str = ""
    connector_type: str = ""  # "confluence", "jira", etc.
    name: str = ""  # User-friendly label
    config_encrypted: bytes = b""  # Fernet-encrypted JSON
    status: ConnectionStatus = ConnectionStatus.ACTIVE
    enabled: bool = True
    error_message: str | None = None
    last_synced_at: datetime | None = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime | None = None


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------


@dataclass
class FileRecord:
    """Metadata for an uploaded file stored on disk."""

    id: str = field(default_factory=lambda: uuid4().hex)
    workspace_id: str = ""
    filename: str = ""
    content_type: str = ""
    size_bytes: int = 0
    sha256: str = ""
    storage_path: str = ""
    uploaded_at: datetime = field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


@dataclass
class User:
    """An internal user, mapped from platform identities."""

    id: str = field(default_factory=lambda: uuid4().hex)
    username: str = ""
    email: str = ""
    role: Role = Role.VIEWER
    workspace_ids: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class Workspace:
    """An isolated tenant — separate Qdrant collection, separate data."""

    id: str = field(default_factory=lambda: uuid4().hex)
    name: str = ""
    slug: str = ""
    created_at: datetime = field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# Sync & observability
# ---------------------------------------------------------------------------


@dataclass
class SyncResult:
    """Outcome of a connector sync run."""

    connector_type: str = ""
    workspace_id: str = ""
    documents_fetched: int = 0
    documents_new: int = 0
    documents_updated: int = 0
    documents_skipped: int = 0
    errors: list[str] = field(default_factory=list)
    duration_ms: float = 0.0
    graph_failed_source_ids: list[str] = field(default_factory=list)


@dataclass
class QueryStep:
    """A single step in a 7-step query trace (for benchmarker API)."""

    name: str = ""
    duration_ms: float = 0.0
    metadata: dict[str, str | int | float] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Agent Memory (WS1)
# ---------------------------------------------------------------------------


class MemoryScope(StrEnum):
    """Scope of an agent memory record.

    Controls storage tier (PG+Qdrant+Neo4j vs Redis) and lifetime.
    """

    GLOBAL = "global"
    PER_AGENT = "per_agent"
    SESSION = "session"


class MemoryKind(StrEnum):
    """Semantic category of a memory record (Memory Quality Layer, D-017).

    - fact: ordinary memory, participates in retrieval scoring and decay.
    - preference: always-on in agent context, injected without retrieval.
    - pinned: manually pinned by user/admin, same always-on behaviour as preference.
    """

    FACT = "fact"
    PREFERENCE = "preference"
    PINNED = "pinned"


# ``MemoryStatus`` used to live here — it is now an alias of ``LifecycleStatus``
# defined above. Kept importable via the alias so Phase A call sites and the
# enterprise plugin work unchanged.


@dataclass
class MemoryRecord:
    """Transport shape for a single agent memory record.

    Persistence layers decide which fields they store:
    - PostgreSQL persists the full record (source of truth).
    - Qdrant stores ``content`` + embedding + filter payload (workspace_id,
      agent_id, scope, tags).
    - Neo4j stores references and relationships but not the ``content`` blob.
    - Redis stores the full JSON with a TTL for session-scoped records.
    """

    id: str = field(default_factory=lambda: uuid4().hex)
    workspace_id: str = ""
    agent_id: str = ""
    scope: MemoryScope = MemoryScope.PER_AGENT
    kind: MemoryKind = MemoryKind.FACT
    source_type: str = ""
    content: str = ""
    tags: list[str] = field(default_factory=list)
    importance_score: float = 0.5
    ttl_expires_at: datetime | None = None
    content_hash: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    session_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    # Freshness lifecycle (PROJ-304).
    # Defaults keep pre-migration behaviour: existing rows look "active" with
    # a neutral freshness score and zero evidence, matching Alembic 016's
    # server-side defaults.
    status: MemoryStatus = MemoryStatus.ACTIVE
    freshness_score: float = 0.5
    superseded_by: str | None = None
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    evidence_count: int = 0
    verification_state: str | None = None
    updated_at: datetime | None = None
    # Health tracking (PROJ-277).
    last_accessed_at: datetime | None = None
    content_simhash: int = 0  # 64-bit SimHash; 0 means "not yet computed"


@dataclass
class MemorySnapshot:
    """Point-in-time JSONL+gzip export of memory records for an agent."""

    id: str = field(default_factory=lambda: uuid4().hex)
    workspace_id: str = ""
    agent_id: str = ""
    label: str = ""
    trigger: str = ""
    record_count: int = 0
    content_hash: str = ""
    size_bytes: int = 0
    storage_path: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class MemorySearchResult:
    """Ranked memory search hit — hybrid dense+sparse+graph scoring.

    ``score`` and ``dense_score`` are relative to one search: ``dense_score`` is
    min-max normalized within the candidate pool, so the best candidate gets 1.0
    even when it is a weak match. ``dense_similarity`` is the cosine similarity
    between the query and the record as Qdrant reported it, so it shows how
    strong the match is. It is ``None`` when Qdrant did not return the record.
    """

    record: MemoryRecord
    score: float = 0.0
    dense_score: float = 0.0
    sparse_score: float = 0.0
    graph_score: float = 0.0
    rank: int = 0
    dense_similarity: float | None = None


class SearchLegStatus(StrEnum):
    OK = "ok"
    FAILED = "failed"
    SKIPPED = "skipped"


class SearchFailureReason(StrEnum):
    TIMEOUT = "timeout"
    BACKEND_ERROR = "backend_error"


class GraphHydrationStatus(StrEnum):
    NOT_ATTEMPTED = "not_attempted"
    OK = "ok"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class SearchLegHealth:
    """Bounded retrieval diagnostics; unknown retryability is None."""

    status: SearchLegStatus
    reason: SearchFailureReason | None
    retryable: bool | None


@dataclass(frozen=True)
class GraphHydrationHealth:
    """Informational per-node counts before filtering and ranking truncation.

    Unavailable includes query-independent graph candidates absent from both
    Qdrant results and the session cache; it does not imply a backend failure.
    """

    status: GraphHydrationStatus
    retrieved: int
    resolved: int
    unavailable: int
    invalid: int


@dataclass(frozen=True)
class GraphSearchLegHealth(SearchLegHealth):
    hydration: GraphHydrationHealth


@dataclass(frozen=True)
class SearchLegsHealth:
    qdrant: SearchLegHealth
    graph: GraphSearchLegHealth
    session: SearchLegHealth


@dataclass(frozen=True)
class MemorySearchOutcome:
    """Ranked records and diagnostics; partial means an attempted leg failed."""

    results: list[MemorySearchResult]
    partial: bool
    legs: SearchLegsHealth


# ---------------------------------------------------------------------------
# Freshness (PROJ-304)
# ---------------------------------------------------------------------------


@dataclass
class ReviewEntry:
    """Human-review item surfaced by the freshness pipeline.

    Reasons (string-typed to keep schema open): "possible_duplicate",
    "possible_contradiction", "low_confidence_decision".
    """

    id: str = field(default_factory=lambda: uuid4().hex)
    workspace_id: str = ""
    target_id: str = ""
    target_kind: str = "memory_record"
    # --- Backward compatibility (PROJ-313) ---
    # Phase A called this ``record_id``. New code should use ``target_id``.
    # ``record_id`` remains a settable alias during the deprecation window;
    # ``__post_init__`` mirrors the two fields.
    record_id: str = ""
    reason: str = ""
    related_record_id: str | None = None
    content: str = ""
    confidence: float = 0.0
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if self.target_id and not self.record_id:
            self.record_id = self.target_id
        elif self.record_id and not self.target_id:
            self.target_id = self.record_id


@dataclass
class MachineEvent:
    """Append-only audit log entry emitted by freshness workers."""

    id: str = field(default_factory=lambda: uuid4().hex)
    workspace_id: str = ""
    event_type: str = ""
    actor: str = "freshness_worker"
    target_kind: str = "memory_record"
    target_id: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class AssembledContext:
    """Result of AgentContextAssembler.assemble() — structured system prompt.

    Sections in order: <constitution> (reserved-empty), <preferences>,
    <relevant_memories>, <relevant_knowledge>. Empty sections are omitted from
    ``system_prompt`` but kept in ``sections`` (as "") for additive tool-result
    enrichment without rebuilding the whole prompt (PROJ-372).
    """

    system_prompt: str
    preferences_count: int = 0
    memories_count: int = 0
    knowledge_count: int = 0
    tokens_budget: dict[str, int] = field(default_factory=dict)
    sections: dict[str, str] = field(default_factory=dict)
    degraded_sections: list[str] = field(default_factory=list)
    per_stage_ms: dict[str, int] = field(default_factory=dict)
    correlation_id: str = ""


@dataclass
class FreshnessJob:
    """Unit of work enqueued by writers, consumed by the freshness worker."""

    workspace_id: str = ""
    event_type: str = ""
    target_kind: str = "memory_record"
    target_id: str = ""
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class FreshnessDecision:
    """Outcome of a DecisionEngine invocation for a single record."""

    action: str = "tag"
    confidence: float = 0.0
    tags: list[str] = field(default_factory=list)
    entities: list[str] = field(default_factory=list)
    rationale: str = ""
