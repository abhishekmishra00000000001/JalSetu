"""Read-only representations for the message outbox."""
from rest_framework import serializers

from .models import Message


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ("id", "direction", "phone", "channel", "body", "status", "created_at")
        read_only_fields = fields
