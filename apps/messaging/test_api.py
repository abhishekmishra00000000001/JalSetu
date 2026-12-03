"""Role and webhook tests for messaging API endpoints."""
import base64
import hashlib
import hmac

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.audit.models import PumpLog
from apps.core.models import District, OperatorAssignment, Pump, Scheme

from .models import Message


class MessagingApiTests(TestCase):
    def setUp(self):
        district = District.objects.create(
            name="Webhook District", code="WEB", latitude=19.7, longitude=83.1,
        )
        self.scheme = Scheme.objects.create(
            name="Webhook Scheme",
            district=district,
            latitude=19.7,
            longitude=83.1,
            command_area_ha=8,
            operator_phone="+919876543210",
        )
        self.pump = Pump.objects.create(
            scheme=self.scheme,
            name="Pump 1",
            rated_power_kw=18,
            rated_discharge_m3h=32,
            rated_head_m=16,
            install_year=2019,
        )
        self.client = APIClient()
        self.official = get_user_model().objects.create_user(
            username="message-official", password="test-pass",
        )
        group, _ = Group.objects.get_or_create(name="official")
        self.official.groups.add(group)

    def test_operator_simulator_requires_official_and_creates_log_and_reply(self):
        payload = {"scheme_id": self.scheme.pk, "body": "LOG P1 6.5 42 3.2", "channel": "sms"}
        self.assertEqual(self.client.post(reverse("messaging-simulate"), payload, format="json").status_code, 403)
        self.client.force_authenticate(user=self.official)
        response = self.client.post(reverse("messaging-simulate"), payload, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["log"]["pump"], self.pump.pk)
        self.assertEqual(response.data["confirmation"]["status"], Message.Status.PENDING)
        self.assertEqual(Message.objects.count(), 2)
        self.assertEqual(PumpLog.objects.count(), 1)

    def test_simulator_rejects_unknown_pump_code(self):
        self.client.force_authenticate(user=self.official)
        response = self.client.post(
            reverse("messaging-simulate"),
            {"scheme_id": self.scheme.pk, "body": "LOG P7 1 5"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(PumpLog.objects.exists())

    def test_public_inbound_webhook_requires_twilio_signature(self):
        response = self.client.post(
            reverse("messaging-inbound"),
            {"From": self.scheme.operator_phone, "Body": "LOG P1 2 5"},
        )
        self.assertEqual(response.status_code, 403)

    @override_settings(TWILIO_AUTH_TOKEN="test-token", MESSAGING_BACKEND="console")
    def test_signed_inbound_webhook_records_log(self):
        path = reverse("messaging-inbound")
        full_url = f"http://testserver{path}"
        body = "LOG P1 2 5"
        phone = self.scheme.operator_phone
        canonical = f"{full_url}Body{body}From{phone}"
        signature = base64.b64encode(
            hmac.new(b"test-token", canonical.encode(), hashlib.sha1).digest(),
        ).decode()
        response = self.client.post(
            path,
            {"From": phone, "Body": body},
            HTTP_X_TWILIO_SIGNATURE=signature,
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["log"]["source"], PumpLog.Source.SMS)
        self.assertEqual(PumpLog.objects.count(), 1)

    def test_operator_can_submit_only_for_an_active_assignment(self):
        operator = get_user_model().objects.create_user(username="field-operator", password="test-pass")
        group, _ = Group.objects.get_or_create(name="operator")
        operator.groups.add(group)
        OperatorAssignment.objects.create(user=operator, scheme=self.scheme)
        self.client.force_authenticate(user=operator)
        response = self.client.post(
            reverse("messaging-inbound"),
            {"scheme_id": self.scheme.pk, "body": "LOG P1 2 5"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["log"]["scheme_id"], self.scheme.pk)
        self.assertEqual(Message.objects.filter(direction=Message.Direction.OUTBOUND).count(), 1)

        other = Scheme.objects.create(
            name="Other Scheme",
            district=self.scheme.district,
            latitude=19.7,
            longitude=83.1,
            command_area_ha=5,
        )
        denied = self.client.post(
            reverse("messaging-inbound"),
            {"scheme_id": other.pk, "body": "LOG P1 2 5"},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

    def test_outbox_requires_official(self):
        self.assertEqual(self.client.get(reverse("messaging-outbox")).status_code, 403)
        self.client.force_authenticate(user=self.official)
        self.assertEqual(self.client.get(reverse("messaging-outbox")).status_code, 200)
