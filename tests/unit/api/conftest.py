"""Workspace registry fixtures for REST scope validation."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from metronix.workspaces import WorkspaceManager


@pytest.fixture
def workspace_registry(monkeypatch: pytest.MonkeyPatch) -> WorkspaceManager:
    """Use a real registry while isolating its PostgreSQL synchronization."""
    with patch.object(WorkspaceManager, "_sync_workspace_to_postgres"):
        manager = WorkspaceManager(use_persistence=False)
        for workspace_id in ("ws-a", "ws-b", "ws-x", "ws-test"):
            manager.create_workspace(name=workspace_id, workspace_id=workspace_id)
    monkeypatch.setattr("metronix.workspaces.get_workspace_manager", lambda: manager)
    return manager
