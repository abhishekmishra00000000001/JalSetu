"""Role-aware inbound message and operator simulation endpoints."""
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.permissions import IsOfficialOrAdmin, has_role, is_admin, is_official
from apps.api.serializers import PumpLogSerializer
from apps.core.models import OperatorAssignment, Scheme

from .models import Message
from .serializers import MessageSerializer
from .services import (
    ConsoleOutboxBackend,
    InboundLogError,
    process_inbound_log,
    resolve_scheme_for_phone,
    verify_twilio_signature,
)


class MessageListView(APIView):
    """List recent inbound and outbound messages for officials."""

    permission_classes = [IsOfficialOrAdmin]

    def get(self, request):
        messages = Message.objects.order_by("-created_at")[:100]
        return Response(MessageSerializer(messages, many=True).data)


class OperatorSimulatorView(APIView):
    """Accept a demo operator log and keep both the inbound and reply in the outbox."""

    permission_classes = [IsOfficialOrAdmin]

    def post(self, request):
        scheme = get_object_or_404(Scheme, pk=request.data.get("scheme_id"))
        body = str(request.data.get("body", ""))
        channel = request.data.get("channel", Message.Channel.SMS)
        if channel not in {Message.Channel.SMS, Message.Channel.WHATSAPP}:
            return Response({"detail": "Channel must be sms or whatsapp."}, status=status.HTTP_400_BAD_REQUEST)
        phone = scheme.operator_phone or f"SIM-{scheme.pk}"
        try:
            log, confirmation = process_inbound_log(
                phone=phone,
                body=body,
                channel=channel,
                scheme=scheme,
                backend=ConsoleOutboxBackend(),
            )
        except InboundLogError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "log": PumpLogSerializer(log).data,
                "confirmation": MessageSerializer(confirmation).data,
            },
            status=status.HTTP_201_CREATED,
        )


class InboundMessageView(APIView):
    """Parse an operator message, accepting public requests only with a Twilio signature."""

    permission_classes = []

    def post(self, request):
        data = request.data
        body = str(data.get("Body", data.get("body", "")))
        phone = str(data.get("From", data.get("phone", "")))
        channel = data.get("channel", "")
        if not channel:
            channel = Message.Channel.WHATSAPP if phone.lower().startswith("whatsapp:") else Message.Channel.SMS
        if channel not in {Message.Channel.SMS, Message.Channel.WHATSAPP}:
            return Response({"detail": "Channel must be sms or whatsapp."}, status=status.HTTP_400_BAD_REQUEST)

        scheme = None
        user = request.user
        if user.is_authenticated and has_role(user, "operator") and not is_official(user):
            scheme_id = data.get("scheme_id")
            assignment = OperatorAssignment.objects.filter(
                user=user,
                scheme_id=scheme_id,
                is_active=True,
            ).select_related("scheme").first()
            if assignment is None:
                return Response({"detail": "Choose a scheme assigned to this operator."}, status=status.HTTP_403_FORBIDDEN)
            scheme = assignment.scheme
            phone = scheme.operator_phone or user.get_username()
        elif user.is_authenticated and is_official(user):
            scheme_id = data.get("scheme_id")
            if scheme_id:
                scheme = get_object_or_404(Scheme, pk=scheme_id)
                phone = scheme.operator_phone or phone or f"SIM-{scheme.pk}"
        elif not verify_twilio_signature(request):
            return Response({"detail": "A valid Twilio webhook signature is required."}, status=status.HTTP_403_FORBIDDEN)

        try:
            if scheme is None:
                scheme = resolve_scheme_for_phone(phone)
            log, confirmation = process_inbound_log(
                phone=phone,
                body=body,
                channel=channel,
                scheme=scheme,
            )
        except InboundLogError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "log": PumpLogSerializer(log).data,
                "confirmation": MessageSerializer(confirmation).data,
            },
            status=status.HTTP_201_CREATED,
        )
