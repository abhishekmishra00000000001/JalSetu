"""Tests for message and outbox models."""
from django.test import TestCase

from .models import Message


class MessageModelTests(TestCase):
    """Tests for message defaults and directions."""

    def test_outgoing_message_uses_console_outbox_defaults(self):
        message = Message.objects.create(
            direction=Message.Direction.OUTBOUND,
            phone="+919876543210",
            body="Run Pump 1 tomorrow morning.",
        )

        self.assertEqual(message.channel, Message.Channel.CONSOLE)
        self.assertEqual(message.status, Message.Status.PENDING)
        self.assertIsNotNone(message.created_at)
        self.assertEqual(str(message), "Outbound message to +919876543210")

    def test_inbound_message_can_record_sms_receipt(self):
        message = Message.objects.create(
            direction=Message.Direction.INBOUND,
            phone="+919876543210",
            channel=Message.Channel.SMS,
            body="LOG P1 6.5 42 3.2",
            status=Message.Status.RECEIVED,
        )

        self.assertEqual(message.direction, Message.Direction.INBOUND)
        self.assertEqual(message.channel, Message.Channel.SMS)
        self.assertEqual(message.status, Message.Status.RECEIVED)
