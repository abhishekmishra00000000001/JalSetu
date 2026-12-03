"""Coverage for the role-aware data, audit, and dashboard API endpoints."""
from datetime import date, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import Alert, PumpLog, WaterBalance
from apps.core.models import (
    CropCoefficient,
    CropSeason,
    District,
    OperatorAssignment,
    Pump,
    Scheme,
)
from apps.data_ingest.models import WeatherDaily
from apps.scheduler.models import ScheduleRun


class RoleAwareApiTests(TestCase):
    def setUp(self):
        district = District.objects.create(
            name="API District", code="API2", latitude=19.9, longitude=83.2,
        )
        self.scheme = Scheme.objects.create(
            name="Assigned Scheme",
            district=district,
            latitude=19.9,
            longitude=83.2,
            command_area_ha=10,
        )
        self.pump = Pump.objects.create(
            scheme=self.scheme,
            name="Assigned Pump",
            rated_power_kw=10,
            rated_discharge_m3h=20,
            rated_head_m=15,
            install_year=2020,
        )
        self.client = APIClient()

    def make_user(self, username, role):
        user = get_user_model().objects.create_user(username=username, password="test-pass")
        group, _ = Group.objects.get_or_create(name=role)
        user.groups.add(group)
        return user

    def test_public_district_and_scheme_lists_support_filters(self):
        self.assertEqual(self.client.get(reverse("district-list")).status_code, 200)
        response = self.client.get(
            reverse("scheme-list"),
            {"district": self.scheme.district_id},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["name"], self.scheme.name)
        self.assertEqual(response.data[0]["pump_count"], 1)

    def test_operator_can_submit_logs_only_for_an_assigned_scheme(self):
        operator = self.make_user("operator1", "operator")
        OperatorAssignment.objects.create(user=operator, scheme=self.scheme)
        other_scheme = Scheme.objects.create(
            name="Other Scheme",
            district=self.scheme.district,
            latitude=19.8,
            longitude=83.1,
            command_area_ha=5,
        )
        other_pump = Pump.objects.create(
            scheme=other_scheme,
            name="Other Pump",
            rated_power_kw=5,
            rated_discharge_m3h=10,
            rated_head_m=10,
            install_year=2021,
        )
        PumpLog.objects.create(
            pump=other_pump,
            date=timezone.localdate(),
            run_hours=1,
            energy_kwh=5,
        )
        self.client.force_authenticate(user=operator)

        listed = self.client.get(reverse("pump-log-list"))
        submitted = self.client.post(
            reverse("pump-log-list"),
            {
                "pump": self.pump.pk,
                "date": timezone.localdate().isoformat(),
                "run_hours": "2.5",
                "energy_kwh": "25",
                "canal_level_m": "1.2",
                "source": "manual",
            },
            format="json",
        )
        rejected = self.client.post(
            reverse("pump-log-list"),
            {
                "pump": other_pump.pk,
                "date": timezone.localdate().isoformat(),
                "run_hours": "2.5",
                "energy_kwh": "25",
                "source": "manual",
            },
            format="json",
        )

        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data), 0)
        self.assertEqual(submitted.status_code, 201)
        self.assertEqual(submitted.data["scheme_id"], self.scheme.pk)
        self.assertEqual(rejected.status_code, 403)

    def test_official_can_filter_and_resolve_alerts(self):
        official = self.make_user("official1", "official")
        alert = Alert.objects.create(
            scheme=self.scheme,
            type=Alert.AlertType.PUMP_ANOMALY,
            severity=Alert.Severity.WARNING,
            message="Power use exceeds rated draw.",
            suggested_action="Inspect the pump.",
        )
        self.client.force_authenticate(user=official)

        listed = self.client.get(reverse("alert-list"), {"severity": "warning", "resolved": "false"})
        resolved = self.client.post(reverse("alert-resolve", args=[alert.pk]), format="json")

        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data), 1)
        self.assertEqual(resolved.status_code, 200)
        self.assertTrue(resolved.data["resolved"])

    def test_official_water_balance_endpoint_calculates_requested_period(self):
        official = self.make_user("official2", "official")
        today = timezone.localdate()
        CropSeason.objects.create(
            scheme=self.scheme,
            crop="paddy",
            area_ha=1,
            sowing_date=today - timedelta(days=5),
            season=CropSeason.Season.KHARIF,
        )
        for stage in CropCoefficient.Stage.values:
            CropCoefficient.objects.create(crop="paddy", stage=stage, kc=1, stage_days=30)
        WeatherDaily.objects.create(
            scheme=self.scheme,
            date=today,
            rainfall_mm=0,
            min_temperature_c=22,
            max_temperature_c=31,
            solar_radiation_mj_m2=18,
            wind_speed_m_s=2,
            relative_humidity_pct=65,
            et0_mm=5,
            is_forecast=False,
        )
        self.client.force_authenticate(user=official)

        response = self.client.get(
            reverse("scheme-water-balance", args=[self.scheme.pk]),
            {"period": "week", "from": today.isoformat(), "to": today.isoformat()},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["scheme"], self.scheme.pk)
        self.assertEqual(response.data["crop_need_m3"], "83.33")

    def test_dashboard_summary_reports_schedule_savings_and_top_loss(self):
        official = self.make_user("official3", "official")
        today = timezone.localdate()
        WaterBalance.objects.create(
            scheme=self.scheme,
            period_start=date(2026, 1, 1),
            period_end=date(2026, 1, 7),
            pumped_m3=1000,
            crop_need_m3=500,
            effective_rain_m3=20,
            delivered_est_m3=300,
            efficiency_pct=30,
            deficit_m3=0,
        )
        ScheduleRun.objects.create(
            scheme=self.scheme,
            period_start=today,
            period_end=today + timedelta(days=6),
            optimized_cost=Decimal("200"),
            baseline_cost=Decimal("300"),
            savings_pct=Decimal("33.33"),
            unmet_volume_m3=0,
        )
        self.client.force_authenticate(user=official)

        response = self.client.get(reverse("dashboard-summary"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["scheme_count"], 1)
        self.assertEqual(response.data["estimated_savings_30d"], Decimal("100"))
        self.assertEqual(response.data["top_loss_schemes"][0]["scheme"], self.scheme.name)
        self.assertEqual(response.data["scheme_performance"][0]["scheme"], self.scheme.name)


class SessionApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = get_user_model().objects.create_user(
            username="session-official",
            password="strong-test-pass",
        )
        group, _ = Group.objects.get_or_create(name="official")
        self.user.groups.add(group)

    def test_session_login_returns_user_roles_and_session_is_reused(self):
        response = self.client.post(
            reverse("auth-session"),
            {"username": "session-official", "password": "strong-test-pass"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["is_authenticated"])
        self.assertIn("official", response.data["roles"])
        self.assertEqual(
            self.client.get(reverse("auth-session")).data["username"],
            "session-official",
        )

    def test_session_login_rejects_bad_credentials(self):
        response = self.client.post(
            reverse("auth-session"),
            {"username": "session-official", "password": "wrong"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_session_login_requires_csrf_for_browser_clients(self):
        client = APIClient(enforce_csrf_checks=True)
        response = client.post(
            reverse("auth-session"),
            {"username": "session-official", "password": "strong-test-pass"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        client.get(reverse("auth-csrf"))
        token = client.cookies["csrftoken"].value
        response = client.post(
            reverse("auth-session"),
            {"username": "session-official", "password": "strong-test-pass"},
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 200)
