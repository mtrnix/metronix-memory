# Metronix MCP API Reference

Complete reference for all MCP tools exposed by Metronix Core.
For integration patterns and routing guidance see [integrations/hermes-agent.md](integrations/hermes-agent.md).

## Quick Start

**Endpoint:** `http://<host>:8000/mcp`  
**Transport:** Streamable HTTP (MCP protocol)  
**Hosted auth:** JWT bearer token (`Authorization: Bearer <jwt>`)

### Finding the MCP URL

After a standard Docker install (`docker-compose.yml`):

| Where you connect from | MCP URL |
|------------------------|---------|
| **Host**  | `http://localhost:8000/mcp` (default) |
| **Another container** on the same Compose network | `http://metronix-core:8000/mcp` |

Both point to the same service: the **`metronix-full-api`** container (`metronix-core` in Compose), port **8000**, path **`/mcp`**.  
`localhost:8000` is that container's API port published to your host. Use the internal hostname only from inside the Docker network.

Related REST/preflight URL (no `/mcp`): `http://localhost:8000` or `http://metronix-core:8000`.

### Agent identity (`X-Agent-Id`)

Pass a stable agent id on every MCP connection via the `X-Agent-Id` header, and use the same
value as `agent_id` in memory tool arguments. Metronix uses it to:

- attribute MCP tool calls and memory operations to the correct agent;
- isolate per-agent memory partitions;
- link an external runtime to an agent record in **Metronix Console** (corporate version).

The id must be **1–64 characters** from `A–Z a–z 0–9 . _ -` (UUIDs and slugs like
`my-agent-001` qualify; spaces and `/` do not). For authenticated MCP requests, an agent-memory
tool returns `INVALID_PARAMS` before authorization or data access when the header is missing,
invalid, or different from the tool's `agent_id` argument.

`X-Agent-Id` does not grant workspace membership or delegation authority. It is request data
used for attribution and memory partitioning; the server derives hosted access from the JWT.
The header-consistency check is not applied when no authenticated principal exists. This does
not bypass authorization: agent-memory handlers still return `AUTH_REQUIRED` without a trusted
principal, including on local or stdio connections.

### Full HTTP Example

```bash
# Call a tool
curl -X POST http://localhost:8000/mcp \
  -H "Authorization: Bearer <jwt>" \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "method": "tools/call",
    "params": {
      "name": "metronix_search_fast",
      "arguments": {
        "query": "What is MTRNIX-303?",
        "workspace_id": "MTRNIX",
        "top_k": 5
      }
    },
    "id": 1
  }'
```

This server answers a `tools/call` like this without a prior `initialize` and without an
`Accept` header. The response is a Server-Sent Events stream: one `event: message` whose
`data:` line carries the JSON-RPC result, so pipe it through `sed -n 's/^data: //p'` before
`jq`. A spec-compliant MCP client should still send `initialize` first and
`Accept: application/json, text/event-stream`. `metronix_search_fast` needs no agent id; the
`metronix_memory_*` tools also require an `X-Agent-Id` header equal to their `agent_id`
argument (see [Agent identity](#agent-identity-x-agent-id)).

### Python MCP Client Example

```python
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

async def main():
    headers = {"Authorization": "Bearer <jwt>"}
    async with streamablehttp_client("http://localhost:8000/mcp", headers=headers) as (r, w, _):
        async with ClientSession(r, w) as session:
            await session.initialize()

            # Fast search
            result = await session.call_tool("metronix_search_fast", {
                "query": "agent memory architecture",
                "workspace_id": "MTRNIX",
                "top_k": 5,
            })
            print(result.content)
```

---

## Authentication

When `AUTH_ENABLED=true`, `/mcp` requires `Authorization: Bearer <jwt>`. The server verifies
the JWT and derives the user, role, and workspace grants from its claims. Absent, invalid, or
expired credentials return **401** with `WWW-Authenticate: Bearer`.

`METRONIX_MCP_API_KEY` is development/bootstrap-only and is not accepted as a hosted-user
credential. It is not a substitute for a user JWT when `AUTH_ENABLED=true`. Auth-disabled local
development and stdio retain their local configuration behavior.

---

## Workspace Isolation

**Every tool accepts `workspace_id`.** In hosted mode, the requested workspace must be listed in
the JWT's workspace grants. An ungranted workspace returns 403 before data access. If omitted,
the server selects a granted workspace; a local auth-disabled or stdio client instead uses its
configured default workspace. Always pass the intended workspace explicitly.

```json
{
  "query": "search query",
  "workspace_id": "MTRNIX"
}
```

Data (documents, memory records, graph entities) is strictly isolated per workspace.

### Agent-memory ownership and delegation

Agent-memory tools are additionally authorized against server-side grants for the exact
`workspace_id` and `agent_id`. The caller-supplied identifiers select a target; they never
confer access. An owner grant permits its agent's read/write operations, an explicit delegated
grant permits only its assigned capability, and a workspace administrator may override either.
An unowned legacy agent is denied to non-administrators. Protected calls are denied before a
memory service or record lookup is performed.

Hosted agent-memory access requires a verified JWT or personal API-key principal. The shared
`METRONIX_MCP_API_KEY` does not authorize agent-memory operations. Audit events retain the
policy decision ID, policy version, and outcome without storing memory content.
A search in workspace A never returns results from workspace B.

---

## Tools Reference

### Knowledge Base

#### `metronix_search_fast`

Low-latency vector search. Returns raw document chunks without LLM synthesis.
**Use this as the default search tool** — fast enough for interactive use.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `query` | string | yes | — | Natural language query or keyword |
| `workspace_id` | string | no | `"default"` | Target workspace |
| `top_k` | integer | no | `10` | Results to return (1–50) |

**Response:**

```json
{
  "results": [
    {
      "doc_label": "jira:MTRNIX-303",
      "title": "[MTRNIX-303] Memory MCP tools",
      "content": "Implement memory_store, memory_search...",
      "source_type": "jira",
      "score": 0.87,
      "url": "https://mtrnix.atlassian.net/browse/MTRNIX-303",
      "date": "2026-04-17"
    }
  ],
  "count": 5,
  "latency_ms": 120
}
```

**Performance:** Target P50 < 800ms. No reranker, HyDE, graph enrichment, or LLM stages.

---

> **Note:** There is no synthesized-answer search tool over MCP. Agents are
> expected to reason over the raw passages returned by `metronix_search_fast`
> themselves. When a fully composed, cited answer is required (e.g. a chat UI),
> use the OAI-compatible `/v1/chat/completions` endpoint, which wraps the full
> hybrid-RAG pipeline. See [`API.md`](API.md).

#### `metronix_get`

Retrieve a specific document by its unique label.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `doc_label` | string | yes | — | Document label (e.g., `jira:MTRNIX-303`, `confluence:12345`) |
| `workspace_id` | string | no | `"default"` | Workspace containing the document |

**Response:**

```json
{
  "doc_label": "jira:MTRNIX-303",
  "title": "[MTRNIX-303] Memory MCP tools",
  "content": "Full document content...",
  "source_type": "jira",
  "timestamp": "2026-04-17",
  "metadata": {}
}
```

**Errors:**

| Code | When |
|------|------|
| `DOCUMENT_NOT_FOUND` | No document with that label in the workspace |
| `INVALID_PARAMS` | Empty `doc_label` |

**Tip:** Get `doc_label` values from `metronix_search_fast` results.

---

#### `metronix_store`

Index a new document into the knowledge base. Runs the full ingestion pipeline
(chunking, embedding, vector storage).

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `content` | string | yes | — | Document content |
| `title` | string | no | `null` | Document title |
| `workspace_id` | string | no | `"default"` | Target workspace |
| `doc_label` | string | no | auto-generated | Unique identifier (`MEM-{hex}` if omitted) |
| `metadata` | object | no | `null` | Additional key-value metadata |

**Response:**

```json
{
  "success": true,
  "doc_label": "MEM-8E6255C7",
  "chunks_stored": 3
}
```

---

### Agent Memory

Agent memory is a separate storage layer from the knowledge base. Memory records are
scoped per agent and support three lifecycle scopes: `global` (shared across agents),
`per_agent` (private to one agent), and `session` (ephemeral, TTL-based).

#### `memory_store`

Persist an agent memory record. Stores across PostgreSQL (source of truth),
Qdrant (vector search), and Neo4j (relationship graph). Deduplicates by content hash.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `content` | string | yes | — | Memory content |
| `agent_id` | string | yes | — | Agent identity |
| `workspace_id` | string | no | `"default"` | Target workspace |
| `scope` | string | no | `"per_agent"` | `global`, `per_agent`, or `session` |
| `tags` | list[string] | no | `[]` | Tag list for filtering |
| `importance_score` | float | no | `0.5` | Importance rating (0.0–1.0) |
| `source_type` | string | no | `""` | Free-form origin label |
| `session_id` | string | no | `null` | **Required** when `scope=session` |

**Response:**

```json
{
  "id": "a441b3ff-1234-5678-9abc-def012345678",
  "content_hash": "e3b0c44298fc1c14...",
  "deduped": false
}
```

`deduped: true` means an existing record with the same content hash was found —
the returned `id` is the existing record's ID.

**Errors:**

| Code | When |
|------|------|
| `INVALID_PARAMS` | Empty content, missing agent_id, invalid scope, missing session_id for session scope |

---

#### `memory_search`

Hybrid search over agent memory. Blends dense vector similarity (Qdrant),
graph relationships (Neo4j), and session recency (Redis).

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `query` | string | yes | — | Natural language query |
| `agent_id` | string | yes | — | Agent identity |
| `workspace_id` | string | no | `"default"` | Target workspace |
| `scope` | string | no | `null` | Filter by scope (`global`, `per_agent`, `session`) |
| `tags` | list[string] | no | `null` | Filter by tags (intersection) |
| `session_id` | string | no | `null` | Session ID for session-boost signal |
| `top_k` | integer | no | `5` | Results to return (1–50) |
| `status` | list[string] | no | `["active"]` | Lifecycle statuses to include. Pass `["all"]` to disable filtering (MTRNIX-314) |

**Valid `status` values:** `active`, `candidate`, `stale`, `superseded`, `archived`,
`conflicted`, `review_needed`, plus the sentinel `all`. Default is `["active"]` — agents
never see ARCHIVED/SUPERSEDED/REVIEW_NEEDED noise unless they opt in.

**Response:**

```json
{
  "results": [
    {
      "record": {
        "id": "a441b3ff-...",
        "workspace_id": "MTRNIX",
        "agent_id": "hermes",
        "scope": "per_agent",
        "source_type": "conversation",
        "content": "User prefers dark mode",
        "tags": [
          "preference"
        ],
        "importance_score": 0.8,
        "ttl_expires_at": null,
        "content_hash": "e3b0c44...",
        "created_at": "2026-04-17T10:00:00+00:00",
        "session_id": null,
        "metadata": {},
        "status": "active"
      },
      "score": 0.75,
      "dense_score": 1.0,
      "graph_score": 0.3,
      "session_boost": 0.0,
      "rank": 1,
      "dense_similarity": 0.82
    }
  ],
  "count": 1,
  "partial": false,
  "legs": {
    "qdrant": {
      "status": "ok",
      "reason": null,
      "retryable": null
    },
    "graph": {
      "status": "ok",
      "reason": null,
      "retryable": null,
      "hydration": {
        "status": "ok",
        "retrieved": 1,
        "resolved": 1,
        "unavailable": 0,
        "invalid": 0
      }
    },
    "session": {
      "status": "skipped",
      "reason": null,
      "retryable": null
    }
  }
}
```

**Search health:** `partial` and `legs` are additive response fields; existing
`results`, `count`, and item fields retain their meaning. Clients that reject
unknown properties must accept these fields. `count` is the number of returned
records, not the number of retrieved candidates.

Always inspect `partial` before treating an empty response as a no-match:

- `partial: false`: all attempted retrieval legs completed. Healthy empty
  results have `count: 0`, even when graph candidates cannot be hydrated.
- `partial: true`: an attempted retrieval leg failed. Useful surviving records
  are still returned. If no records survive,
  the response remains explicitly degraded, including when all legs fail.
- `legs.qdrant`, `legs.graph`, and `legs.session` each report `status`:
  `ok` (including zero hits), `failed`, or `skipped`. Graph retrieval is skipped
  without an agent at the service layer; session retrieval is skipped without a
  session ID or configured cache. Intentional skips do not make results partial.
- `reason` is `timeout` or `backend_error` on failure, otherwise `null`.
  `retryable: true` identifies a timeout; `null` means retryability is unknown,
  not false. Raw exceptions are never included in these diagnostics. Clients
  choose whether to retry or warn. Existing storage-layer retries still apply;
  no additional search-level retry policy is introduced.

`legs.graph.hydration` is informational and does not determine `partial`.
Graph candidates are query-independent: nodes absent from Qdrant results and
the session cache count as `unavailable` even when every backend is healthy.

Hydration is separate from graph retrieval. Its status is
`not_attempted` when graph retrieval failed or was skipped; `ok` when no nodes
were lost (including zero hits); `partial` when some resolved and some were lost;
or `unavailable` when nodes were retrieved but none resolved.

Hydration counts are per graph node, including duplicates, before filters or
`top_k` truncation: `retrieved` counts nodes, `resolved` counts those matched to
Qdrant results or hydrated from the session cache, `unavailable` counts nodes
whose content is missing, and `invalid` counts nodes without a usable ID.
`retrieved = resolved + unavailable + invalid`. All counts are zero for
`not_attempted`. These counts do not claim every resolved node is returned.

For example, with Qdrant unavailable and no session content, Neo4j can retrieve
nodes successfully while none can be hydrated:

```json
{
  "results": [],
  "count": 0,
  "partial": true,
  "legs": {
    "qdrant": {
      "status": "failed",
      "reason": "backend_error",
      "retryable": null
    },
    "graph": {
      "status": "ok",
      "reason": null,
      "retryable": null,
      "hydration": {
        "status": "unavailable",
        "retrieved": 3,
        "resolved": 0,
        "unavailable": 3,
        "invalid": 0
      }
    },
    "session": {
      "status": "skipped",
      "reason": null,
      "retryable": null
    }
  }
}
```

Handled retrieval failures retain the existing HTTP success behavior. Validation,
authorization, and other processing errors retain their error paths. `partial`
describes processing completeness, not relevance or confidence; it can be true
even when Qdrant succeeds but graph-only content is unavailable. This signal does
not restore missing content or change ranking.

**Score composition:** `score = 0.6 * dense_score + 0.3 * graph_score + 0.1 * session_boost`
(weights configurable via `METRONIX_MEMORY_SEARCH_*` env vars).

`dense_score` is min-max normalized within the candidates of one search: the best
candidate gets `1.0` even when it is a weak match. Use `score` and `dense_score` to
order the results of one search, not to compare searches or to decide whether a match
is strong. `graph_score` is the record's `importance_score` when the graph leg returned
the record, otherwise `0.0`; it does not depend on the query.

`dense_similarity` is the cosine similarity between the query and the record before
normalization, so it can tell a strong match from a weak one. It is `null` when the
vector store did not return the record. Typical values depend on the embedding model.

---

#### `memory_delete`

Delete a persistent memory record from all stores (PG + Qdrant + Neo4j).

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `record_id` | string | yes | — | Record ID to delete |
| `agent_id` | string | yes | — | Agent owning the record |
| `workspace_id` | string | no | `"default"` | Target workspace |

**Response:**

```json
{
  "success": true,
  "found": true
}
```

`found: false` means the record was not in the store (already deleted or never existed).

**Note:** Session-scoped records are managed via the session lifecycle, not this tool.

---

#### `memory_batch_store`

Persist multiple memory records in a single call. Sequential processing for
correct deduplication.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `records` | list[object] | yes | — | Array of `{content, tags?}` objects (max 100) |
| `agent_id` | string | yes | — | Agent identity (same for all records) |
| `workspace_id` | string | no | `"default"` | Target workspace |
| `scope` | string | no | `"per_agent"` | Scope for all records |
| `importance_score` | float | no | `0.5` | Importance for all records (0.0–1.0) |
| `source_type` | string | no | `""` | Origin label for all records |
| `session_id` | string | no | `null` | Required when `scope=session` |

**Response:**

```json
{
  "stored": 2,
  "deduped": 0,
  "results": [
    {"id": "abc...", "content_hash": "e3b...", "deduped": false, "error": null},
    {"id": "def...", "content_hash": "f4c...", "deduped": false, "error": null}
  ]
}
```

Individual record failures do not abort the batch — failed records have `error` set
instead of `id`.

---

#### `memory_list`

Enumerate all memory records for an agent with pagination and optional filters.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `agent_id` | string | yes | — | Agent identity |
| `workspace_id` | string | no | `"default"` | Target workspace |
| `scope` | string | no | `null` | Filter by scope |
| `tags` | list[string] | no | `null` | Filter by tags (intersection) |
| `limit` | integer | no | `20` | Results per page (1–100) |
| `offset` | integer | no | `0` | Pagination offset |
| `status` | list[string] | no | `["active"]` | Lifecycle statuses to include. Pass `["all"]` to disable filtering (MTRNIX-314) |

**Valid `status` values:** `active`, `candidate`, `stale`, `superseded`, `archived`,
`conflicted`, `review_needed`, plus the sentinel `all`. Default is `["active"]`.

**Response:**

```json
{
  "records": [
    {
      "id": "abc...",
      "content": "user prefers dark mode",
      "agent_id": "hermes",
      "scope": "per_agent",
      "tags": ["preference"],
      "importance_score": 0.8,
      "content_hash": "e3b...",
      "created_at": "2026-04-17T10:00:00+00:00",
      "status": "active"
    }
  ],
  "count": 1,
  "total": 42,
  "limit": 20,
  "offset": 0
}
```

`total` is the `count_records(status=...)` value scoped to the same filter —
pagination stays honest. `count` is the number of records in this page (may be
less than `total` due to tags post-filter or pagination).

---

#### `memory_update`

Update an existing memory record in place. Preserves Neo4j relationships.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `record_id` | string | yes | — | Record ID to update |
| `agent_id` | string | yes | — | Agent owning the record |
| `workspace_id` | string | no | `"default"` | Target workspace |
| `content` | string | no | `null` | New content (triggers re-embedding) |
| `tags` | list[string] | no | `null` | Replace tags |
| `importance_score` | float | no | `null` | New importance (0.0–1.0) |

All fields except `record_id`, `agent_id`, and `workspace_id` are optional. Only provided
fields are updated. If `content` changes, Qdrant re-embeds; if only
`tags`/`importance_score` change, only the payload is updated (no re-embedding).

**Response:**

```json
{
  "id": "abc-123-def",
  "content_hash": "new-hash...",
  "updated_fields": ["content", "tags"]
}
```

---

#### `memory_review_list`

Paginated enumeration of pending memory review-queue entries
(`target_kind=memory_record`). Rows are produced by the freshness pipeline
(MTRNIX-304/313) when the Reconciler detects possible duplicates/contradictions
or the DecisionEngine falls below the confidence threshold.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `workspace_id` | string | no | `"default"` | Target workspace |
| `agent_id` | string | yes | — | Agent whose reviews to list |
| `reason` | string | no | `null` | Filter: `possible_duplicate` / `possible_contradiction` / `low_confidence_decision` |
| `record_id` | string | no | `null` | Filter to review entries for a specific memory record |
| `limit` | integer | no | `20` | Page size (1–100) |
| `offset` | integer | no | `0` | Pagination offset |

**Response:**

```json
{
  "entries": [
    {
      "id": "review_abc...",
      "workspace_id": "MTRNIX",
      "target_id": "mem_def...",
      "target_kind": "memory_record",
      "reason": "possible_duplicate",
      "related_record_id": "mem_ghi...",
      "content": "User prefers dark mode",
      "confidence": 0.87,
      "created_at": "2026-04-22T10:15:00+00:00"
    }
  ],
  "count": 1,
  "total": 3,
  "limit": 20,
  "offset": 0
}
```

**Errors:** `WORKSPACE_NOT_FOUND`, `INVALID_PARAMS`, `INTERNAL_ERROR`.

---

#### `memory_review_resolve`

Apply a resolution to a single memory review entry. Soft-transition semantics
only — no hard DELETE at the MCP layer.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `review_id` | string | yes | — | Review entry id |
| `agent_id` | string | yes | — | Agent owning the reviewed record |
| `workspace_id` | string | no | `"default"` | Target workspace |
| `action` | string | yes | — | `keep` / `archive` / `merge_into:<record_id>` / `discard` |
| `notes` | string | no | `null` | Free-form audit note (capped at 1024 chars, stored in MachineEvent) |

**Action semantics:**

| Action | `memory_records.status` | Other PG side-effects |
|--------|------------------------|-----------------------|
| `keep` | `active` | `verification_state="keep_resolved"` |
| `archive` | `archived` | `verification_state="archived_via_review"` |
| `merge_into:<id>` | `superseded` | `superseded_by=<id>`, `verification_state="merged_via_review"` |
| `discard` | `archived` | `verification_state="discarded_via_review"` |

> **Soft delete only.** `discard` does NOT hard-delete the record. The row stays
> in PostgreSQL with `status=archived` so audit history and re-hydration remain
> possible. A hard-delete admin tool is tracked for a future ticket.

> **Content merge is deferred.** `merge_into:<id>` marks the current record as
> SUPERSEDED and sets `superseded_by=<id>`, but does NOT merge content or tags
> between the two records. That is a separate UX problem (queued for future work).

**Side-effects:**

1. Updates `memory_records.status` + `verification_state` (+ `superseded_by`).
2. Deletes the `review_entries` row.
3. Appends a `machine_events` row with `event_type="freshness_review_resolved"`,
   `actor="mcp_caller"`.
4. Best-effort Qdrant payload sync (`status=<new>`).
5. Best-effort `FRESHNESS_REVIEW_RESOLVED` EventBus emit — only fires when the
   MemoryService is constructed with an EventBus (MCP-only callers today have
   none; the MachineEvent row still provides the durable audit trail).

**Response:**

```json
{
  "success": true,
  "review_id": "review_abc...",
  "target_id": "mem_def...",
  "action": "keep",
  "old_status": "review_needed",
  "new_status": "active",
  "superseded_by": null,
  "machine_event_id": "evt_xyz..."
}
```

**Errors:**

| Code | Cause |
|------|-------|
| `DOCUMENT_NOT_FOUND` | Review entry missing (or resolved by a concurrent caller — idempotent second call lands here) or target record missing. |
| `INVALID_PARAMS` | Unknown action, malformed `merge_into:` payload, or `merge_into:<id>` target not in workspace. |
| `INTERNAL_ERROR` | Everything else. |

---

### Default `status_filter` — REST vs MCP

The MCP `memory_search` tool and the REST `POST /api/v1/memory/search` endpoint have
**intentionally different** default `status_filter` behaviours:

| Surface | Default `status_filter` | Rationale |
|---------|------------------------|-----------|
| **MCP** `memory_search` | `["active"]` — only ACTIVE records | Agent-time retrieval: agents should never see ARCHIVED/SUPERSEDED noise unless they explicitly opt in |
| **REST** `POST /api/v1/memory/search` | Exclude `ARCHIVED` + `SUPERSEDED` (everything else passes) | Inspection/admin use: Control Center and tooling should see CANDIDATE, STALE, REVIEW_NEEDED etc. by default |

This is **not a bug** — the two surfaces serve different consumers. To override either default:

- MCP: pass `"status": ["all"]` to disable filtering entirely, or enumerate specific statuses.
- REST: pass `"status_filter": ["active"]` to match the MCP default, or `null` / omit to get the
  REST default (exclude ARCHIVED + SUPERSEDED).

**REST equivalents for review tools:** `GET /api/v1/memory/review` and
`POST /api/v1/memory/review/{id}` are the REST counterparts of `memory_review_list` and
`memory_review_resolve` above — intended for Control Center and other HTTP clients that
cannot call MCP directly. (MTRNIX-324)

---

### System

#### `metronix_status`

Workspace health check and document statistics.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `workspace_id` | string | no | `"default"` | Workspace to check |

**Response:**

```json
{
  "status": "healthy",
  "documents": {"total": 622},
  "last_sync": null,
  "embedding_model": "nomic-embed-text"
}
```

`status` is `"healthy"` when documents exist, `"initializing"` when empty.

---

#### `metronix_sync`

Trigger document sync from registered MCP sources (not Jira/Confluence connectors).

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `source` | string | no | `null` | Specific MCP server name (syncs all if omitted) |
| `workspace_id` | string | no | `"default"` | Target workspace |
| `force_full` | boolean | no | `false` | Force full sync, skip change detection |

**Response:**

```json
{
  "success": true,
  "sources_synced": 0,
  "details": []
}
```

**Note:** This tool syncs external **MCP server** sources (registered in
`.metronix/mcp_servers.json`), not database connectors (Jira, Confluence, etc.).
For connector sync, use the REST API: `POST /api/v1/connections/{id}/sync/`.

---

## Error Handling

All tools return errors in a consistent format:

```json
{
  "error": {
    "code": "DOCUMENT_NOT_FOUND",
    "message": "Document not found: jira:MTRNIX-999",
    "hint": "Check the document label or use search to find documents",
    "details": {}
  }
}
```

### Error Codes

| Code | Description |
|------|-------------|
| `INVALID_PARAMS` | Missing or invalid parameters |
| `DOCUMENT_NOT_FOUND` | Document or record not found |
| `INGESTION_FAILED` | Document ingestion pipeline error |
| `WORKSPACE_NOT_FOUND` | Workspace does not exist |
| `QDRANT_UNAVAILABLE` | Qdrant vector database unreachable |
| `GRAPH_UNAVAILABLE` | Neo4j graph database unreachable |
| `AUTH_REQUIRED` | API key validation failed |
| `RATE_LIMITED` | Request rate limit exceeded |
| `INTERNAL_ERROR` | Unexpected server error (check logs) |

---

## Usage Patterns

### Default Flow: Fast Search

For interactive agent use, `metronix_search_fast` should be the primary tool.
The agent receives raw passages and synthesizes its own answer:

```
Agent query → metronix_search_fast → raw chunks → Agent LLM → answer
```

Latency: **100–600ms**

### Deep Research / Synthesized Answer Flow

A synthesized, cited answer is **not** exposed as an MCP tool — agents reason over
the raw passages from `metronix_search_fast` themselves. When a fully composed
answer is needed (e.g. for a chat UI), call the OAI-compatible
`/v1/chat/completions` endpoint, which wraps the full hybrid-RAG pipeline:

```
Client query → /v1/chat/completions → synthesized answer with citations
```

Latency: **20–60s** (depends on LLM provider). See [`API.md`](API.md).

### Memory Lifecycle

```
1. memory_store(content, agent_id, tags)     → persist a fact/preference
2. memory_search(query, agent_id)            → recall relevant memories
3. memory_delete(record_id)                  → remove outdated memory
```

Deduplication is automatic — storing the same content twice returns the existing
record with `deduped: true`.

### Document Retrieval

When `search_fast` returns a relevant `doc_label`, fetch the full document:

```
1. metronix_search_fast(query)               → results with doc_label
2. metronix_get(doc_label)                    → full document content
```
