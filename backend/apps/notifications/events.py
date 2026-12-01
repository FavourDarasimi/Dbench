from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Any

from .client import get_pusher_client

logger = logging.getLogger(__name__)


class EventType:
    """Standardized event names dispatched via Soketi / Pusher (PRD F14)."""

    QUERY_COMPLETED = "query.completed"
    QUERY_FAILED = "query.failed"
    QUERY_CANCELLED = "query.cancelled"
    CHANGE_REQUEST_SUBMITTED = "change_request.submitted"
    CHANGE_REQUEST_RESOLVED = "change_request.resolved"
    EXPORT_READY = "export.ready"


def get_user_channel(user_id: int | str) -> str:
    """Return the private channel name for a specific user."""
    return f"private-user-{user_id}"


def dispatch_user_event(user_id: int | str, event: str, data: dict[str, Any]) -> bool:
    """Publish an event to a user's private channel.

    Fails gracefully: if Soketi is unreachable or disabled, logs a warning
    and returns False rather than disrupting user workflows.
    """
    client = get_pusher_client()
    if client is None:
        return False

    channel = get_user_channel(user_id)
    payload = dict(data)
    payload.setdefault("timestamp", datetime.now(timezone.utc).isoformat())

    try:
        client.trigger(channel, event, payload)
        return True
    except Exception as exc:
        logger.warning(
            "Failed to dispatch real-time event '%s' to channel '%s': %s",
            event,
            channel,
            exc,
        )
        return False


def notify_query_completed(
    user_id: int | str,
    run_id: str,
    connection_id: str,
    duration_ms: int,
    row_count: int,
) -> bool:
    """Notify frontend that query execution finished successfully.

    Per PRD F14: Result rows are intentionally never sent via WebSocket to keep
    payloads lightweight; the frontend retrieves data via REST.
    """
    data = {
        "run_id": run_id,
        "connection_id": str(connection_id),
        "duration_ms": duration_ms,
        "row_count": row_count,
        "status": "success",
    }
    return dispatch_user_event(user_id, EventType.QUERY_COMPLETED, data)


def notify_query_failed(
    user_id: int | str,
    run_id: str,
    connection_id: str,
    duration_ms: int,
    error: str,
    status: str = "failed",
) -> bool:
    """Notify frontend that query execution failed or timed out."""
    data = {
        "run_id": run_id,
        "connection_id": str(connection_id),
        "duration_ms": duration_ms,
        "error": error,
        "status": status,
    }
    return dispatch_user_event(user_id, EventType.QUERY_FAILED, data)


def notify_query_cancelled(
    user_id: int | str,
    run_id: str,
    connection_id: str,
) -> bool:
    """Notify frontend that query execution was cancelled."""
    data = {
        "run_id": run_id,
        "connection_id": str(connection_id),
        "status": "cancelled",
    }
    return dispatch_user_event(user_id, EventType.QUERY_CANCELLED, data)


def notify_change_request_submitted(change_request_id: str, connection_id: str, user_id: int | str, title: str) -> bool:
    return dispatch_user_event(
        user_id,
        EventType.CHANGE_REQUEST_SUBMITTED,
        {
            "change_request_id": str(change_request_id),
            "connection_id": str(connection_id),
            "title": title,
            "status": "pending",
        },
    )


def notify_change_request_resolved(
    change_request_id: str,
    connection_id: str,
    user_id: int | str,
    status: str,
    title: str,
) -> bool:
    return dispatch_user_event(
        user_id,
        EventType.CHANGE_REQUEST_RESOLVED,
        {
            "change_request_id": str(change_request_id),
            "connection_id": str(connection_id),
            "title": title,
            "status": status,
        },
    )
