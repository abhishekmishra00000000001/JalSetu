"""Tests for the console outbox, schedule messages, and inbound log parser."""
from datetime import date, time
from decimal import Decimal
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.audit.models import PumpLog
from apps.core.models import District, Pump, Scheme
from apps.scheduler.models import Schedule

from .models import Message
from .services import (
    ConsoleOutboxBackend,
    InboundLogError,
    MessageDeliveryError,
    TwilioBackend,
    build_schedule_message,
    parse_operator_log,
    process_inbound_log,
)


class MessagingServiceTests(TestCase):
    def setUp(self):
        district = District.objects.create(
            name="Message District", code="MSG", latitude=19.8, longitude=83.2,
        )
        self.scheme = Scheme.objects.create(
            name="Canal Scheme",
            district=district,
            latitude=19.8,
            longitude=83.2,
            command_area_ha=12,
            operator_phone="+919876543210",
        )
        self.pump = Pump.objects.create(
            scheme=self.scheme,
            name="Pump 1",
            rated_power_kw=20,
            rated_discharge_m3h=40,
            rated_head_m=18,
            install_year=2020,
        )

    def test_parse_log_accepts_optional_canal_level(self):
        parsed = parse_operator_log("LOG P1 6.5 42 3.2")
        self.assertEqual(parsed, ("P1", Decimal("6.5"), Decimal("42"), Decimal("3.2")))
        self.assertEqual(parse_operator_log("LOG P1 1 4"), ("P1", Decimal("1"), Decimal("4"), None))

    def test_parse_log_rejects_wrong_format_and_impossible_hours(self):
        for text in ("P1 2 3", "LOG P1 25 5", "LOG P1 -1 5"):
            with self.subTest(text=text), self.assertRaises(InboundLogError):
                parse_operator_log(text)

    def test_inbound_log_is_saved_and_confirmation_goes_to_console_outbox(self):
        log, confirmation = process_inbound_log(
            phone="+1 (919) 876-543210",
            body="LOG P1 6.5 42 3.2",
            channel=Message.Channel.SMS,
            backend=ConsoleOutboxBackend(),
        )
        self.assertEqual(log.pump, self.pump)
        self.assertEqual(log.source, PumpLog.Source.SMS)
        self.assertEqual(log.canal_level_m, Decimal("3.20"))
        self.assertEqual(confirmation.status, Message.Status.PENDING)
        self.assertEqual(confirmation.channel, Message.Channel.CONSOLE)
        self.assertEqual(Message.objects.filter(direction=Message.Direction.INBOUND).count(), 1)

    def test_invalid_inbound_message_is_kept_as_failed_for_review(self):
        with self.assertRaises(InboundLogError):
            process_inbound_log(
                phone=self.scheme.operator_phone,
                body="help",
                scheme=self.scheme,
                backend=ConsoleOutboxBackend(),
            )
        self.assertEqual(Message.objects.get(direction=Message.Direction.INBOUND).status, Message.Status.FAILED)
        self.assertFalse(PumpLog.objects.exists())

    def test_schedule_message_supports_english_and_odia(self):
        row = Schedule.objects.create(
            scheme=self.scheme,
            pump=self.pump,
            date=date(2026, 12, 4),
            start_time=time(6, 0),
            end_time=time(8, 30),
            planned_volume_m3=100,
            planned_cost=50,
        )
        english = build_schedule_message(self.scheme, [row], row.date)
        odia = build_schedule_message(self.scheme, [row], row.date, "or")
        self.assertIn("Canal Scheme", english)
        self.assertIn("06:00-08:30", english)
        self.assertIn("ଜଳସେତୁ", odia)

    @override_settings(MESSAGING_BACKEND="console", MESSAGING_CHANNEL="sms")
    def test_daily_schedule_command_is_idempotent(self):
        target = date(2026, 12, 4)
        Schedule.objects.create(
            scheme=self.scheme,
            pump=self.pump,
            date=target,
            start_time=time(6, 0),
            end_time=time(8, 0),
            planned_volume_m3=100,
            planned_cost=50,
        )
        call_command("send_daily_schedules", date=target.isoformat(), stdout=None)
        call_command("send_daily_schedules", date=target.isoformat(), stdout=None)
        self.assertEqual(Message.objects.filter(direction=Message.Direction.OUTBOUND).count(), 1)

    @override_settings(
        TWILIO_ACCOUNT_SID="AC123",
        TWILIO_AUTH_TOKEN="test-token",
        TWILIO_FROM="+15551234567",
    )
    def test_twilio_backend_posts_sms_and_records_acceptance(self):
        response = type("Response", (), {"status": 201})()
        manager = type("Manager", (), {"__enter__": lambda self: response, "__exit__": lambda *args: False})()
        with patch("apps.messaging.services.urlopen", return_value=manager) as urlopen:
            message = TwilioBackend().send("+919876543210", "Schedule", Message.Channel.SMS)
        self.assertEqual(message.status, Message.Status.SENT)
        self.assertIn("/Accounts/AC123/Messages.json", urlopen.call_args.args[0].full_url)
        self.assertIn(b"To=%2B919876543210", urlopen.call_args.args[0].data)

    @override_settings(TWILIO_ACCOUNT_SID="", TWILIO_AUTH_TOKEN="", TWILIO_FROM="")
    def test_twilio_backend_fails_clearly_without_credentials(self):
        with self.assertRaises(MessageDeliveryError):
            TwilioBackend().send("+919876543210", "Schedule", Message.Channel.SMS)
