"""Official-only API views for grounded chat and Markdown audit reports."""
from uuid import uuid4

from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.permissions import IsOfficialOrAdmin

from .reports import build_audit_report
from .services import answer_question
from .tools import CopilotToolError, _period_dates


class ChatRequestSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=2000, trim_whitespace=True)
    session_id = serializers.CharField(max_length=100, required=False, allow_blank=True)
    language = serializers.ChoiceField(choices=("auto", "en", "or"), default="auto")
    history = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        allow_empty=True,
        max_length=12,
    )

    def validate_message(self, value):
        if not value.strip():
            raise serializers.ValidationError("Enter a question.")
        return value

    def validate_history(self, value):
        sanitized = []
        for item in value:
            role = item.get("role")
            content = item.get("content")
            if role not in {"user", "assistant"} or not isinstance(content, str):
                raise serializers.ValidationError("Conversation history must contain user/assistant text messages.")
            sanitized.append({"role": role, "content": content[:4000]})
        return sanitized


class ReportRequestSerializer(serializers.Serializer):
    scheme_id = serializers.IntegerField(required=False, min_value=1)
    district = serializers.CharField(required=False, max_length=120, allow_blank=False)
    period = serializers.CharField(required=False, default="month", max_length=7)

    def validate(self, attrs):
        if bool(attrs.get("scheme_id")) == bool(attrs.get("district")):
            raise serializers.ValidationError("Provide exactly one of scheme_id or district.")
        try:
            _period_dates(attrs.get("period", "month"))
        except CopilotToolError as exc:
            raise serializers.ValidationError({"period": str(exc)}) from exc
        return attrs


class CopilotChatView(APIView):
    """Answer official questions with read-only data tools and optional LLM use."""

    permission_classes = [IsOfficialOrAdmin]

    def post(self, request):
        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        result = answer_question(
            values["message"],
            values.get("history", []),
            language=values["language"],
        )
        result["session_id"] = values.get("session_id") or str(uuid4())
        return Response(result)


class CopilotReportView(APIView):
    """Return an evidence-based, Markdown-ready audit report."""

    permission_classes = [IsOfficialOrAdmin]

    def post(self, request):
        serializer = ReportRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        try:
            result = build_audit_report(
                scheme_id=values.get("scheme_id"),
                district=values.get("district"),
                period=values.get("period", "month"),
            )
        except CopilotToolError as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(result)
