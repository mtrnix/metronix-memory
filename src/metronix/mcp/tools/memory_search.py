"""MCP tool: metronix_memory_search — hybrid agent memory search."""

from __future__ import annotations

from typing import Any

import structlog

from metronix.core.utils import is_valid_agent_id
from metronix.mcp.errors import ErrorCode, MCPError, handle_tool_error
from metronix.mcp.server import mcp
from metronix.mcp.tools import _memory_deps
from metronix.mcp.tools._memory_utils import (
    parse_status_filter,
    scope_from_str_optional,
)
from metronix.mcp.tools.models import (
    MemoryRecordDTO,
    MemorySearchToolItem,
    MemorySearchToolResponse,
)
from metronix.memory.search_schema import search_legs_to_dto

logger = structlog.get_logger(__name__)


@mcp.tool(
    description=(
        "Search agent memory via hybrid Qdrant + Neo4j + Redis-session blend.\n\n"
        "**Parameters:**\n"
        "- query: Natural language query (required)\n"
        "- agent_id: Agent identity (required)\n"
        "- workspace_id: Target workspace (optional, uses default)\n"
        "- scope: global | per_agent | session (optional)\n"
        "- tags: Filter by tag list (optional)\n"
        "- session_id: Session id for session-boost leg (optional)\n"
        "- top_k: Results to return (1..50, default 5)\n"
        "- status: Lifecycle statuses to include (list of strings). "
        "Default ``['active']``. Pass ``['all']`` to disable filtering. "
        "Valid values: active, candidate, stale, superseded, archived, "
        "conflicted, review_needed, all.\n\n"
        "**Returns:** Ranked memory records with partial and per-leg health diagnostics."
    ),
)
async def metronix_memory_search(
    query: str,
    agent_id: str,
    workspace_id: str | None = None,
    scope: str | None = None,
    tags: list[str] | None = None,
    session_id: str | None = None,
    top_k: int = 5,
    status: list[str] | None = None,
) -> dict[str, Any]:
    """Hybrid search over agent memory records."""
    try:
        if not query or not query.strip():
            return {
                "error": MCPError(
                    code=ErrorCode.INVALID_PARAMS,
                    message="metronix_memory_search: query is required",
                    hint="Provide a non-empty natural-language query",
                ).to_dict(),
            }
        if not agent_id:
            return {
                "error": MCPError(
                    code=ErrorCode.INVALID_PARAMS,
                    message="metronix_memory_search: agent_id is required",
                    hint="Pass the agent identifier used when storing records",
                ).to_dict(),
            }
        if not is_valid_agent_id(agent_id):
            return {
                "error": MCPError(
                    code=ErrorCode.INVALID_PARAMS,
                    message="metronix_memory_search: agent_id must be 1-64 chars of A-Za-z0-9._-",
                    hint="Use the same id you registered / send as the X-Agent-Id header",
                ).to_dict(),
            }

        try:
            scope_enum = scope_from_str_optional(scope)
        except ValueError as exc:
            return {
                "error": MCPError(
                    code=ErrorCode.INVALID_PARAMS,
                    message=f"metronix_memory_search: {exc}",
                ).to_dict(),
            }

        try:
            status_filter = parse_status_filter(status)
        except ValueError as exc:
            return {
                "error": MCPError(
                    code=ErrorCode.INVALID_PARAMS,
                    message=f"metronix_memory_search: {exc}",
                ).to_dict(),
            }

        from metronix.mcp.config import resolve_workspace_id
        from metronix.mcp.tools._agent_access import require_agent_access

        ws_id = resolve_workspace_id(workspace_id)
        await require_agent_access(ws_id, agent_id, "read")
        top_k = min(max(1, int(top_k)), 50)

        service = await _memory_deps.build_memory_service_for_workspace(ws_id)
        outcome = await service.search_detailed(
            ws_id,
            query,
            agent_id=agent_id,
            scope=scope_enum,
            tags=tags,
            session_id=session_id,
            top_k=top_k,
            status_filter=status_filter,
        )

        items: list[MemorySearchToolItem] = []
        for r in outcome.results:
            rec = r.record
            items.append(
                MemorySearchToolItem(
                    record=MemoryRecordDTO(
                        id=rec.id,
                        workspace_id=rec.workspace_id,
                        agent_id=rec.agent_id,
                        scope=rec.scope.value,
                        source_type=rec.source_type,
                        content=rec.content,
                        tags=list(rec.tags),
                        importance_score=rec.importance_score,
                        ttl_expires_at=rec.ttl_expires_at,
                        content_hash=rec.content_hash,
                        created_at=rec.created_at,
                        session_id=rec.session_id,
                        metadata=dict(rec.metadata),
                        status=rec.status.value,
                        kind=rec.kind.value,
                    ),
                    score=r.score,
                    dense_score=r.dense_score,
                    graph_score=r.graph_score,
                    # ``sparse_score`` is a reserved field on MemorySearchResult
                    # (see ``memory/.claude/CLAUDE.md``). Currently always 0.0
                    # because Qdrant fuses dense+sparse server-side via RRF.
                    # Surfaced here as ``session_boost`` for forward-compat when
                    # a client-side session-boost signal lands.
                    session_boost=r.sparse_score,
                    rank=r.rank,
                    dense_similarity=r.dense_similarity,
                )
            )

        logger.info(
            "metronix_memory_search.done",
            workspace_id=ws_id,
            agent_id=agent_id,
            count=len(items),
        )
        return MemorySearchToolResponse(
            results=items,
            count=len(items),
            partial=outcome.partial,
            legs=search_legs_to_dto(outcome.legs),
        ).model_dump(mode="json")

    except Exception as exc:  # noqa: BLE001 — converted to structured MCPError
        error = handle_tool_error("metronix_memory_search", exc)
        return {"error": error.to_dict()}
