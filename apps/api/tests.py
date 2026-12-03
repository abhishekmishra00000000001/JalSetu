"""Tests for the schedule generation API."""
from datetime import date, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.core.models import District, Pump, Scheme
from apps.scheduler.models import Schedule


class SchemeScheduleApiTests(TestCase):
    def setUp(self):
        district = District.objects.create(
            name="API District", code="API", latitude=19.9, longitude=83.2,
        )
        self.scheme = Scheme.objects.create(
            name="API Scheme",
            district=district,
            latitude=19.9,
            longitude=83.2,
            command_area_ha=10,
        )
        self.pump = Pump.objects.create(
            scheme=self.scheme,
            name="API Pump",
            rated_power_kw=10,
            rated_discharge_m3h=20,
            rated_head_m=15,
            install_year=2020,
        )
        self.client = APIClient()

    def test_get_lists_schedules_and_applies_date_filters(self):
        target_day = date.today() + timedelta(days=2)
        row = Schedule.objects.create(
            scheme=self.scheme,
            pump=self.pump,
            date=target_day,
            start_time=time(8, 0),
            end_time=time(9, 0),
            planned_volume_m3=100,
            planned_cost=200,
        )

        response = self.client.get(
            reverse("scheme-schedule", args=[self.scheme.pk]),
            {"from": target_day.isoformat(), "to": target_day.isoformat()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["id"], row.pk)
        self.assertEqual(response.data[0]["pump_name"], self.pump.name)

    def test_post_generates_schedule_and_returns_baseline_savings(self):
        user = get_user_model().objects.create_user(username="official", password="test-pass")
        group, _ = Group.objects.get_or_create(name="official")
        user.groups.add(group)
        self.client.force_authenticate(user=user)
        start_date = date.today() + timedelta(days=2)
        generated_row = SimpleNamespace(
            pk=1,
            scheme=self.scheme,
            scheme_id=self.scheme.pk,
            pump_id=self.pump.pk,
            pump=self.pump,
            date=start_date,
            start_time=time(6, 0),
            end_time=time(7, 0),
            planned_volume_m3=Decimal("20.00"),
            planned_cost=Decimal("20.00"),
            status=Schedule.Status.PROPOSED,
            reason="Cost optimized.",
        )
        result = SimpleNamespace(
            scheme_id=self.scheme.pk,
            start_date=start_date,
            end_date=start_date,
            optimized_cost=Decimal("20.00"),
            baseline_cost=Decimal("100.00"),
            savings_pct=Decimal("80.00"),
            unmet_volume_m3=Decimal("0.00"),
            schedules=(generated_row,),
        )
        with patch("apps.api.views.generate_schedule", return_value=result):
            response = self.client.post(
                reverse("scheme-schedule-generate", args=[self.scheme.pk]),
                {"start_date": start_date.isoformat(), "days": 1},
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(str(response.data["savings_pct"]), "80.00")
        self.assertEqual(str(response.data["unmet_volume_m3"]), "0.00")
        self.assertEqual(response.data["schedules"][0]["pump_name"], self.pump.name)

    def test_get_unknown_scheme_returns_404(self):
        response = self.client.get(reverse("scheme-schedule", args=[99999]))

        self.assertEqual(response.status_code, 404)
