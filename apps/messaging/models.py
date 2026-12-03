"""Message and outbox models."""
from django.db import models


class Message(models.Model):
    """An inbound or outbound operator message."""

    class Direction(models.TextChoices):
        INBOUND = "in", "Inbound"
        OUTBOUND = "out", "Outbound"

    class Channel(models.TextChoices):
        CONSOLE = "console", "Console outbox"
        SMS = "sms", "SMS"
        WHATSAPP = "whatsapp", "WhatsApp"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        RECEIVED = "received", "Received"

    direction = models.CharField(max_length=3, choices=Direction.choices)
    phone = models.CharField(max_length=20)
    channel = models.CharField(
        max_length=12,
        choices=Channel.choices,
        default=Channel.CONSOLE,
    )
    body = models.TextField()
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["direction", "created_at"],
                name="msg_direction_created_idx",
            ),
            models.Index(
                fields=["status", "created_at"],
                name="msg_status_created_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_direction_display()} message to {self.phone}"
