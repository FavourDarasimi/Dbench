from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import ChangeRequest
from apps.queries.models import QueryHistory
from .client import get_pusher_client
from .serializers import PusherAuthRequestSerializer, PusherAuthResponseSerializer

logger = logging.getLogger(__name__)


class EventPollRequestSerializer(serializers.Serializer):
    since = serializers.DateTimeField(required=False)


class PusherAuthView(APIView):
    """POST /api/pusher/auth/ - Authorize private channels (Pusher protocol, PRD F14)."""

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    @extend_schema(
        summary="Authorize Pusher / Soketi private channel",
        description=(
            "Validates user identity and generates an HMAC subscription signature "
            "for private channels such as private-user-{id}."
        ),
        request=PusherAuthRequestSerializer,
        responses={
            200: PusherAuthResponseSerializer,
            400: dict,
            403: dict,
            503: dict,
        },
    )
    def post(self, request):
        serializer = PusherAuthRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        socket_id = serializer.validated_data["socket_id"]
        channel_name = serializer.validated_data["channel_name"]

        # 1. Authorize channel access
        if channel_name.startswith("private-user-"):
            target_user_id = channel_name.removeprefix("private-user-")
            if target_user_id != str(request.user.id):
                raise PermissionDenied(
                    "You are not authorized to subscribe to another user's channel."
                )
        elif channel_name.startswith("presence-user-"):
            target_user_id = channel_name.removeprefix("presence-user-")
            if target_user_id != str(request.user.id):
                raise PermissionDenied(
                    "You are not authorized to subscribe to another user's presence channel."
                )
        else:
            raise PermissionDenied(
                f"Unauthorized subscription attempt to channel '{channel_name}'."
            )

        # 2. Get Pusher client
        client = get_pusher_client()
        if client is None:
            return Response(
                {"detail": "Real-time notification service is currently unavailable."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # 3. Generate auth signature
        try:
            if channel_name.startswith("presence-"):
                custom_data = {
                    "user_id": str(request.user.id),
                    "user_info": {
                        "email": request.user.email,
                    },
                }
                auth_payload = client.authenticate(
                    channel=channel_name,
                    socket_id=socket_id,
                    custom_data=custom_data,
                )
            else:
                auth_payload = client.authenticate(
                    channel=channel_name,
                    socket_id=socket_id,
                )

            return Response(auth_payload, status=status.HTTP_200_OK)

        except Exception as exc:
            logger.error("Pusher authentication signature generation failed: %s", exc)
            return Response(
                {"detail": "Failed to generate channel authentication signature."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class EventPollView(APIView):
    """REST fallback for terminal query and approval events when Soketi is unavailable."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Poll recent user events",
        description="Retrieve recent query outcomes and approval changes as a fallback to Soketi.",
    )
    def get(self, request):
        serializer = EventPollRequestSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        now = timezone.now()
        since = serializer.validated_data.get("since", now - timedelta(minutes=1))
        since = min(max(since, now - timedelta(days=1)), now)

        events: list[dict[str, Any]] = []
        query_records = (
            QueryHistory.objects.filter(user=request.user, created_at__gt=since)
            .select_related("connection")
            .order_by("created_at")[:201]
        )
        for record in query_records:
            if record.status == QueryHistory.Status.SUCCESS:
                event_type = "query.completed"
            elif record.status == QueryHistory.Status.CANCELLED:
                event_type = "query.cancelled"
            else:
                event_type = "query.failed"
            events.append({
                "event_id": f"{event_type}:{record.id}",
                "event": event_type,
                "run_id": str(record.id),
                "connection_id": str(record.connection_id),
                "duration_ms": record.duration_ms,
                "row_count": record.row_count,
                "status": record.status,
                "error": record.error_message or None,
                "timestamp": record.created_at.isoformat(),
            })

        requests = (
            ChangeRequest.objects.filter(
                Q(requester=request.user) | Q(connection__owner=request.user),
            )
            .filter(Q(created_at__gt=since) | Q(reviewed_at__gt=since))
            .select_related("connection")
            .order_by("created_at")[:201]
        )
        for change_request in requests:
            if change_request.created_at > since and change_request.connection.owner_id == request.user.id:
                events.append({
                    "event_id": f"change_request.submitted:{change_request.id}",
                    "event": "change_request.submitted",
                    "change_request_id": str(change_request.id),
                    "connection_id": str(change_request.connection_id),
                    "title": change_request.title,
                    "status": change_request.status,
                    "timestamp": change_request.created_at.isoformat(),
                })
            if change_request.reviewed_at and change_request.reviewed_at > since:
                events.append({
                    "event_id": f"change_request.resolved:{change_request.id}",
                    "event": "change_request.resolved",
                    "change_request_id": str(change_request.id),
                    "connection_id": str(change_request.connection_id),
                    "title": change_request.title,
                    "status": change_request.status,
                    "timestamp": change_request.reviewed_at.isoformat(),
                })

        events.sort(key=lambda event: (event["timestamp"], event["event_id"]))
        has_more = len(events) > 200 or len(query_records) > 200 or len(requests) > 200
        return Response({"events": events[:200], "has_more": has_more}, status=status.HTTP_200_OK)
